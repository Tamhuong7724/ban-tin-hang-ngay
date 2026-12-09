"""Fetch RSS feeds and write news.json for the daily news page.

Runs in GitHub Actions every hour. Standard library only.
"""
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

VN_TZ = timezone(timedelta(hours=7))
OUT = Path(__file__).resolve().parent.parent / "news.json"
MAX_AGE = timedelta(hours=72)
PER_CAT = 24

# (category, source, url, keyword filter or None)
AI_WORDS = r"\bAI\b|trí tuệ nhân tạo|ChatGPT|OpenAI|Gemini|Claude|Anthropic|Nvidia|chip|robot|mô hình ngôn ngữ|dữ liệu"
FEEDS = [
    ("fin", "VnExpress", "https://vnexpress.net/rss/kinh-doanh.rss", None),
    ("fin", "CafeF", "https://cafef.vn/tai-chinh-quoc-te.rss", None),
    ("fin", "BBC", "https://feeds.bbci.co.uk/news/business/rss.xml", None),
    ("fin", "CNBC", "https://www.cnbc.com/id/100003114/device/rss/rss.html", None),
    ("pol", "VnExpress", "https://vnexpress.net/rss/the-gioi.rss", None),
    ("pol", "BBC", "https://feeds.bbci.co.uk/news/world/rss.xml", None),
    ("pol", "Al Jazeera", "https://www.aljazeera.com/xml/rss/all.xml",
     r"\b(?:war|attack|strike|militar|troop|missile|sanction|government|election|president|minister|parliament|protest|Russia|Ukraine|Israel|Gaza|Iran|China|Nato)"),
    ("ai", "VnExpress", "https://vnexpress.net/rss/so-hoa.rss", AI_WORDS),
    ("ai", "GenK", "https://genk.vn/rss/ai.rss", None),
    ("ai", "TechCrunch", "https://techcrunch.com/category/artificial-intelligence/feed/", None),
    ("ai", "Reuters", "https://news.google.com/rss/search?q=(AI+OR+%22artificial+intelligence%22)+site:reuters.com+when:2d&hl=en-US&gl=US&ceid=US:en", None),
    ("ai", "MIT Tech Review", "https://www.technologyreview.com/topic/artificial-intelligence/feed", None),
    ("ai", "The Verge", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", None),
    ("ai", "Ars Technica", "https://arstechnica.com/ai/feed/", None),
    ("ai", "Wired", "https://www.wired.com/feed/tag/ai/latest/rss", None),
    ("stk", "CafeF", "https://cafef.vn/thi-truong-chung-khoan.rss", None),
    ("stk", "Vietstock", "https://vietstock.vn/830/chung-khoan/co-phieu.rss", None),
    ("stk", "Vietstock", "https://vietstock.vn/1636/nhan-dinh-phan-tich/nhan-dinh-thi-truong.rss", None),
]

UA = "Mozilla/5.0 (compatible; daily-news-page/1.0)"


def clean(s):
    s = re.sub(r"<!\[CDATA\[|\]\]>", "", s or "")
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(html.unescape(s))
    return re.sub(r"\s+", " ", s).strip()


def parse_date(s):
    s = (s or "").strip()
    if not s:
        return None
    s = re.sub(r"([+-]\d{2})$", r"\g<1>00", s)  # GenK writes "+07"
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=VN_TZ)
    # some feeds use 2-digit years ("26")
    if d.year < 100:
        d = d.replace(year=d.year + 2000)
    return d


def text(el, *names):
    for n in names:
        for child in el:
            tag = child.tag.split("}")[-1]
            if tag == n:
                if tag == "link" and child.get("href"):
                    return child.get("href")
                return child.text or ""
    return ""


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read()


