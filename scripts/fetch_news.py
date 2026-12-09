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
PER_CAT = 16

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
     r"war|attack|strike|militar|troop|missile|sanction|government|election|president|minister|parliament|protest|Russia|Ukraine|Israel|Gaza|Iran|China|Nato"),
    ("ai", "VnExpress", "https://vnexpress.net/rss/so-hoa.rss", AI_WORDS),
    ("ai", "GenK", "https://genk.vn/rss/ai.rss", None),
    ("ai", "TechCrunch", "https://techcrunch.com/category/artificial-intelligence/feed/", None),
    ("stk", "VnExpress", "https://vnexpress.net/rss/kinh-doanh/chung-khoan.rss", None),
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
        u = text(n, "link").strip()
        d = parse_date(text(n, "pubDate", "published", "updated", "date"))
        s = clean(text(n, "description", "summary"))
        if not t or not u.startswith("http") or not d:
            continue
        if kw and not re.search(kw, t + " " + s, re.I):
            continue
        out.append({"c": cat, "src": src, "t": t, "u": u, "d": d.isoformat(), "s": s[:240], "_d": d})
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
    for i in items:
        i.pop("_d", None)
    data = {"updated": now.astimezone(VN_TZ).isoformat(timespec="seconds"),
            "market": market, "failed": errors, "items": items}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"wrote {len(items)} items, market={'yes' if market else 'no'}, failed={errors}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
