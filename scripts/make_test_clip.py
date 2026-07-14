"""從真實直播切一段測試素材（影片 + 對應的 log）。

74 分鐘影片跑 ASR 要 30-60 分鐘，開發時用不起。切一段含已知 chat 峰值的短片段。

log 也必須跟著切。chat_log.py 的對齊方式是：

    video_origin = owner_leave 的時間 - 影片長度
    at_ms        = 該則留言的絕對時間 - video_origin

所以要讓切出來的 log 對切出來的影片自我對齊，只要**改寫 owner_leave 的時間**：

    clip_origin  = video_origin + start
    owner_leave' = clip_origin + duration

再把落在片段外的留言丟掉。不丟的話，chat_reaction_strength 會拿整場的留言密度
當基線，把片段內的相對強度算歪。

用法：
    uv run python scripts/make_test_clip.py --start 180 --duration 480
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import subprocess

REPO_ROOT = Path(__file__).resolve().parent.parent
DATA = Path.home() / "langlive-hackathon-data"
OUT_DIR = REPO_ROOT / ".local" / "testdata"

KIBANA_TIME = "%b %d, %Y @ %H:%M:%S.%f"


def _utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def _probe_duration(video: Path) -> float:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(video)],
        capture_output=True,
        text=True,
        check=True,
    )
    return float(out.stdout.strip())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video-id", default="3654414")
    ap.add_argument("--start", type=float, default=180.0, help="原片起點（秒）")
    ap.add_argument("--duration", type=float, default=480.0, help="長度（秒）")
    args = ap.parse_args()

    src_video = DATA / f"{args.video_id}_video.mp4"
    src_log = DATA / f"{args.video_id}_log.csv"
    if not src_video.exists():
        raise SystemExit(f"❌ 找不到 {src_video}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    out_video = OUT_DIR / "clip8min.mp4"
    out_log = OUT_DIR / "clip8min_log.csv"

    # 影片：重新編碼（不用 -c copy，避免關鍵幀對不上導致開頭黑畫面）
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-ss", str(args.start), "-i", str(src_video),
         "-t", str(args.duration), "-c:v", "libx264", "-preset", "veryfast",
         "-c:a", "aac", str(out_video)],
        check=True,
    )
    actual = _probe_duration(out_video)
    print(f"✅ 影片：{out_video}（{actual:.1f}s）")

    rows = list(csv.DictReader(src_log.read_text(encoding="utf-8-sig").splitlines()))
    decoded = [(row, json.loads(row["message"])) for row in rows]

    leave = max(
        _utc(p["time"]) for _, p in decoded if p.get("msg") == "owner_leave" and p.get("time")
    )
    created = min(
        ((row, p) for row, p in decoded if p.get("msg") == "onRoomCreated" and p.get("time")),
        key=lambda pair: _utc(pair[1]["time"]),
    )[0]

    src_origin = leave - timedelta(seconds=_probe_duration(src_video))
    clip_origin = src_origin + timedelta(seconds=args.start)
    clip_end = clip_origin + timedelta(seconds=actual)

    kept: list[dict[str, str]] = [created]  # 對齊必備的錨點，parser 要求它存在
    chats = 0
    for row, payload in decoded:
        if payload.get("msg") != "msg":
            continue
        content = payload.get("c")
        if not isinstance(content, dict) or content.get("type", 0) != 0:
            continue
        at = datetime.fromtimestamp(float(content["at"]) / 1000, tz=timezone.utc)
        if clip_origin <= at <= clip_end:
            kept.append(row)
            chats += 1

    # owner_leave 改寫成「片段結束時刻」，parser 才會把 video_origin 算成片段起點
    leave_row, leave_payload = next(
        (row, p) for row, p in decoded if p.get("msg") == "owner_leave" and p.get("time")
    )
    leave_payload["time"] = clip_end.isoformat().replace("+00:00", "Z")
    kept.append({
        "@timestamp": clip_end.strftime(KIBANA_TIME)[:-3],
        "message": json.dumps(leave_payload, ensure_ascii=False),
        "msg": "owner_leave",
    })

    with out_log.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["@timestamp", "message", "msg"])
        writer.writeheader()
        writer.writerows(kept)
    print(f"✅ log：{out_log}（{chats} 則留言 + 2 個對齊錨點）")
    print(f"   片段涵蓋原片 {args.start:.0f}s – {args.start + actual:.0f}s")


if __name__ == "__main__":
    main()
