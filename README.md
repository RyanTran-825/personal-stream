# Personal Stream

App xem kho video **riêng tư cho gia đình**, chạy trên **điện thoại (Android/iOS), laptop (Windows/macOS/Linux) và Android TV**. Video được nhóm theo series, mỗi series gồm nhiều tập.

```
Nhóm Telegram ──Colab──▶ HLS ──▶ Cloudflare R2 (riêng tư) ──▶ Worker (kiểm tra mã) ──▶ App Flutter
  telegram_scan.py      encode_hls.py    publish.py              worker/                 media_kit
  telegram_pipeline.py
```

- **Mượt:** video được cắt thành các đoạn khoảng 6 giây. Tua tới đâu, player chỉ tải đoạn ở đó.
- **Nhanh:** ở chế độ `auto`, video đã là H.264/H.265 thì giữ nguyên chất lượng gốc, chỉ cắt đoạn (mất vài giây cho mỗi tập), không phải encode lại.
- **Riêng tư:** bucket R2 không công khai. Chỉ ai có **mã truy cập** mới xem được.
- **Rẻ:** R2 không tính phí băng thông tải ra, chỉ tính phí lưu trữ.

> Repo GitHub chỉ chứa **code**. Video nằm trên R2. `.gitignore` đã chặn sẵn file video và file `.env`.

## Cấu trúc

```
tools/
  telegram_scan.py     # quét nhóm Telegram -> manifest.json (series + tập)
  telegram_pipeline.py # manifest -> tải -> HLS -> R2, chạy lại được khi bị ngắt
  tg_common.py         # đăng nhập Telegram, đọc link t.me
  encode_hls.py        # video -> HLS (--mode copy | abr | auto)
  publish.py           # đẩy thư mục out/ lên R2, cập nhật catalog.json
  serve_local.py       # xem thử out/ trên máy, không cần R2
  .env.example
notebooks/
  telegram_to_r2.ipynb # chạy toàn bộ quy trình trên Google Colab
worker/                # Cloudflare Worker: cổng vào riêng tư, kiểm tra mã truy cập
app/                   # Flutter app
  lib/screens/         # trang chủ (hàng theo series), trình phát
  lib/services/        # catalog, mã truy cập, vị trí xem dở
  tool/setup_platforms.py
```

## 1. Cloudflare R2 + Worker (một lần)

**Bucket**

1. Vào Cloudflare, chọn **R2**, bấm **Create bucket** và đặt tên `personal-stream`. Để **riêng tư**: không bật r2.dev, không gắn tên miền công khai.
2. Vào **Manage API Tokens**, tạo token quyền *Object Read & Write* chỉ cho bucket này. Giá trị của token dùng cho `tools/.env` (khi chạy trên máy) hoặc cho Colab Secrets.

**Worker (cổng vào có mã)**

