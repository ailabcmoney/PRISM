import subprocess
from pathlib import Path

from backend.ingest.events import AudienceEvent, AudienceEventKind
from backend.planning.models import ClipSegment
from backend.planning.tighten import detect_silences, tighten_ranges


def _chat(ms):
    return AudienceEvent(event_id=f"c{ms}", at_ms=ms, kind=AudienceEventKind.CHAT)


def test_no_silence_is_noop():
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], [], [], 100.0)
    assert groups == [[(10.0, 18.0)]]


def test_quiet_silence_is_cut():
    # 真實靜音 [13,16]（3s）在段內、聊天冷 → 切成兩塊，留 PAD 邊
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], [(13.0, 16.0)], [], 100.0)
    assert len(groups[0]) == 2
    (a0, b0), (a1, b1) = groups[0]
    assert b0 < a1  # 靜音被丟掉
    assert abs(b0 - 13.15) < 0.01 and abs(a1 - 15.85) < 0.01  # 留 0.15 PAD


def test_active_chat_silence_is_kept():
    events = [_chat(ms) for ms in range(13000, 16000, 100)]  # 靜音內聊天爆量
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], [(13.0, 16.0)], events, 100.0)
    assert len(groups[0]) == 1  # 聊天在動 → 保留


def test_short_silence_not_cut():
    groups = tighten_ranges([ClipSegment(start=10.0, end=18.0)], [(13.0, 13.5)], [], 100.0)
    assert groups == [[(10.0, 18.0)]]  # 0.5s < 門檻，不切


def test_detect_silences_finds_real_gap(tmp_path):
    # 1s 音 + 1.5s 靜音 + 1s 音 → 應抓到中間那段靜音
    a = tmp_path / "a.m4a"
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
         "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono:d=1.5",
         "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
         "-filter_complex", "[0][1][2]concat=n=3:v=0:a=1", "-c:a", "aac", str(a)],
        check=True,
    )
    sils = detect_silences(a)
    assert any(s < 1.3 and e > 1.7 for s, e in sils)


def test_detect_silences_bad_file_returns_empty(tmp_path):
    assert detect_silences(tmp_path / "nope.mp4") == []
