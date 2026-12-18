#!/usr/bin/env python3
"""
Xem thử video đã encode (thư mục out/) mà KHÔNG cần R2.

    python serve_local.py            # mở server ở cổng 8000
    python serve_local.py --port 9000

Script tạo out/catalog.json từ các meta.json rồi phục vụ thư mục out/ qua HTTP.
Laptop chạy app với:
    flutter run -d windows --dart-define=CATALOG_URL=http://localhost:8000/catalog.json
Điện thoại / TV cùng mạng Wi-Fi: dùng địa chỉ LAN mà script in ra thay cho localhost.
"""
import argparse
import json
import socket
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent.parent / "out"

TYPES = {
    ".m3u8": "application/vnd.apple.mpegurl",
    ".ts": "video/mp2t",
    ".jpg": "image/jpeg",
    ".json": "application/json; charset=utf-8",
}


def build_catalog(out_dir: Path) -> int:
    videos = []
    for meta_file in sorted(out_dir.glob("*/meta.json")):
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        slug = meta_file.parent.name
        added = datetime.fromtimestamp(meta_file.stat().st_mtime, timezone.utc)
        videos.append({
            **meta,
            "hls": f"{slug}/master.m3u8",
            "thumb": f"{slug}/thumb.jpg",
            "added_at": added.isoformat(timespec="seconds"),
        })
    videos.sort(key=lambda v: v["added_at"], reverse=True)
    catalog = {"title": "Kho video (local)", "videos": videos,
               "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    (out_dir / "catalog.json").write_text(
        json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    return len(videos)


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, **TYPES}

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, fmt, *args):  # chỉ in lỗi, bớt rác trên terminal
        if len(args) > 1 and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    args = ap.parse_args()

    if not args.out.is_dir():
        raise SystemExit(f"Chưa có {args.out}. Chạy encode_hls.py trước.")
    n = build_catalog(args.out)
    print(f"catalog.json: {n} video")
    print(f"  Laptop : http://localhost:{args.port}/catalog.json")
    print(f"  LAN    : http://{lan_ip()}:{args.port}/catalog.json  (điện thoại/TV cùng Wi-Fi)")
    print("Ctrl+C để dừng.")
    server = ThreadingHTTPServer(("0.0.0.0", args.port),
                                 partial(Handler, directory=str(args.out)))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