def read_feed(cat, src, url, kw):
    raw = fetch(url)
    root = ET.fromstring(raw)
    nodes = [e for e in root.iter() if e.tag.split("}")[-1] in ("item", "entry")]
    out = []
    for n in nodes[:30]:
        t = clean(text(n, "title"))
        if src == "Reuters":
            t = re.sub(r"\s+-\s+Reuters$", "", t)
        u = text(n, "link").strip()
        d = parse_date(text(n, "pubDate", "published", "updated", "date"))
        s = clean(text(n, "description", "summary"))
        if not t or not u.startswith("http") or not d:
            continue
        if kw and not re.search(kw, t + " " + s, re.I):
            continue
        out.append({"c": cat, "src": src, "t": t, "u": u, "d": d.isoformat(), "s": s[:500], "_d": d})
    return out


def vn_num(s):
    """'1,671.98' -> '1.671,98' (Vietstock writes English-style numbers)."""
    if re.search(r"\d,\d{3}\.\d", s) or re.fullmatch(r"\d+\.\d{1,2}", s):
        return s.replace(",", "_").replace(".", ",").replace("_", ".")
    return s


IDX_RE = re.compile(
    r"(VN-Index|HNX-Index)\s+(tăng|giảm)\s+([\d.,]+)\s*điểm\s*\(([-+−]?[\d.,]+%)\)\s*,?\s*(?:lên|xuống|về|còn)?\s*(?:mức)?\s*([\d.,]+)",
    re.I,
)


def find_market(items):
    for it in sorted(items, key=lambda x: x["_d"], reverse=True):
        txt = it["t"] + " " + it["s"]
        found = {}
        for m in IDX_RE.finditer(txt):
            name, way, ch, pct, val = m.groups()
            up = way.lower() == "tăng"
            pct = pct.lstrip("+-−")
            found.setdefault(name.upper(), {
                "n": "VN-Index" if name.upper() == "VN-INDEX" else "HNX-Index",
                "v": vn_num(val.rstrip(".,")),
                "ch": ("+" if up else "−") + vn_num(ch),
                "pct": ("+" if up else "−") + vn_num(pct.rstrip("%")) + "%",
                "up": up,
            })
        if "VN-INDEX" in found:
            idx = [found["VN-INDEX"]] + ([found["HNX-INDEX"]] if "HNX-INDEX" in found else [])
            return {
                "date": it["_d"].astimezone(VN_TZ).strftime("%d/%m/%Y"),
                "src": it["src"], "u": it["u"], "idx": idx,
                "note": it["t"],
            }
    return None


