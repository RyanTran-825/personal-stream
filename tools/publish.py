#!/usr/bin/env python3
"""
Đẩy video đã encode (thư mục out/) lên Cloudflare R2 và cập nhật catalog.json.

    python publish.py                    # đẩy mọi video trong out/ chưa có trên R2
    python publish.py chuyen-di-da-lat   # chỉ đẩy video có slug này
    python publish.py --force            # đẩy lại tất cả, kể cả đã có
    python publish.py --remove <slug>    # xoá video khỏi R2 và khỏi catalog
    python publish.py --list             # xem catalog hiện tại

Cấu hình đọc từ tools/.env (xem .env.example).
"""
import argparse
import json
import mimetypes
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

try:
    import boto3
    from botocore.config import Config
    from botocore.exceptions import ClientError
except ImportError:
    sys.exit("Thiếu boto3. Chạy: pip install -r requirements.txt")

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE.parent / "out"
CATALOG_KEY = "catalog.json"
PREFIX = "videos"

CONTENT_TYPES = {
    ".m3u8": "application/vnd.apple.mpegurl",
    ".ts": "video/mp2t",
    ".m4s": "video/iso.segment",
    ".mp4": "video/mp4",
    ".jpg": "image/jpeg",
    ".json": "application/json; charset=utf-8",
}


def load_env():
    env_file = HERE / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    need = ["R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY", "R2_BUCKET"]
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        sys.exit(f"Thiếu cấu hình: {', '.join(missing)} (điền vào tools/.env)")


def client():
    return boto3.client(
        "s3",
        endpoint_url=f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
        aws_access_key_id=os.environ["R2_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["R2_SECRET_ACCESS_KEY"],
        region_name="auto",
        config=Config(retries={"max_attempts": 5, "mode": "standard"},
                      max_pool_connections=16),
    )


def get_catalog(s3, bucket) -> dict:
    try:
        body = s3.get_object(Bucket=bucket, Key=CATALOG_KEY)["Body"].read()
        return json.loads(body)
    except ClientError as e:
        if e.response["Error"]["Code"] in ("NoSuchKey", "404"):
            return {"title": os.environ.get("LIBRARY_TITLE", "Kho video"), "videos": []}
        raise


def put_catalog(s3, bucket, catalog: dict):
    catalog["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    catalog["videos"].sort(key=lambda v: (v.get("series", ""), v.get("episode", 0), v.get("title", "")))
    s3.put_object(
        Bucket=bucket, Key=CATALOG_KEY,
        Body=json.dumps(catalog, ensure_ascii=False, indent=2).encode("utf-8"),
        ContentType=CONTENT_TYPES[".json"],
        CacheControl="public, max-age=60",
    )


def upload_dir(s3, bucket, local: Path, slug: str):
    files = [p for p in local.rglob("*") if p.is_file() and p.name != "meta.json"]

    def up(p: Path):
        key = f"{PREFIX}/{slug}/{p.relative_to(local).as_posix()}"
        ctype = CONTENT_TYPES.get(p.suffix.lower()) or mimetypes.guess_type(p.name)[0] \
            or "application/octet-stream"
        # segment và playlist VOD không bao giờ đổi -> cache lâu
        cache = "public, max-age=31536000, immutable"
        s3.upload_file(str(p), bucket, key,
                       ExtraArgs={"ContentType": ctype, "CacheControl": cache})

    total = len(files)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for i, _ in enumerate(pool.map(up, files), 1):
            if i % 20 == 0 or i == total:
                print(f"\r    {i}/{total} file", end="", flush=True)
    print()


def delete_prefix(s3, bucket, prefix: str):
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        objs = [{"Key": o["Key"]} for o in page.get("Contents", [])]
        if objs:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": objs})


def publish_dir(s3, bucket, d: Path, catalog: dict, force: bool = False) -> bool:
    """Đẩy một thư mục video đã encode (có meta.json) và cập nhật catalog ngay."""
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    slug = meta["id"]
    by_id = {v["id"]: v for v in catalog["videos"]}
    if slug in by_id and not force:
        print(f"Bỏ qua {slug} (đã có, dùng --force để đẩy lại)")
        return False
    print(f"==> Đẩy {slug}")
    upload_dir(s3, bucket, d, slug)
    by_id[slug] = {
        **meta,
        "hls": f"{PREFIX}/{slug}/master.m3u8",
        "thumb": f"{PREFIX}/{slug}/thumb.jpg",
        "added_at": by_id.get(slug, {}).get("added_at")
        or datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    catalog["videos"] = list(by_id.values())
    put_catalog(s3, bucket, catalog)  # cập nhật sau mỗi video, lỡ dừng giữa chừng vẫn giữ được
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slugs", nargs="*", help="chỉ đẩy các video này (mặc định: tất cả trong out/)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--remove", metavar="SLUG")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()

    load_env()
    s3, bucket = client(), os.environ["R2_BUCKET"]
    catalog = get_catalog(s3, bucket)
    by_id = {v["id"]: v for v in catalog["videos"]}

    if args.list:
        for v in catalog["videos"]:
            print(f"{v['id']:40} {v['title']}")
        print(f"\nTổng: {len(catalog['videos'])} video")
        return

    if args.remove:
        delete_prefix(s3, bucket, f"{PREFIX}/{args.remove}/")
        catalog["videos"] = [v for v in catalog["videos"] if v["id"] != args.remove]
        put_catalog(s3, bucket, catalog)
        print(f"Đã xoá {args.remove}")
        return

    dirs = sorted(d for d in OUT_DIR.iterdir() if (d / "meta.json").exists()) \
        if OUT_DIR.exists() else []
    if args.slugs:
        dirs = [d for d in dirs if d.name in args.slugs]
    if not dirs:
        sys.exit("Không có video nào trong out/. Chạy encode_hls.py trước.")

    for d in dirs:
        publish_dir(s3, bucket, d, catalog, force=args.force)

    base = os.environ.get("PUBLIC_BASE_URL", "<PUBLIC_BASE_URL>").rstrip("/")
    print(f"\nXong. Catalog: {base}/{CATALOG_KEY}")


if __name__ == "__main__":
    main()
