"""互動式設定主播頭貼：複製一張圖到剪貼簿 → 抓下來 → 上傳。

用法：
    uv run python scripts/set_avatar.py [--api https://...] [--streamer <id>]

預設對正式機所有主播逐一詢問（--streamer 只設一位）。每位主播：把頭貼複製到剪貼簿
（瀏覽器右鍵複製圖片 / 截圖 / Finder 複製），按 Enter 抓圖上傳；s 跳過；q 結束。
只支援 macOS 剪貼簿圖片（osascript，免安裝）。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_API = "https://d12m0pzhm8b2wp.cloudfront.net"

# 把剪貼簿的圖以 PNG 寫到 outFile；沒有圖片時 return "NOIMG"。
_GRAB = '''
set outFile to POSIX file "{path}"
try
    set imgData to (the clipboard as «class PNGf»)
on error
    return "NOIMG"
end try
set fh to open for access outFile with write permission
set eof fh to 0
write imgData to fh
close access fh
return "OK"
'''


def clipboard_png(dest: Path) -> bool:
    """把剪貼簿的圖片寫成 PNG 到 dest。沒有圖片（或非 macOS）回 False。"""
    try:
        res = subprocess.run(
            ["osascript", "-e", _GRAB.format(path=str(dest))],
            capture_output=True, text=True,
        )
    except FileNotFoundError:
        return False  # 沒有 osascript（非 macOS）
    return res.stdout.strip() == "OK" and dest.exists() and dest.stat().st_size > 0


def build_multipart(field: str, filename: str, data: bytes) -> tuple[str, bytes]:
    """手工組 multipart/form-data（避免額外相依）。回 (content_type, body)。"""
    boundary = "----prismavatarboundary7b3f"
    body = b"".join([
        f"--{boundary}\r\n".encode(),
        f'Content-Disposition: form-data; name="{field}"; filename="{filename}"\r\n'.encode(),
        b"Content-Type: image/png\r\n\r\n",
        data,
        f"\r\n--{boundary}--\r\n".encode(),
    ])
    return f"multipart/form-data; boundary={boundary}", body


def upload(api: str, streamer_id: str, data: bytes) -> None:
    content_type, body = build_multipart("image", f"{streamer_id}.png", data)
    req = Request(
        f"{api}/api/streamers/{streamer_id}/avatar",
        data=body, method="POST", headers={"Content-Type": content_type},
    )
    with urlopen(req) as r:
        r.read()


def list_streamers(api: str) -> list[dict]:
    with urlopen(f"{api}/api/streamers") as r:
        return json.load(r)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default=DEFAULT_API, help="後端位址（預設正式機）")
    ap.add_argument("--streamer", help="只設這一位（主播 id）")
    args = ap.parse_args()

    streamers = list_streamers(args.api)
    if args.streamer:
        streamers = [s for s in streamers if s["id"] == args.streamer]
        if not streamers:
            sys.exit(f"找不到主播 {args.streamer}")

    for s in streamers:
        while True:
            ans = input(
                f"\n複製「{s['name']} #{s['id']}」的頭貼到剪貼簿，"
                "Enter 上傳 / s 跳過 / q 結束："
            ).strip().lower()
            if ans == "q":
                print("結束。")
                return
            if ans == "s":
                print("  跳過。")
                break
            with tempfile.TemporaryDirectory() as td:
                png = Path(td) / "clip.png"
                if not clipboard_png(png):
                    print("  ⚠ 剪貼簿沒有圖片，請先複製一張圖再按 Enter（或 s 跳過）。")
                    continue
                try:
                    upload(args.api, s["id"], png.read_bytes())
                    print(f"  ✓ 已上傳（{png.stat().st_size} bytes）")
                except (HTTPError, URLError) as exc:
                    print(f"  ✗ 上傳失敗：{exc}")
            break


if __name__ == "__main__":
    main()