# ---------- Daily digest: hot topics and stories worth attention ----------
TOPICS = [
    ("Thị trường chứng khoán", r"VN-Index|HNX-Index|khối ngoại|thị trường chứng khoán|S&P 500|Nasdaq|Dow Jones|stock market|sell-off|bán tháo", 3),
    ("Kinh tế Việt Nam", r"Việt Nam\W+(?:Mỹ|Hoa Kỳ)|thương mại đối ứng|GDP|tăng trưởng kinh tế|dự báo tăng trưởng|Thủ tướng", 3),
    ("Lãi suất, tiền tệ", r"lãi suất|tỷ giá|\bFed\b|interest rate|lạm phát|inflation|central bank|ngân hàng nhà nước", 3),
    ("Thương mại", r"thuế quan|tariff|trade deal|trade war|xuất khẩu|export", 2),
    ("Xung đột", r"chiến sự|chiến tranh|\bwar\b|tấn công|attack|tên lửa|missile|projectile|Houthi|Ukraine|Zaporizh|Donetsk|Gaza|Hezbollah|quân sự|military|troops", 3),
    ("Chính trị", r"chính phủ|Quốc hội|government|election|bầu cử|trừng phạt|sanction|Knesset|parliament", 2),
    ("Vàng, dầu, tiền số", r"giá vàng|\bgold\b|Bitcoin|tiền số|crypto|giá dầu|\boil\b|khí đốt", 2),
    ("Trái phiếu", r"trái phiếu|\bbonds?\b", 1),
    ("AI", r"\bAI\b|OpenAI|ChatGPT|Nvidia|Anthropic|Claude|Gemini|trí tuệ nhân tạo", 1),
]
GENERIC = {"Mỹ", "Trung Quốc", "Australia", "Việt", "Hoa"}
STOP = set("""The This That What Why How When Who Weekly Interesting Một Những Các Vì Tại Sao Từ Khi Theo Phát Tin
Mẹ Bên Chủ Nhịp Top Đọc Trung Cổ Quốc Thủ Bộ Tổng Phó Ông Bà Hai Ba Ngày Tháng Năm Phiên Giá Việt Nam""".split())
ALIAS = {"Nga": "Nga", "Russia": "Nga", "Russian": "Nga", "Putin": "Nga", "Mỹ": "Mỹ", "US": "Mỹ", "Hoa": "Mỹ",
         "Israel": "Israel", "Israeli": "Israel", "Netanyahu": "Israel", "Knesset": "Israel",
         "Iran": "Iran", "Iranian": "Iran", "Houthi": "Houthi", "Houthis": "Houthi",
         "Ukraine": "Ukraine", "Ukrainian": "Ukraine", "Nvidia": "Nvidia", "Microsoft": "Microsoft",
         "VN-Index": "VN-Index", "Bitcoin": "Bitcoin", "Fed": "Fed", "Trung": "Trung Quốc", "China": "Trung Quốc", "Chinese": "Trung Quốc",
         "Khối": "Khối ngoại", "Claude": "Anthropic", "Anthropic": "Anthropic", "OpenAI": "OpenAI", "ChatGPT": "OpenAI"}


def _when(it):
    return it.get("_d") or parse_date(it["d"])


def _terms(it):
    words = re.findall(r"[A-ZĐ][\w\-]+", it["t"])
    out = set()
    for i, w in enumerate(words):
        if w in ALIAS:
            out.add(ALIAS[w])
        elif i > 0 and len(w) > 2 and w not in STOP and not it["t"].startswith(w):
            out.add(w)
    return out


# --- hot keywords: phrases that show up in many of today's headlines ---
VI_STOP = set("""của và là có cho được với các những một trong người này đã sẽ không khi về từ theo tại đến ra lên
sau trước hơn nhiều vào để như bị cũng thì mà nhưng đó nên rất vẫn còn đang hay hoặc phải nhất mới lại gì sao
gần vừa đầu nay hôm thế nào ở bởi do qua giữa cùng nhau tới lần thêm chỉ chưa đây kia ai bao ông bà anh chị
tôi chúng ta họ năm ngày tháng tuần giờ phút triệu tỷ nghìn đồng usd mỗi cả vì tin muốn sắp dần""".split())
EN_STOP = set("""the a an and or of to in on for with from by at as is are was were be been has have had it its
this that these those into over after before about amid than more most new says said say how why what who when
will would could can may might not no but up out off down just now first last year years week day days their
they them his her he she we our you your us after against under while also back make makes made get gets
still being here there which where very much many some any all two three one five ten report reports""".split())


def _now():
    return datetime.now(timezone.utc)


def _kw_units(it):
    t = it["t"]
    if it["src"] in ("VnExpress", "CafeF", "Vietstock", "GenK"):
        syl = re.findall(r"[\wÀ-ỹ\-]+", t)
        ok = [len(w) >= 2 and not w.isdigit() and w.lower() not in VI_STOP for w in syl]
        out = set()
        for n in (2, 3, 4):
            for i in range(len(syl) - n + 1):
                if all(ok[i:i + n]):
                    out.add(" ".join(syl[i:i + n]))
        return out
    words = re.findall(r"[A-Za-z][A-Za-z\-']+", t)
    out = set()
    for w in words:
        if w.lower() not in EN_STOP and len(w) >= 4 and w[0].isupper() or w.isupper() and len(w) >= 2:
            out.add(w)
    for a, b in zip(words, words[1:]):
        if a.lower() not in EN_STOP and b.lower() not in EN_STOP and (len(a) > 2 or a.isupper()) and (len(b) > 2 or b.isupper()):
            out.add(f"{a} {b}")
    return out


