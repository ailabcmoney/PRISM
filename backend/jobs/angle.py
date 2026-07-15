"""angle job：切角 → 一支新候選片。append 進 clips，絕不觸發 clear_clips。

流程：payload(Angle) → 熱點/靜音 → plan_angle → 審片（退則 revise 一次）
     → plan_to_clip → TemplateStyler + Stylist → 擺位 → render(hash key) → 落 DB。
「撐不出片」不是 error：job 以 done 結束、warnings 帶「未產出新片」訊息。
"""
from __future__ import annotations

import json
from pathlib import Path
import tempfile
import uuid

from backend.asr.cache import load_session_transcript
from backend.catalog.ai_templates import get_ai_template
from backend.config import Settings
from backend.ingest.chat_log import AutoDetectChatLogReader
from backend.ingest.events import AudienceEvent
from backend.jobs.worker import JobHandler
from backend.llm.agents.assets import asset_ids
from backend.llm.agents.director import Director
from backend.llm.agents.reviewer import Reviewer
from backend.llm.agents.stylist import Stylist
from backend.llm.client import LLMProvider
from backend.planning.angles import Angle
from backend.planning.fancy_placement import place_fancy_texts
from backend.planning.placement import PlaceLLM, place_stickers
from backend.planning.template_styler import apply_template, retitle
from backend.planning.tighten import detect_silences
from backend.planning.to_clip import plan_to_clip
from backend.render.cliphash import clip_hash, render_key
from backend.render.compiler import compile_clip
from backend.render.poster import make_poster
from backend.signals.reaction import detect_reaction_windows
from backend.store.blobs import Storage
from backend.store.models import Job
from backend.store.repo import Repo


def chat_events(session, storage: Storage) -> list[AudienceEvent]:
    """有 log 才 materialize 來讀；任何失敗回空（熱點是加分訊號，不擋流程）。"""
    if not session.log_path:
        return []
    try:
        with storage.materialize(session.log_path) as log:
            return list(
                AutoDetectChatLogReader()
                .read(str(log), video_duration_ms=int(session.duration_sec * 1000))
                .events
            )
    except Exception:  # noqa: BLE001
        return []


def hotspot_lines(events: list[AudienceEvent], duration_sec: float) -> list[str]:
    return [
        f"[{w.start:.0f}-{w.end:.0f}s] 聊天爆量"
        for w in detect_reaction_windows(events, duration_sec)
    ]


def make_angle_handler(
    repo: Repo,
    settings: Settings,
    storage: Storage,
    llm: LLMProvider | None = None,
    place_llm: PlaceLLM | None = None,
) -> JobHandler:
    def handle(job: Job) -> list[str]:
        session = repo.get_session(job.session_id)
        if session is None:
            raise ValueError(f"session 不存在：{job.session_id}")
        if not job.payload:
            raise ValueError("angle job 沒有 payload")
        angle = Angle.model_validate(job.payload)
        template = get_ai_template(angle.template_id)
        if template is None:
            raise ValueError(f"模板不存在：{angle.template_id}")
        transcript = load_session_transcript(storage, job.session_id)
        if transcript is None:
            raise ValueError("逐字稿尚未就緒，請先完成處理")

        repo.set_job_progress(job.id, 0.05, "讀取素材與聊天熱點")
        events = chat_events(session, storage)
        hotspots = hotspot_lines(events, session.duration_sec)
        warnings: list[str] = []
        director = Director(llm)
        reviewer = Reviewer(llm)

        with storage.materialize(session.video_path) as video:
            repo.set_job_progress(job.id, 0.15, "偵測靜音")
            silences = detect_silences(Path(video))

            repo.set_job_progress(job.id, 0.25, "導演跨場選段")
            plan = director.plan_angle(
                transcript, session.duration_sec, asset_ids(), angle, hotspots
            )
            if plan is None:
                repo.set_job_progress(job.id, 0.95, "切角撐不出片")
                return [f"切角「{angle.name}」撐不出完整片段，未產出新片"]

            repo.set_job_progress(job.id, 0.5, "審片")
            verdict = reviewer.review(plan, transcript)
            if not verdict.passed:
                plan = director.revise(
                    transcript, plan, verdict, session.duration_sec, asset_ids()
                )
                if plan is None or not reviewer.review(plan, transcript).passed:
                    repo.set_job_progress(job.id, 0.95, "審片未過")
                    return [f"切角「{angle.name}」審片未過，未產出新片"]
                plan = plan.model_copy(update={"style": angle.style})  # revise 後重新收斂

            clip_id = f"{job.session_id}-angle-{uuid.uuid4().hex[:6]}"
            repo.set_job_progress(job.id, 0.6, "組多軌時間軸")
            clip = plan_to_clip(
                plan, transcript, clip_id=clip_id, session_id=job.session_id,
                silences=silences, events=events, duration_sec=session.duration_sec,
            )

            repo.set_job_progress(job.id, 0.65, "套用風格模板")
            clip, style_warns = apply_template(clip, template)
            warnings += style_warns
            excerpt = "\n".join(
                transcript.excerpt(s.src_start, s.src_end) for s in clip.segments
            )
            new_title = Stylist(llm).restyle_title(template, clip.title, excerpt)
            if new_title:
                clip = retitle(clip, new_title)

            if place_llm is not None:
                repo.set_job_progress(job.id, 0.7, "貼圖與花字版位")
                warnings += place_stickers(clip, video, place_llm)
                warnings += place_fancy_texts(clip, video, place_llm)

            repo.set_job_progress(job.id, 0.75, "render")
            with tempfile.TemporaryDirectory() as td:
                out = Path(td) / f"{clip.id}.mp4"
                result = compile_clip(clip, Path(video), out, Path(td) / f"work-{clip.id}")
                warnings += result.warnings
                data = json.loads(clip.model_dump_json(by_alias=True))
                storage.put(render_key(clip.id, clip_hash(data)), out, content_type="video/mp4")
                storage.put(f"renders/{clip.id}.mp4", out, content_type="video/mp4")
                try:
                    make_poster(out, storage, f"posters/{clip.id}.jpg", seed=clip.id)
                except Exception as exc:  # noqa: BLE001 — 縮圖失敗不擋成品
                    warnings.append(f"{clip.id} 縮圖產生失敗：{type(exc).__name__}: {exc}")

        repo.set_job_progress(job.id, 0.95, "寫入結果")
        repo.save_clip(clip.id, job.session_id, clip.model_dump_json(by_alias=True))
        repo.set_session_counts(
            job.session_id, highlight_count=len(repo.get_clips(job.session_id))
        )
        return warnings

    return handle
