#!/usr/bin/env python3
"""
Telegram -> HLS -> R2, đọc danh sách từ manifest.json (tạo bởi telegram_scan.py).

    python telegram_pipeline.py manifest.json                 # mặc định --mode auto
    python telegram_pipeline.py manifest.json --mode abr      # encode nhiều mức (chậm hơn nhiều)
    python telegram_pipeline.py manifest.json --series "Tên series"   # chỉ làm 1 series

- Tập nào đã có trên R2 (trong catalog.json) thì bỏ qua -> dừng giữa chừng, chạy lại là làm tiếp.
- Tải tập kế tiếp trong lúc đang xử lý tập hiện tại.
- Xong tập nào xoá file tạm tập đó, nên chỉ cần vài chục GB ổ trống.
"""
import argparse
import asyncio
import json
import shutil
import time
import traceback
from pathlib import Path

from tg_common import connect, peer_from_key
import encode_hls
import publish

TMP = Path("/tmp/ps_work") if Path("/tmp").exists() else Path.home() / "ps_work"


def episode_id(series_title: str, ep: int) -> str:
    return f"{encode_hls.slugify(series_title)[:60]}--e{ep:03d}"


async def download(client, ref: str, dest_dir: Path) -> Path:
    chat_key, msg_id = ref.rsplit(":", 1)
    entity = await client.get_entity(peer_from_key(chat_key))
    msg = await client.get_messages(entity, ids=int(msg_id))
    if msg is None or msg.file is None:
        raise RuntimeError(f"không lấy được tin nhắn {ref}")
    dest_dir.mkdir(parents=True, exist_ok=True)
    ext = msg.file.ext or ".mp4"
    total = msg.file.size or 0
    t0, last = time.time(), [0.0]

    def progress(done, _total):
        now = time.time()
        if now - last[0] > 5 or done == total:
            last[0] = now
            speed = done / max(now - t0, 1e-6) / 1e6
            print(f"\r    tải {done / 1e6:,.0f}/{total / 1e6:,.0f} MB  ({speed:.1f} MB/s)",
                  end="", flush=True)

    path = await client.download_media(msg, file=str(dest_dir / f"source{ext}"),
                                       progress_callback=progress)
    print()
    return Path(path)


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("manifest", type=Path)
    ap.add_argument("--mode", choices=["auto", "copy", "abr"], default="auto")
    ap.add_argument("--series", help="chỉ xử lý series có tên chứa chuỗi này")
    ap.add_argument("--max", type=int, default=None, help="dừng sau N tập (để thử)")
    args = ap.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    publish.load_env()
    s3, bucket = publish.client(), __import__("os").environ["R2_BUCKET"]
    catalog = publish.get_catalog(s3, bucket)
    done = {v["id"] for v in catalog["videos"]}

    jobs = []
    for s in manifest["series"]:
        if args.series and args.series.lower() not in s["title"].lower():
            continue
        sid = encode_hls.slugify(s["title"])[:60]
        for ep in s["episodes"]:
            vid = episode_id(s["title"], ep["episode"])
            if vid not in done:
                jobs.append((s["title"], sid, ep, vid))
    if args.max:
        jobs = jobs[: args.max]
    gb = sum(j[2]["size_mb"] for j in jobs) / 1000
    print(f"Cần xử lý {len(jobs)} tập (~{gb:.0f} GB), bỏ qua {len(done)} tập đã có.")
    if not jobs:
        return

    client = await connect()
    queue: asyncio.Queue = asyncio.Queue(maxsize=1)  # tải trước tối đa 1 tập
    failed = []

    async def producer():
        for title, sid, ep, vid in jobs:
            work = TMP / vid
            print(f"\n[{vid}] {title} – tập {ep['episode']}")
            try:
                src = await download(client, ep["ref"], work)
                await queue.put((title, sid, ep, vid, src))
            except Exception as e:
                failed.append((vid, f"tải: {e}"))
                shutil.rmtree(work, ignore_errors=True)
        await queue.put(None)

    def process(title, sid, ep, vid, src: Path):
        work = src.parent
        try:
            out = encode_hls.encode(
                src, work / "out", title=f"Tập {ep['episode']}", slug=vid, mode=args.mode,
                extra_meta={"series": title, "series_id": sid, "episode": ep["episode"]},
            )
            src.unlink(missing_ok=True)  # giải phóng ổ trước khi upload
            publish.publish_dir(s3, bucket, out, catalog)
        finally:
            shutil.rmtree(work, ignore_errors=True)

    async def consumer():
        n = 0
        while (item := await queue.get()) is not None:
            vid = item[3]
            try:
                await asyncio.to_thread(process, *item)
                n += 1
                print(f"    ✓ {vid}  ({n}/{len(jobs)})")
            except Exception as e:
                traceback.print_exc()
                failed.append((vid, f"xử lý: {e}"))

    await asyncio.gather(producer(), consumer())
    await client.disconnect()
    print(f"\nHoàn tất. Lỗi: {len(failed)}")
    for vid, err in failed:
        print(f"  ✗ {vid}: {err}")
    if failed:
        print("Chạy lại lệnh này để thử lại các tập lỗi.")


if __name__ == "__main__":
    asyncio.run(main())
