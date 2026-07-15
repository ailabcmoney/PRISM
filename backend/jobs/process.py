"""process job：session → 多軌 Clip[]，存進 DB。

= Phase 2a 的 analyse()，外加：
- ASR 快取（命中就跳過 30-60 分鐘轉錄）
- 進度回報寫進 jobs 表
- 產出的 clip 存進 clips 表、更新 session.highlight_count
- 重跑先清舊 clip（不堆疊）
"""

from __future__ import annotations

from pathlib import Path

from backend.asr.cache import load_cached_transcript, save_transcript
from backend.asr.whisper import ASRProvider, FasterWhisperASR
from backend.config import Settings
from backend.jobs.worker import JobHandler
from backend.llm.client import LLMProvider
from backend.pipeline import analyse
from backend.planning.placement import PlaceLLM, place_stickers
from backend.store.models import Job
from backend.store.repo import Repo


def make_process_handler(
    repo: Repo,
    settings: Settings,
    llm: LLMProvider | None = None,
    asr: ASRProvider | None = None,
    place_llm: PlaceLLM | None = None,
) -> JobHandler:
    def handle(job: Job) -> list[str]:
        session = repo.get_session(job.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{job.session_id}")
        video = Path(session.video_path)
        log = Path(session.log_path) if session.log_path else None

        # 1. 逐字稿：先查快取
        repo.set_job_progress(job.id, 0.05, "檢查逐字稿快取")
        transcript = load_cached_transcript(settings.transcripts_dir, video)
        if transcript is None:
            repo.set_job_progress(job.id, 0.1, "轉錄中（首次，約需數分鐘）")
            provider = asr or FasterWhisperASR()
            transcript = provider.transcribe(video)
            save_transcript(settings.transcripts_dir, video, transcript)

        # 2. 分析（沿用 Phase 2a 的 pipeline；逐字稿已備好，注入避免重轉）
        repo.set_job_progress(job.id, 0.5, "分析選段與導演")
        clips = analyse(
            video=video,
            log=log,
            duration_sec=session.duration_sec,
            session_id=session.id,
            llm=llm,
            transcript=transcript,
        )

        # 2.5 貼圖智慧版位（可注入；失敗降級保留原位）—— 存 DB 前跑，移動後的位置才會落地
        place_warnings: list[str] = []
        if place_llm is not None:
            repo.set_job_progress(job.id, 0.8, "貼圖版位")
            for clip in clips:
                place_warnings += place_stickers(clip, video, place_llm)

        # 3. 落 DB（重跑先清舊）
        repo.set_job_progress(job.id, 0.9, "寫入結果")
        repo.clear_clips(session.id)
        for clip in clips:
            repo.save_clip(clip.id, session.id, clip.model_dump_json(by_alias=True))
        repo.set_session_counts(session.id, highlight_count=len(clips))

        if not clips:
            return ["這支直播沒有產出任何精華片段（可能候選過稀或全被審片閘門退件）"]
        return place_warnings

    return handle
