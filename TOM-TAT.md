# Hướng dẫn cho tác vụ tóm tắt tin (Claude chạy theo lịch)

Mục tiêu: viết `ai-summary.json` cho trang Bản tin hằng ngày, dựa trên `news.json` mới nhất.

1. `git pull` nhánh `main` để có `news.json` mới nhất (GitHub Actions cập nhật mỗi giờ).
2. Đọc toàn bộ `news.json`: `items` (c = fin/pol/ai/stk, src, t = tiêu đề, u = link, d = giờ, s = tóm tắt) và `market`.
3. Viết `ai-summary.json` bằng tiếng Việt, đúng cấu trúc sau (giữ nguyên tên khóa):
   - `generated`: giờ hiện tại, ISO 8601 múi giờ +07:00.
   - `based_on`: giá trị `updated` của news.json.
   - `headline`: một câu tóm ý chính của ngày, tối đa khoảng 30 chữ.
   - `sections`: đúng 4 mục theo thứ tự pol, ai, stk, fin; mỗi mục `{"c": ..., "headline": ..., "text": ...}`; `headline` là một câu ý chính riêng của chuyên mục đó (hiện ở đầu trang khi người đọc chọn chuyên mục), `text` gồm 4 đến 6 câu, có số liệu cụ thể (điểm số, %, tỷ đồng, mã cổ phiếu) và nối các tin liên quan thành một bức tranh dễ hiểu.
   - `watch`: 5 đến 7 tin cần chú ý nhất cho người đầu tư ở Việt Nam, mỗi tin `{"u","t","src","d","c","why","detail"}`, trong đó u, t, src, d, c chép nguyên từ news.json.
     - `why`: một câu nêu vì sao tin này đáng chú ý, cụ thể tác động tới ai hoặc thị trường nào.
     - `detail`: 3 đến 5 câu đủ để người đọc hiểu mà không cần mở bài: chuyện gì xảy ra, ai liên quan, số liệu chính, bối cảnh (dẫn các tin liên quan khác trong news.json nếu có), và ý nghĩa với Việt Nam hoặc nhà đầu tư.
   - `next`: 2 đến 4 điều cần theo dõi tiếp.
   - `keywords`: 8 đến 14 từ khoá hot của hôm nay, mỗi mục `{"k": ..., "n": ...}`; `k` là cụm từ ngắn 1 đến 4 chữ (tên người, công ty, mã cổ phiếu, sự kiện, khái niệm) xuất hiện đúng nguyên văn trong tiêu đề hoặc mô tả tin để người đọc bấm vào là lọc ra tin; `n` là số tin trong news.json có chứa cụm đó. Xếp từ nhiều đến ít, bỏ các từ chung chung như "doanh nghiệp", "thị trường", và không dùng chữ "AI" đứng riêng mà ghi cụ thể (ví dụ "AI agent", "chip AI", tên công ty hay sản phẩm AI).
   Để viết `detail` có chiều sâu, hãy thử đọc bài gốc bằng WebFetch (báo Việt Nam như VnExpress, CafeF, Vietstock, GenK thường đọc được; BBC, Al Jazeera, CNBC thường bị chặn). Nếu không đọc được, dùng mô tả trong news.json và các tin cùng chủ đề. Tối đa khoảng 8 lần WebFetch mỗi lượt chạy.
4. Quy tắc: chỉ dùng thông tin có trong news.json, không bịa số liệu, không đưa khuyến nghị mua bán. Số viết kiểu Việt Nam (1.671,98). Ưu tiên tin chứng khoán và kinh tế Việt Nam, lãi suất, xung đột ảnh hưởng thị trường.
5. Kiểm tra file là JSON hợp lệ và mọi `u` trong `watch` có trong news.json.
6. Commit chỉ file `ai-summary.json` lên `main` với lời nhắn "Tóm tắt AI <ngày giờ>" rồi push. Việc push sẽ tự kích hoạt đăng lại trang.
