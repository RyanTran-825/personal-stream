#!/usr/bin/env python3
"""
Chuyển một hoặc nhiều video sang HLS nhiều mức chất lượng (adaptive bitrate).

Ví dụ:
    python encode_hls.py "D:/Videos/chuyen-di-da-lat.mp4"
    python encode_hls.py D:/Videos/*.mp4 --out ../out
    python encode_hls.py video.mkv --best          # nén chậm hơn, file nhỏ/đẹp hơn

Kết quả cho mỗi video:  out/<slug>/
    master.m3u8          <- playlist chính, app sẽ mở file này
    v0/ v1/ v2/          <- từng mức chất lượng (360p / 720p / 1080p ...)
    thumb.jpg            <- ảnh bìa
    meta.json            <- tiêu đề, thời lượng, ... (build_catalog.py đọc file này)
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

# (chiều cao, bitrate video, maxrate, bufsize, bitrate audio)
LADDER = [
    (360, "800k", "856k", "1200k", "96k"),
    (540, "1600k", "1712k", "2400k", "128k"),
    (720, "2800k", "2996k", "4200k", "128k"),
    (1080, "5000k", "5350k", "7500k", "192k"),
    (2160, "14000k", "14980k", "21000k", "192k"),
]
SEGMENT_SECONDS = 6
KEYFRAME_SECONDS = 2


def slugify(text: str) -> str:
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text or "video"


def probe(path: Path) -> dict:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-print_format", "json",
         "-show_streams", "-show_format", str(path)],
        capture_output=True, text=True, check=True,
    ).stdout
    data = json.loads(out)
    video = next((s for s in data["streams"] if s["codec_type"] == "video"), None)
    if video is None:
        raise ValueError(f"{path} không có luồng video")
    has_audio = any(s["codec_type"] == "audio" for s in data["streams"])
    width, height = int(video["width"]), int(video["height"])
    # Video quay dọc trên điện thoại: xoay 90/270 độ thì đổi chiều
    rotation = 0
    for sd in video.get("side_data_list", []) or []:
        if "rotation" in sd:
            rotation = abs(int(float(sd["rotation"])))
    rotation = rotation or abs(int(video.get("tags", {}).get("rotate", 0)))
    if rotation in (90, 270):
        width, height = height, width
    duration = float(data["format"].get("duration", 0) or 0)
    audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), None)
    return {"width": width, "height": height, "has_audio": has_audio, "duration": duration,
            "vcodec": video.get("codec_name", ""),
            "acodec": audio.get("codec_name", "") if audio else ""}


def pick_ladder(src_height: int):
    rungs = [r for r in LADDER if r[0] <= src_height]
    if not rungs:  # video nhỏ hơn 360p: giữ nguyên độ phân giải
        rungs = [(src_height - src_height % 2,) + LADDER[0][1:]]
    return rungs


def fix_playlists(out_dir: Path):
    """Trên Windows ffmpeg có thể ghi 'v0\\index.m3u8'; URL chỉ chấp nhận '/'."""
    for m3u8 in out_dir.rglob("*.m3u8"):
        text = m3u8.read_text(encoding="utf-8")
        if "\\" in text:
            m3u8.write_text(text.replace("\\", "/"), encoding="utf-8")


COPYABLE_VIDEO = {"h264", "hevc"}


def _hls_common(out_dir: Path) -> list[str]:
    return [
        "-f", "hls",
        "-hls_time", str(SEGMENT_SECONDS),
        "-hls_playlist_type", "vod",
        "-hls_flags", "independent_segments",
        "-hls_segment_type", "mpegts",
        "-hls_segment_filename", (out_dir / "v%v" / "seg_%04d.ts").as_posix(),
        "-master_pl_name", "master.m3u8",
    ]


def _thumb(src: Path, out_dir: Path, duration: float):
    t = min(max(duration * 0.1, 1), 60)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-ss", f"{t:.2f}", "-i", str(src), "-frames:v", "1",
                    "-vf", "scale=640:-2", "-q:v", "3", str(out_dir / "thumb.jpg")],
                   check=True)


def _remux(src: Path, out_dir: Path, info: dict, slug: str, title: str | None,
           extra_meta: dict | None) -> Path:
    """Giữ nguyên hình ảnh gốc, chỉ cắt thành các đoạn HLS. Audio lạ thì đổi sang AAC."""
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y",
           "-i", str(src), "-map", "0:v:0", "-c:v", "copy"]
    if info["has_audio"]:
        cmd += ["-map", "0:a:0"]
        cmd += ["-c:a", "copy"] if info["acodec"] in ("aac", "mp3") else \
               ["-c:a", "aac", "-b:a", "160k", "-ac", "2"]
    cmd += _hls_common(out_dir)
    cmd += ["-var_stream_map", "v:0,a:0" if info["has_audio"] else "v:0",
            (out_dir / "v%v" / "index.m3u8").as_posix()]
    print(f"\n==> {src.name}: {info['width']}x{info['height']} {info['vcodec']}, giữ nguyên chất lượng gốc")
    subprocess.run(cmd, check=True)
    fix_playlists(out_dir)
    _thumb(src, out_dir, info["duration"])
    meta = {
        "id": slug,
        "title": title or src.stem,
        "duration": round(info["duration"]),
        "width": info["width"],
        "height": info["height"],
        "qualities": [f"{info['height']}p"],
        **(extra_meta or {}),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    print(f"    xong -> {out_dir}")
    return out_dir


def encode(src: Path, out_root: Path, best: bool = False, title: str | None = None,
           slug: str | None = None, mode: str = "abr", extra_meta: dict | None = None) -> Path:
    """mode: "abr"  = encode lại nhiều mức chất lượng (chậm, mượt trên mạng yếu)
             "copy" = giữ nguyên chất lượng gốc, chỉ cắt thành HLS (vài giây/video)
             "auto" = copy nếu video đã là H.264/H.265, ngược lại abr"""
    info = probe(src)
    slug = slug or slugify(src.stem)
    out_dir = out_root / slug
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    if mode == "auto":
        mode = "copy" if info["vcodec"] in COPYABLE_VIDEO else "abr"
    if mode == "copy":
        return _remux(src, out_dir, info, slug, title, extra_meta)

    rungs = pick_ladder(info["height"])
    n = len(rungs)
    preset = "slow" if best else "veryfast"

    # filter: tách luồng video thành n bản rồi scale từng bản
    split = f"[0:v]split={n}" + "".join(f"[s{i}]" for i in range(n))
    scales = [f"[s{i}]scale=-2:{h}[v{i}]" for i, (h, *_rest) in enumerate(rungs)]
    filter_complex = ";".join([split] + scales)

    cmd = ["ffmpeg", "-hide_banner", "-y", "-i", str(src),
           "-filter_complex", filter_complex]
    for i, (h, vb, maxrate, bufsize, ab) in enumerate(rungs):
        cmd += ["-map", f"[v{i}]",
                f"-c:v:{i}", "libx264", f"-b:v:{i}", vb,
                f"-maxrate:v:{i}", maxrate, f"-bufsize:v:{i}", bufsize]
        if info["has_audio"]:
            cmd += ["-map", "0:a:0", f"-c:a:{i}", "aac", f"-b:a:{i}", ab, "-ac", "2"]
    cmd += [
        "-preset", preset, "-profile:v", "high", "-pix_fmt", "yuv420p",
        # keyframe đều đặn để các mức chất lượng chuyển qua lại mượt
        "-force_key_frames", f"expr:gte(t,n_forced*{KEYFRAME_SECONDS})",
        "-sc_threshold", "0",
        "-f", "hls",
        "-hls_time", str(SEGMENT_SECONDS),
        "-hls_playlist_type", "vod",
        "-hls_flags", "independent_segments",
        "-hls_segment_type", "mpegts",
        "-hls_segment_filename", (out_dir / "v%v" / "seg_%04d.ts").as_posix(),
        "-master_pl_name", "master.m3u8",
        "-var_stream_map",
        " ".join(f"v:{i},a:{i}" if info["has_audio"] else f"v:{i}" for i in range(n)),
        (out_dir / "v%v" / "index.m3u8").as_posix(),
    ]
    print(f"\n==> {src.name}: {info['width']}x{info['height']}, "
          f"{len(rungs)} mức ({', '.join(str(r[0]) + 'p' for r in rungs)}), preset={preset}")
    subprocess.run(cmd, check=True)
    fix_playlists(out_dir)

    # Ảnh bìa ở giây thứ 10% (tối đa 60s)
    t = min(max(info["duration"] * 0.1, 1), 60)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                    "-ss", f"{t:.2f}", "-i", str(src), "-frames:v", "1",
                    "-vf", "scale=640:-2", "-q:v", "3", str(out_dir / "thumb.jpg")],
                   check=True)

    meta = {
        "id": slug,
        "title": title or src.stem,
        "duration": round(info["duration"]),
        "width": info["width"],
        "height": info["height"],
        "qualities": [f"{r[0]}p" for r in rungs],
        **(extra_meta or {}),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2),
                                       encoding="utf-8")
    print(f"    xong -> {out_dir}")
    return out_dir


def main():
    ap = argparse.ArgumentParser(description="Encode video sang HLS nhiều mức chất lượng")
    ap.add_argument("inputs", nargs="+", type=Path, help="file video nguồn")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parent.parent / "out")
    ap.add_argument("--best", action="store_true", help="preset slow: chậm 2-3 lần, chất lượng tốt hơn")
    ap.add_argument("--title", help="tiêu đề hiển thị (chỉ dùng khi encode 1 video)")
    ap.add_argument("--mode", choices=["abr", "copy", "auto"], default="abr",
                    help="abr: nhiều mức chất lượng | copy: giữ nguyên gốc, cực nhanh | auto")
    args = ap.parse_args()

    if shutil.which("ffmpeg") is None:
        sys.exit("Chưa cài ffmpeg. Tải tại https://ffmpeg.org/download.html")

    for src in args.inputs:
        if not src.is_file():
            print(f"Bỏ qua (không thấy file): {src}")
            continue
        encode(src, args.out, args.best, args.title if len(args.inputs) == 1 else None,
               mode=args.mode)


if __name__ == "__main__":
    main()