# "AI" alone says nothing: split AI news into concrete themes. r = what the page filters on.
AI_ANY = r"\bAI\b|AI-|trí tuệ nhân tạo|OpenAI|ChatGPT|Anthropic|Claude|Gemini|LLM|chatbot"
AI_THEMES = [
    ("AI & an ninh mạng", r"hack|cyber|malware|security|an ninh mạng|bảo mật|tấn công mạng|lừa đảo|deepfake"),
    ("AI agent", r"\bagents?\b|agentic|tác tử|đồng đội số"),
    ("Trung tâm dữ liệu AI", r"data ?cent(?:er|re)|trung tâm dữ liệu|siêu máy tính|supercomputer"),
    ("Chip AI", r"\bchips?\b|\bGPU|semiconductor|bán dẫn"),
    ("AI & việc làm", r"\bjobs?\b|layoff|workers|việc làm|sa thải|cắt giảm nhân sự|lao động"),
    ("Quản lý, kiểm soát AI", r"regulat|\blaws?\b|policy|policing|governance|kiểm soát|quản lý|luật|ban(?:s|ned)?\b"),
    ("Đầu tư & cổ phiếu AI", r"bubble|jitters|stocks?|shares|valuation|invest|funding|raises|cổ phiếu|định giá|đầu tư|gọi vốn"),
    ("Startup AI", r"startup|start-up|khởi nghiệp"),
]


def ai_themes(items):
    out = []
    for label, rx in AI_THEMES:
        n = sum(1 for i in items if re.search(AI_ANY, i["t"] + " " + i["s"]) and re.search(rx, i["t"] + " " + i["s"], re.I))
        if n >= 2:
            out.append({"k": label, "n": n, "r": rx, "a": AI_ANY})
    return out


def _sub(a, b):
    """True if word list a appears contiguously inside word list b."""
    return any(b[i:i + len(a)] == a for i in range(len(b) - len(a) + 1))


