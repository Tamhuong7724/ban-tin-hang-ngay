# Hướng dẫn cho tác vụ tóm tắt tin (Claude chạy theo lịch)

Mục tiêu: viết `ai-summary.json` cho trang Bản tin hằng ngày, dựa trên `news.json` mới nhất.

1. `git pull` nhánh `main` để có `news.json` mới nhất (GitHub Actions cập nhật mỗi giờ).
2. Đọc toàn bộ `news.json`: `items` (c = fin/pol/ai/stk, src, t = tiêu đề, u = link, d = giờ, s = tóm tắt) và `market`.
3. Viết `ai-summary.json` bằng tiếng Việt, đúng cấu trúc sau (giữ nguyên tên khóa):
   - `generated`: giờ hiện tại, ISO 8601 múi giờ +07:00.
   - `based_on`: giá trị `updated` của news.json.
   - `headline`: một câu tóm ý chính của ngày, tối đa khoảng 30 chữ.
   - `sections`: đúng 4 mục theo thứ tự stk, fin, pol, ai; mỗi mục `{"c": ..., "text": ...}` gồm 2 đến 4 câu.
   - `watch`: 5 đến 7 tin cần chú ý nhất cho người đầu tư ở Việt Nam, mỗi tin `{"u","t","src","d","c","why"}`, trong đó u, t, src, d, c chép nguyên từ news.json, `why` là một câu ngắn nêu vì sao đáng chú ý.
   - `next`: 2 đến 4 điều cần theo dõi tiếp.
4. Quy tắc: chỉ dùng thông tin có trong news.json, không bịa số liệu, không đưa khuyến nghị mua bán. Số viết kiểu Việt Nam (1.671,98). Ưu tiên tin chứng khoán và kinh tế Việt Nam, lãi suất, xung đột ảnh hưởng thị trường.
5. Kiểm tra file là JSON hợp lệ và mọi `u` trong `watch` có trong news.json.
6. Commit chỉ file `ai-summary.json` lên `main` với lời nhắn "Tóm tắt AI <ngày giờ>" rồi push. Việc push sẽ tự kích hoạt đăng lại trang.
