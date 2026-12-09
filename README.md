# Bản tin hằng ngày

Trang tin tổng hợp 4 mảng: tài chính, chính trị & chiến sự, AI, chứng khoán Việt Nam.

- `index.html`: giao diện (dùng cho cả máy tính và điện thoại).
- `scripts/fetch_news.py`: đọc RSS từ VnExpress, CafeF, Vietstock, GenK, BBC, CNBC, Al Jazeera, TechCrunch và ghi `news.json`.
- `.github/workflows/update-news.yml`: chạy mỗi giờ, cập nhật `news.json` và đăng trang lên GitHub Pages.

Thêm hoặc bớt nguồn tin: sửa danh sách `FEEDS` trong `scripts/fetch_news.py`.
Cập nhật ngay: tab Actions → Update news → Run workflow.
