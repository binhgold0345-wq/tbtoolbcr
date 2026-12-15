# BCR / JOYBOY – Frontend + Backend Flask (thống kê lịch sử)

## Thành phần
- `templates/index.html`: giao diện gốc từ ZIP, đã kết nối backend và đổi phần PiP/chi tiết sang hiển thị lịch sử kết quả.
- `app.py`: Flask API.
- `data/seed_tables.json`: dữ liệu bàn mẫu lấy từ `api_samples/tables.json` trong ZIP gốc.
- `data/history.sqlite3`: tự tạo khi chạy lần đầu; lưu dữ liệu bằng SQLite.

## Chạy trên máy tính
1. Cài Python 3.10+.
2. Mở terminal trong thư mục dự án.
3. Chạy `pip install -r requirements.txt`.
4. Chạy `python app.py`.
5. Mở `http://127.0.0.1:5000`.

## Triển khai
Dự án cần máy chủ hỗ trợ Python/Flask (ví dụ Render hoặc VPS). Không thể chỉ tải riêng `index.html` lên Netlify static hosting để chạy backend. Trên Render, chọn Web Service, Build Command `pip install -r requirements.txt`, Start Command `gunicorn app:app`.

## API
- `GET /health` – trạng thái backend.
- `GET /tables` – danh sách bàn và chuỗi kết quả lịch sử.
- `GET /api/thongke` – tổng số P/B/T và tần suất lịch sử.
- `GET /api/history?table=C01` – lịch sử chi tiết một bàn.
- `POST /api/results` JSON `{"table":"C01","result":"P"}` – ghi thêm kết quả lịch sử.
- `POST /api/undo` JSON `{"table":"C01"}` – xóa kết quả mới nhất của bàn.
- `DELETE /api/history?table=C01` – xóa lịch sử một bàn; bỏ `table` để xóa toàn bộ.

## Lưu ý
Bản này chỉ lưu trữ và thống kê kết quả đã xảy ra (P/B/T), không tạo dự đoán ván tiếp theo hoặc khuyến nghị đặt cược. Dữ liệu seed là ảnh chụp mẫu từ ZIP, không phải luồng dữ liệu trực tiếp từ nhà cung cấp. Muốn cập nhật tự động từ nguồn khác cần API hợp lệ và quyền truy cập nguồn đó.
