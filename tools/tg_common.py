"""Phần dùng chung cho các script Telegram: đăng nhập, phân tích link t.me."""
import os
import re
import sys
from pathlib import Path

try:
    from telethon import TelegramClient
    from telethon.sessions import StringSession
    from telethon.tl.types import PeerChannel
except ImportError:
    sys.exit("Thiếu telethon. Chạy: pip install -r requirements.txt")

DEFAULT_SESSION = Path(os.environ.get("TG_SESSION_FILE", Path.home() / ".personal_stream_tg.session"))

# t.me/c/<id>/<msg> | t.me/c/<id>/<topic>/<msg> | t.me/<user>/<msg> | t.me/<user>/<topic>/<msg>
LINK_RE = re.compile(
    r"(?:https?://)?(?:t|telegram)\.me/(?:(c)/(\d+)|([A-Za-z0-9_]{4,}))/(\d+)(?:/(\d+))?",
)
VIDEO_EXT = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".ts", ".flv", ".wmv"}


async def connect(session_file: Path = DEFAULT_SESSION) -> TelegramClient:
    """Đăng nhập Telegram. Lần đầu sẽ hỏi số điện thoại + mã xác nhận (nhập trong terminal/Colab).
    Phiên đăng nhập lưu vào session_file để lần sau không phải nhập lại.
    LƯU Ý: file session có quyền như tài khoản Telegram của bạn, đừng chia sẻ."""
    api_id, api_hash = os.environ.get("TG_API_ID"), os.environ.get("TG_API_HASH")
    if not api_id or not api_hash:
        sys.exit("Thiếu TG_API_ID / TG_API_HASH (lấy ở https://my.telegram.org > API development tools)")
    saved = session_file.read_text().strip() if session_file.exists() else ""
    client = TelegramClient(StringSession(saved), int(api_id), api_hash)
    client.flood_sleep_threshold = 600  # Telegram bắt chờ thì tự chờ, tối đa 10 phút
    await client.start()
    session_file.parent.mkdir(parents=True, exist_ok=True)
    session_file.write_text(client.session.save())
    return client


def parse_links(msg) -> list[tuple[object, int]]:
    """Lấy mọi link tới tin nhắn Telegram trong text, link ẩn và nút bấm của một tin nhắn.
    Trả về [(peer, msg_id)]. peer là username (str) hoặc PeerChannel."""
    urls = []
    if msg.raw_text:
        urls.append(msg.raw_text)
    for ent in msg.entities or []:
        if getattr(ent, "url", None):
            urls.append(ent.url)
    for row in getattr(msg.reply_markup, "rows", None) or []:
        for btn in row.buttons:
            if getattr(btn, "url", None):
                urls.append(btn.url)
    out, seen = [], set()
    for text in urls:
        for m in LINK_RE.finditer(text):
            is_c, cid, user, a, b = m.groups()
            msg_id = int(b or a)  # có topic thì số cuối là id tin nhắn
            peer = PeerChannel(int(cid)) if is_c else user
            key = (str(cid or user).lower(), msg_id)
            if key not in seen:
                seen.add(key)
                out.append((peer, msg_id))
    return out


def is_video(msg) -> bool:
    f = getattr(msg, "file", None)
    if not f:
        return False
    if (f.mime_type or "").startswith("video/"):
        return True
    return Path(f.name or "").suffix.lower() in VIDEO_EXT


def peer_key(peer) -> str:
    """Dạng chuỗi lưu vào manifest: 'c/123456' hoặc 'username'."""
    return f"c/{peer.channel_id}" if isinstance(peer, PeerChannel) else str(peer)


def peer_from_key(key: str):
    return PeerChannel(int(key[2:])) if key.startswith("c/") else key


EP_RE = re.compile(r"(?:(?<![^\W\d_])(?:tập|tap|ep|episode|e)|#)\s*\.?\s*(\d{1,4})", re.IGNORECASE)


def guess_episode(*texts: str) -> int | None:
    for t in texts:
        if t:
            m = EP_RE.search(t)
            if m:
                return int(m.group(1))
    return None
