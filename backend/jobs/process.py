"""process job：session → 多軌 Clip[]，存進 DB。

= Phase 2a 的 analyse()，外加：
- ASR 快取（命中就跳過 30-60 分鐘轉錄）
- 進度回報寫進 jobs 表
- 產出的 clip 存進 clips 表、更新 session.highlight_count
- 重跑先清舊 clip（不堆疊）

來源影片與 log 從 Storage materialize 下來給 whisper / chat / 貼圖版位（只能吃本機路徑）。
"""

from __future__ import annotations

from contextlib import nullcontext
import json
from pathlib import Path
import tempfile

from backend.asr.cache import load_cached_transcript, save_session_transcript, save_transcript
from backend.asr.whisper import ASRProvider, FasterWhisperASR
from backend.config import Settings
from backend.jobs.worker import JobHandler
from backend.llm.client import LLMProvider
from backend.pipeline import analyse
from backend.planning.fancy_placement import place_fancy_texts
from backend.planning.placement import PlaceLLM, place_stickers
from backend.render.cliphash import clip_hash, render_key
from backend.render.compiler import compile_clip
from backend.render.poster import make_poster
from backend.store.blobs import Storage
from backend.store.models import Job
from backend.store.repo import Repo


def _render_previews(clips, source: Path, storage: Storage) -> list[str]:
    """對每支候選 inline render → renders/{id}.mp4。影片只下載一次；單支失敗降級成 warning。"""
    warnings: list[str] = []
    for clip in clips:
        try:
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / f"{clip.id}.mp4"
                result = compile_clip(clip, source, out, Path(td) / f"work-{clip.id}")
                data = json.loads(clip.model_dump_json(by_alias=True))  # 與落 DB 同形
                storage.put(render_key(clip.id, clip_hash(data)), out, content_type="video/mp4")
                storage.put(f"renders/{clip.id}.mp4", out, content_type="video/mp4")
                warnings += result.warnings
                try:
                    make_poster(out, storage, f"posters/{clip.id}.jpg", seed=clip.id)
                except Exception as exc:  # noqa: BLE001 — 縮圖失敗不擋 render
                    warnings.append(f"{clip.id} 縮圖產生失敗：{type(exc).__name__}: {exc}")
        except Exception as exc:  # noqa: BLE001 — 單支 render 失敗不擋其餘與整個 job
            warnings.append(f"{clip.id} 預覽 render 失敗：{type(exc).__name__}: {exc}")
    return warnings


def make_process_handler(
    repo: Repo,
    settings: Settings,
    storage: Storage,
    llm: LLMProvider | None = None,
    asr: ASRProvider | None = None,
    place_llm: PlaceLLM | None = None,
) -> JobHandler:
    def handle(job: Job) -> list[str]:
        session = repo.get_session(job.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{job.session_id}")

        place_warnings: list[str] = []
        with storage.materialize(session.video_path) as video:
            # 0. 原檔縮圖：一開始就抽（source 已 materialize）。失敗只記 warning、不擋 job。
            try:
                make_poster(
                    Path(video), storage, f"posters/{session.id}.jpg",
                    seed=session.id, duration=session.duration_sec,
                )
            except Exception as exc:  # noqa: BLE001
                place_warnings.append(f"原檔縮圖產生失敗：{type(exc).__name__}: {exc}")
            log_cm = (
                storage.materialize(session.log_path)
                if session.log_path
                else nullcontext(None)
            )
            with log_cm as log:
                # 1. 逐字稿：先查快取
                repo.set_job_progress(job.id, 0.05, "檢查逐字稿快取")
                transcript = load_cached_transcript(storage, video)
                if transcript is None:
                    repo.set_job_progress(job.id, 0.1, "轉錄中（首次，約需數分鐘）")
                    provider = asr or FasterWhisperASR()
                    transcript = provider.transcribe(video)
                    save_transcript(storage, video, transcript)

                # 1.5 存一份 session-scoped 逐字稿，給 transcript 端點反查。
                save_session_transcript(storage, session.id, transcript)

                # 2. 分析（沿用 Phase 2a 的 pipeline；逐字稿已備好，注入避免重轉）
                repo.set_job_progress(job.id, 0.5, "分析選段與導演")
                clips = analyse(
                    video=video,
                    log=Path(log) if log else None,
                    duration_sec=session.duration_sec,
                    session_id=session.id,
                    llm=llm,
                    transcript=transcript,
                )

                # 2.5 貼圖 + 花字智慧版位（可注入；失敗降級保留原位）—— 需在 video 還
                # materialize 著時跑，且在存 DB 前，移動後的位置才會落地。花字避開字幕/
                # 標題/同時段其他花字/人臉，用同一個看畫面的 placer。
                if place_llm is not None:
                    repo.set_job_progress(job.id, 0.8, "貼圖與花字版位")
                    for clip in clips:
                        place_warnings += place_stickers(clip, video, place_llm)
                        place_warnings += place_fancy_texts(clip, video, place_llm)

                # 2.6 預先 render 每支候選：影片還 materialize 著，只下載一次。
                repo.set_job_progress(job.id, 0.85, "預覽 render")
                place_warnings += _render_previews(clips, Path(video), storage)

        # 3. 落 DB（重跑先清舊）
        repo.set_job_progress(job.id, 0.9, "寫入結果")
        repo.clear_generated_clips(session.id)
        for clip in clips:
            repo.save_clip(clip.id, session.id, clip.model_dump_json(by_alias=True))
        repo.set_session_counts(
            session.id, highlight_count=len(repo.get_clips(session.id))
        )

        if not clips:
            return ["這支直播沒有產出任何精華片段（可能候選過稀或全被審片閘門退件）"]
        return place_warnings

    return handle
