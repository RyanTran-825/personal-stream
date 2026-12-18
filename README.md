# Personal Stream

Xem kho video cá nhân trên **điện thoại (Android/iOS), laptop (Windows/macOS/Linux) và Android TV**: một app Flutter chạy được trên tất cả các thiết bị này.

```
Video gốc ──ffmpeg──▶ HLS nhiều mức (360p→1080p/4K) ──▶ Cloudflare R2 (+CDN) ──▶ App Flutter
             encode_hls.py                           publish.py                 media_kit (libmpv)
```

**Vì sao mượt:** video được cắt thành các đoạn 6 giây ở nhiều mức chất lượng. Player tự chọn mức phù hợp với tốc độ mạng (adaptive bitrate). Mạng yếu thì video hạ xuống 540p thay vì đứng hình. Tua tới đâu, player chỉ tải đoạn ở đó. R2 **không tính phí băng thông tải ra**, nên dù xem nhiều cũng không tốn thêm tiền mạng.

> Repo GitHub chỉ chứa **code**. Video nằm trên R2 (`.gitignore` đã chặn sẵn file video).

## Cấu trúc

```
tools/
  encode_hls.py        # video -> HLS + ảnh bìa + meta
  publish.py           # đẩy lên R2, cập nhật catalog.json
  serve_local.py       # xem thử out/ trên máy, không cần R2
  r2-cors.json         # CORS cho bucket
  .env.example
app/                   # Flutter app
  lib/main.dart
  lib/screens/         # màn hình danh sách + trình phát
  lib/widgets/video_card.dart
  lib/services/        # tải catalog, lưu vị trí xem dở
  tool/setup_platforms.py   # bật Android TV, quyền mạng
```

## 1. Chuẩn bị Cloudflare R2 (một lần)

1. Tạo tài khoản Cloudflare, vào **R2**, rồi **Create bucket**, đặt tên ví dụ `personal-stream`.
2. Vào **Settings** của bucket:
   - **Public access**: bật *r2.dev subdomain*, hoặc gắn tên miền riêng (nên dùng tên miền riêng, vì r2.dev có giới hạn tốc độ và chỉ dành cho thử nghiệm).
   - **CORS policy**: dán nội dung file `tools/r2-cors.json`.
3. Vào **R2, Manage API Tokens**, tạo token quyền *Object Read & Write* cho bucket này.
4. Chép `tools/.env.example` thành `tools/.env` rồi điền thông tin vào.

## 2. Encode và đẩy video

Cần [ffmpeg](https://ffmpeg.org/download.html) và Python 3.10 trở lên.

```bash
cd tools
pip install -r requirements.txt

python encode_hls.py "D:/Videos/Chuyến đi Đà Lạt.mp4"     # một video
python encode_hls.py D:/Videos/*.mp4                       # cả thư mục
python encode_hls.py video.mp4 --best                      # chậm hơn 2–3 lần, nét hơn ở cùng dung lượng

python publish.py              # đẩy mọi video mới trong out/
python publish.py --list       # xem danh sách
python publish.py --remove <slug>
```

Script chỉ tạo các mức chất lượng không vượt quá độ phân giải gốc. Video 1080p sẽ có 4 mức: 360/540/720/1080p. Video quay dọc trên điện thoại cũng được xử lý đúng.

Sau khi encode xong, có thể xoá thư mục `out/` vì mọi thứ đã nằm trên R2.

## Xem thử trên máy (không cần R2)

Encode một video rồi mở server local để app đọc thẳng từ thư mục `out/`:

```bash
cd tools
python encode_hls.py "D:/Videos/video-thu.mp4"
python serve_local.py                 # giữ cửa sổ này mở
```

Ở một terminal khác:

```bash
cd app
flutter run -d windows --dart-define=CATALOG_URL=http://localhost:8000/catalog.json
```

Điện thoại hoặc TV cùng Wi-Fi: dùng địa chỉ `LAN` mà `serve_local.py` in ra (ví dụ `http://192.168.1.5:8000/catalog.json`). Nếu không kết nối được, cho phép Python qua Windows Firewall (mạng Private). Chế độ http này chỉ mở ở bản debug.

## 3. Chạy app

Cần [Flutter](https://docs.flutter.dev/get-started/install) 3.22 trở lên.

```bash
cd app
flutter create --platforms=android,ios,windows,macos,linux .   # sinh thư mục nền tảng
python tool/setup_platforms.py                                  # bật Android TV + quyền mạng
flutter pub get

flutter run --dart-define=CATALOG_URL=https://<bucket-url>/catalog.json
```

Build bản cài:

```bash
flutter build apk --release --dart-define=CATALOG_URL=...      # điện thoại Android + Android TV (cùng 1 file APK)
flutter build windows --release --dart-define=CATALOG_URL=...
flutter build macos --release --dart-define=CATALOG_URL=...
flutter build ipa --dart-define=CATALOG_URL=...                # iOS, cần máy Mac + tài khoản Apple Developer
```

Cài APK lên Android TV: copy qua USB, hoặc dùng `adb connect <ip-tv>` rồi `adb install app-release.apk`.

## Tính năng

- Danh sách video dạng lưới, tìm kiếm, kéo xuống để làm mới.
- **Xem tiếp:** nhớ vị trí đang xem trên từng thiết bị.
- Chất lượng tự động theo mạng (HLS ABR), bộ đệm 64 MB.
- Vẫn mở được danh sách khi mất mạng (dùng bản catalog lưu lần trước).
- **Remote TV / bàn phím:** ←/→ tua 10 giây, ↑/↓ tua 1 phút, OK/Space để phát hoặc tạm dừng, Back để thoát.

## Chi phí ước tính

R2 chỉ tính phí lưu trữ, băng thông tải ra miễn phí. Một video 1 giờ ở 1080p khi encode 4 mức chiếm khoảng 4–5 GB. Xem bảng giá hiện hành của R2 (có hạn mức miễn phí hằng tháng) để ước lượng chi phí theo dung lượng kho của bạn.

## Lưu ý quyền riêng tư

Bucket đang ở chế độ **công khai**: ai có link `catalog.json` thì xem được. Nếu muốn khoá lại, bước tiếp theo là đặt một Cloudflare Worker phía trước R2 để kiểm tra token đăng nhập. Hãy chỉ đưa lên những video bạn có quyền chia sẻ.

## Hướng phát triển

- [ ] Đăng nhập / giới hạn người xem (Cloudflare Worker + token)
- [ ] Chọn chất lượng thủ công, phụ đề `.vtt`
- [ ] Bộ sưu tập / thư mục, sắp xếp
- [ ] Đồng bộ "xem tiếp" giữa các thiết bị
