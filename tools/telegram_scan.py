#!/usr/bin/env python3
"""
Quét nhóm Telegram: mỗi post có link -> 1 series, đi theo link để tìm các tập video.
Kết quả là file manifest.json để bạn xem/sửa trước khi chạy telegram_pipeline.py.

    # Xem thử cấu trúc 5 post đầu (in ra text + link, không tải gì)
    python telegram_scan.py --group <tên_nhóm hoặc link> --inspect 5

    # Quét thật
    python telegram_scan.py --group <tên_nhóm> --out manifest.json
    python telegram_scan.py --group <tên_nhóm> --follow 30   # link chỉ trỏ tập 1, các tập nối tiếp sau đó

--group nhận: @username, link t.me/..., hoặc ID số (-100...).
Cần biến môi trường TG_API_ID, TG_API_HASH.
"""
import argparse
import re
import asyncio
import json
from pathlib import Path

from tg_common import (connect, guess_episode, is_video, parse_links, peer_key)

from telethon.errors import RPCError
from telethon.tl.types import Channel


def first_line(text: str, limit: int = 90) -> str:
    for line in (text or "").splitlines():
        line = re.sub(r"[*_`]+", "", line).strip(" #|-•📺🎬▶️:")
        if line and "t.me/" not in line:
            return line[:limit]
    return ""


def ep_info(msg, chat_key: str) -> dict:
    f = msg.file
    return {
        "ref": f"{chat_key}:{msg.id}",
        "file_name": f.name or "",
        "caption": first_line(msg.raw_text or "", 120),
        "size_mb": round((f.size or 0) / 1e6, 1),
        "duration": int(getattr(f, "duration", 0) or 0),
    }


async def resolve(client, peer, msg_id: int, follow: int, depth: int = 0) -> tuple[list[dict], list[str]]:
    """Trả về (danh sách tập, danh sách lỗi) cho một link."""
    errors = []
    try:
        entity = await client.get_entity(peer)
        msg = await client.get_messages(entity, ids=msg_id)
    except (RPCError, ValueError) as e:
        return [], [f"{peer_key(peer)}/{msg_id}: {type(e).__name__} (chưa tham gia kênh đó?)"]
    if msg is None:
        return [], [f"{peer_key(peer)}/{msg_id}: tin nhắn không tồn tại"]
    chat_key = f"c/{entity.id}" if isinstance(entity, Channel) else str(peer)

    eps = []
    if is_video(msg):
        targets = [msg]
        if msg.grouped_id:  # album: lấy cả nhóm
            near = await client.get_messages(entity, ids=list(range(msg_id - 10, msg_id + 11)))
            targets = [m for m in near if m and m.grouped_id == msg.grouped_id and is_video(m)]
        if follow:
            async for m in client.iter_messages(entity, min_id=msg_id, reverse=True, limit=follow * 3):
                if is_video(m) and m.id not in {t.id for t in targets}:
                    targets.append(m)
                    if len(targets) > follow:
                        break
        eps = [ep_info(m, chat_key) for m in targets]
    elif depth < 2:  # tin nhắn chỉ có link -> đi tiếp
        for p2, id2 in parse_links(msg):
            e2, err2 = await resolve(client, p2, id2, follow, depth + 1)
            eps += e2
            errors += err2
    return eps, errors


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--group", required=True)
    ap.add_argument("--out", type=Path, default=Path("manifest.json"))
    ap.add_argument("--limit", type=int, default=None, help="chỉ quét N post mới nhất")
    ap.add_argument("--inspect", type=int, metavar="N", help="in N post đầu để xem cấu trúc")
    ap.add_argument("--follow", type=int, default=0,
                    help="sau tập được link tới, lấy thêm tối đa N video liền kề")
    args = ap.parse_args()

    client = await connect()
    group = int(args.group) if args.group.lstrip("-").isdigit() else args.group
    entity = await client.get_entity(group)
    print(f"Nhóm: {getattr(entity, 'title', group)}")

    if args.inspect:
        async for m in client.iter_messages(entity, limit=args.inspect):
            print("=" * 70, f"\n#{m.id} | video={is_video(m)}\n{(m.raw_text or '')[:400]}")
            for p, i in parse_links(m):
                print(f"   -> link: {peer_key(p)}/{i}")
        return

    series, seen = [], set()
    async for post in client.iter_messages(entity, limit=args.limit, reverse=True):
        links = parse_links(post)
        if not links:
            continue
        title = first_line(post.raw_text) or f"Series {post.id}"
        print(f"\n[{post.id}] {title}: {len(links)} link")
        eps, errors = [], []
        for peer, mid in links:
            e, err = await resolve(client, peer, mid, args.follow)
            eps += [x for x in e if x["ref"] not in seen]
            seen.update(x["ref"] for x in e)
            errors += err
        guesses = [guess_episode(ep["caption"], ep["file_name"]) for ep in eps]
        if None in guesses or len(set(guesses)) != len(guesses):
            guesses = list(range(1, len(eps) + 1))  # đoán không chắc -> đánh số theo thứ tự
        for ep, n in zip(eps, guesses):
            ep["episode"] = n
        eps.sort(key=lambda x: x["episode"])
        print(f"    {len(eps)} tập, {sum(x['size_mb'] for x in eps) / 1000:.1f} GB"
              + (f", {len(errors)} lỗi" if errors else ""))
        series.append({"title": title, "post": post.id, "episodes": eps, "errors": errors})

    manifest = {"group": args.group, "series": series}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    total = sum(len(s["episodes"]) for s in series)
    gb = sum(e["size_mb"] for s in series for e in s["episodes"]) / 1000
    print(f"\nXong: {len(series)} series, {total} tập, ~{gb:.0f} GB -> {args.out}")
    print("Mở manifest.json kiểm tra tên series/số tập, sửa nếu cần, rồi chạy telegram_pipeline.py")


if __name__ == "__main__":
    asyncio.run(main())