def hot_keywords(items, skip=(), n=14):
    recent = [i for i in items if (_now() - _when(i)).total_seconds() < 86400]
    count, forms = {}, {}
    pool = recent if len(recent) >= 20 else items
    for it in pool:
        for u in _kw_units(it):
            k = u.lower()
            count[k] = count.get(k, 0) + 1
            forms.setdefault(k, {}).setdefault(u, 0)
            forms[k][u] += 1
    skip = {s.lower() for s in skip} | {w.lower() for w in STOP} | {"vietstock daily", "việt nam", "chủ tịch", "quốc gia",
        "tăng mạnh", "giảm mạnh", "bật tăng", "tài sản", "thủ tướng", "tổng thống", "cổ đông", "doanh nghiệp", "thị trường", "us", "uk", "ceo", "chứng khoán",
        # "AI" alone is too broad: keep only specific AI phrases (company, product, topic)
        "ai", "trí tuệ", "trí tuệ nhân tạo", "nhân tạo", "artificial intelligence", "generative ai", "ai model", "ai models",
        "công nghệ", "the ai", "ai tạo sinh"}
    cands = [k for k, c in count.items() if c >= 2 and k not in skip]
    cands.sort(key=lambda k: (count[k] + 0.3 * k.count(" "), len(k)), reverse=True)
    out = []
    for k in cands:
        kw = k.split()
        if any(_sub(kw, o.split()) or _sub(o.split(), kw) for o in out):
            continue
        out.append(k)
        if len(out) >= n:
            break
    words = [{"k": max(forms[k], key=forms[k].get), "n": count[k]} for k in out]
    themes = sorted(ai_themes(pool), key=lambda x: -x["n"])[:4]
    return sorted(themes + words, key=lambda x: -x["n"])[:n + len(themes) // 2]


def build_digest(items, market, now):
    # hot terms: named in titles from at least two different sources
    srcs, count = {}, {}
    for it in items:
        for t in _terms(it):
            srcs.setdefault(t, set()).add(it["src"])
            count[t] = count.get(t, 0) + 1
    hot = sorted((t for t in srcs if t not in GENERIC and len(srcs[t]) >= 2 and count[t] >= 2),
                 key=lambda t: (len(srcs[t]), count[t]), reverse=True)[:8]

    scored = []
    for it in items:
        txt = it["t"] + " " + it["s"]
        tags = [(lab, w) for lab, rx, w in TOPICS if re.search(rx, txt, re.I)]
        tags.sort(key=lambda x: -x[1])
        mine = [t for t in hot if t in _terms(it)]
        age = (now - _when(it)).total_seconds() / 3600
        score = sum(w for _, w in tags[:2]) + 2 * min(len(mine), 2) + (2 if age <= 6 else 1 if age <= 12 else 0)
        if mine:
            why = f"Nhiều báo cùng đưa tin: {mine[0]}"
        elif tags:
            why = tags[0][0]
        else:
            why = "Tin mới"
        scored.append((score, -age, it, why, mine[:1]))
    scored.sort(key=lambda x: (x[0], x[1]), reverse=True)

    picks, per_cat, used = [], {}, set()
    for cap in (1, 2):
        for score, _, it, why, mine in scored:
            if len(picks) >= 7:
                break
            if any(p["u"] == it["u"] for p in picks):
                continue
            if per_cat.get(it["c"], 0) >= cap or (mine and mine[0] in used):
                continue
            per_cat[it["c"]] = per_cat.get(it["c"], 0) + 1
            used.update(mine)
            picks.append({"u": it["u"], "why": why, "score": score})
    picks.sort(key=lambda p: -p.pop("score"))

    today = now.astimezone(VN_TZ).date()
    by_cat = {}
    for c in ("fin", "pol", "ai", "stk"):
        mine = [i for i in items if i["c"] == c]
        by_cat[c] = {"n": len(mine), "today": sum(1 for i in mine if _when(i).astimezone(VN_TZ).date() == today)}
    return {"hot": hot, "keywords": hot_keywords(items, hot), "alerts": picks, "cats": by_cat}


def main():
    now = datetime.now(timezone.utc)
    all_items, errors = [], []
    for cat, src, url, kw in FEEDS:
        try:
            got = read_feed(cat, src, url, kw)
            print(f"ok   {src:11} {cat} {len(got)}")
            all_items += got
        except Exception as e:  # keep going if one feed fails
            errors.append(src)
            print(f"FAIL {src:11} {cat} {url}: {e}", file=sys.stderr)

    old = {}
    if OUT.exists():
        try:
            old = json.loads(OUT.read_text(encoding="utf-8"))
        except ValueError:
            pass

    seen, fresh = set(), []
    for it in sorted(all_items, key=lambda x: x["_d"], reverse=True):
        key = re.sub(r"[?#].*$", "", it["u"])
        if key in seen or now - it["_d"] > MAX_AGE:
            continue
        seen.add(key)
        fresh.append(it)

    items = []
    for cat in ("fin", "pol", "ai", "stk"):
        items += [i for i in fresh if i["c"] == cat][:PER_CAT]

    if len(items) < 10:
        print("Too few items, keeping previous news.json", file=sys.stderr)
        return 0

    market = find_market([i for i in all_items if i["c"] in ("stk", "fin")]) or old.get("market")
    digest = build_digest(items, market, now)
    for i in items:
        i.pop("_d", None)
    data = {"updated": now.astimezone(VN_TZ).isoformat(timespec="seconds"),
            "market": market, "digest": digest, "failed": errors, "items": items}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {len(items)} items, market={'yes' if market else 'no'}, failed={errors}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