Cần cài [Node.js](https://nodejs.org).

```bash
cd worker
npx wrangler login
npx wrangler secret put ACCESS_TOKENS    # nhập: ma-cua-phuong,ma-cua-me,ma-cua-em
npx wrangler deploy                      # in ra URL, ví dụ https://personal-stream.<ten>.workers.dev
```

- Mỗi người nhà dùng một mã riêng. Muốn thu hồi mã của ai, chạy lại `secret put` với danh sách mới.
- Đặt mã dài và khó đoán, ví dụ chuỗi ngẫu nhiên tạo bằng `python -c "import secrets;print(secrets.token_urlsafe(16))"`.

## 2. Đưa video từ Telegram lên (Google Colab)

Mở `notebooks/telegram_to_r2.ipynb` trên [Colab](https://colab.research.google.com) (*File, Open notebook, GitHub*) và làm theo từng ô:

1. **Cài đặt:** mount Drive, lấy code, đọc Secrets.
2. **Đăng nhập Telegram** (chỉ lần đầu) và chạy `--inspect` để xem cấu trúc nhóm.
3. **Quét nhóm** để tạo `manifest.json`. Kiểm tra lại tên series và số tập.
4. **Chạy thử** 2 tập.
5. **Chạy toàn bộ.** Nếu bị ngắt, chạy lại là tiếp tục từ chỗ dừng.

Cần `TG_API_ID`/`TG_API_HASH`, lấy ở <https://my.telegram.org>, mục *API development tools*. File `tg.session` lưu trên Drive có quyền như tài khoản Telegram của bạn: **không chia sẻ file này**.

Cũng có thể chạy trên máy: điền `tools/.env`, đặt `TG_API_ID`/`TG_API_HASH` vào biến môi trường, rồi chạy cùng các lệnh như trong notebook.

## 3. Video có sẵn trên máy

```bash
cd tools
pip install -r requirements.txt
python encode_hls.py "D:/Videos/video.mp4" --mode auto    # giữ nguyên gốc nếu được
python encode_hls.py "D:/Videos/video.mp4" --mode abr     # 4 mức 360p–1080p, cho mạng yếu
python publish.py                                         # đẩy out/ lên R2
python publish.py --list
python publish.py --remove <id>
```

### Xem thử không cần R2

```bash
cd tools
python serve_local.py          # giữ cửa sổ này mở
# terminal khác:
cd app
flutter run -d windows --dart-define=CATALOG_URL=http://localhost:8000/catalog.json
```

Điện thoại hoặc TV cùng Wi-Fi dùng địa chỉ `LAN` mà script in ra. Nếu không kết nối được, cho phép Python qua Windows Firewall ở mạng Private. Chế độ http này chỉ mở ở bản debug.

## 4. Chạy và build app

Cần [Flutter](https://docs.flutter.dev/get-started/install) 3.22 trở lên.

```bash
cd app
flutter create --platforms=android,ios,windows,macos,linux .   # lần đầu
python tool/setup_platforms.py                                  # lần đầu: Android TV + quyền mạng
flutter pub get
flutter run -d windows --dart-define=CATALOG_URL=https://personal-stream.<ten>.workers.dev/catalog.json
```

Mở app lần đầu sẽ thấy màn hình **Nhập mã**. Mỗi người nhập mã của mình; app nhớ mã trên thiết bị đó. Muốn đổi mã thì bấm biểu tượng 🔑 trên thanh tiêu đề.

```bash
flutter build apk --release --dart-define=CATALOG_URL=...      # điện thoại Android + Android TV
flutter build windows --release --dart-define=CATALOG_URL=...
```

Cài lên Android TV: dùng `adb connect <ip-tv>` rồi `adb install build/app/outputs/flutter-apk/app-release.apk`.

## Tính năng

- Trang chủ chia hàng theo series, mỗi hàng là các tập xếp theo thứ tự. Có hàng **Xem tiếp** và ô tìm kiếm.
- Nhớ vị trí đang xem dở trên từng thiết bị.
- Vẫn mở được danh sách khi mất mạng (dùng bản catalog lưu lần trước).
- **Remote TV / bàn phím:** ←/→ tua 10 giây, ↑/↓ tua 1 phút, OK/Space để phát hoặc tạm dừng, Back để thoát.

## Chi phí

R2 tính phí lưu trữ theo GB mỗi tháng, có 10 GB miễn phí, và không tính phí băng thông tải ra. Xem giá hiện hành tại <https://developers.cloudflare.com/r2/pricing/>.

- **`--mode auto`/`copy`:** dung lượng trên R2 xấp xỉ dung lượng gốc trên Telegram.
- **`--mode abr`:** thêm 4 mức chất lượng, dung lượng lớn hơn nhiều và chạy rất chậm trên Colab.

## Hướng phát triển

- [ ] Chọn chất lượng thủ công, phụ đề `.vtt`
- [ ] Đồng bộ "xem tiếp" giữa các thiết bị
- [ ] Ảnh bìa riêng cho từng series
