"""Application use case: source video + optional chat log -> editable project."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol, Sequence
from uuid import uuid4
from datetime import datetime, timezone

from backend.domain.model import (
    AudienceCue,
    AudienceEvent,
    AudienceEventKind,
    ChatLogSource,
    ClipAnchor,
    EditableHighlightProject,
    EditableTracks,
    EditorialAngleSnapshot,
    EffectCue,
    FilterLayer,
    GenerationMetadata,
    HighlightEvidence,
    HighlightScore,
    OutputSpec,
    ProjectSource,
    TimeRange,
    Transform,
    VideoClip,
    VideoSource,
    audience_reaction_angle,
)


@dataclass(frozen=True, slots=True)
class MediaProbeResult:
    locator: str
    duration_ms: int
    width: int
    height: int
    frame_rate: str
    has_audio: bool


@dataclass(frozen=True, slots=True)
class ChatLogReadResult:
    locator: str
    format: str
    content_sha256: str
    record_count: int
    events: tuple[AudienceEvent, ...]
    alignment_method: str = "embedded-relative-timestamp"
    alignment_offset_ms: int = 0
    time_origin: str | None = None
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class HighlightCandidate:
    source_range: TimeRange
    label: str
    signal: str
    detail: str
    raw_score: float
    normalized_score: float
    event_ids: tuple[str, ...]
    featured_event_ids: tuple[str, ...]
    effect_asset_id: str | None
    effect_text: str | None
    filter_asset_id: str | None


class MediaProbe(Protocol):
    def probe(self, locator: str) -> MediaProbeResult: ...


class ChatLogReader(Protocol):
    def read(
        self,
        locator: str,
        *,
        video_duration_ms: int | None = None,
    ) -> ChatLogReadResult: ...


class HighlightPlanner(Protocol):
    def plan(
        self,
        video: VideoSource,
        events: Sequence[AudienceEvent],
        angle: EditorialAngleSnapshot,
    ) -> tuple[HighlightCandidate, ...]: ...


class IdFactory(Protocol):
    def new(self, prefix: str) -> str: ...


class Clock(Protocol):
    def now_iso(self) -> str: ...


class UuidIdFactory:
    def new(self, prefix: str) -> str:
        return f"{prefix}_{uuid4().hex}"


class SystemClock:
    def now_iso(self) -> str:
        return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass(frozen=True, slots=True)
class GenerateEditableHighlightCommand:
    video_locator: str
    chat_log_locator: str | None = None
    title: str | None = None
    angle: EditorialAngleSnapshot | None = None


class GenerateEditableHighlightProject:
    """Orchestrate adapters while keeping the result in the canonical domain."""

    GENERATOR_ID = "prism.backend.editable-highlight"
    GENERATOR_VERSION = "0.1.0"

    def __init__(
        self,
        *,
        media_probe: MediaProbe,
        chat_log_reader: ChatLogReader,
        planner: HighlightPlanner,
        id_factory: IdFactory | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._media_probe = media_probe
        self._chat_log_reader = chat_log_reader
        self._planner = planner
        self._ids = id_factory or UuidIdFactory()
        self._clock = clock or SystemClock()

    def execute(self, command: GenerateEditableHighlightCommand) -> EditableHighlightProject:
        media = self._media_probe.probe(command.video_locator)
        source_video = VideoSource(
            source_id=self._ids.new("source"),
            locator=media.locator,
            duration_ms=media.duration_ms,
            width=media.width,
            height=media.height,
            frame_rate=media.frame_rate,
            has_audio=media.has_audio,
        )

        chat_log_source: ChatLogSource | None = None
        events: tuple[AudienceEvent, ...] = ()
        warnings: list[str] = []
        if command.chat_log_locator is not None:
            log = self._chat_log_reader.read(
                command.chat_log_locator,
                video_duration_ms=source_video.duration_ms,
            )
            in_range_events = tuple(event for event in log.events if event.at_ms < source_video.duration_ms)
            dropped = len(log.events) - len(in_range_events)
            if dropped:
                warnings.append(
                    f"Ignored {dropped} chat log event(s) at or beyond the source duration."
                )
            warnings.extend(log.warnings)
            events = in_range_events
            chat_log_source = ChatLogSource(
                locator=log.locator,
                format=log.format,
                content_sha256=log.content_sha256,
                record_count=log.record_count,
                event_count=len(events),
                alignment_method=log.alignment_method,
                alignment_offset_ms=log.alignment_offset_ms,
                time_origin=log.time_origin,
            )
        else:
            warnings.append(
                "No chat log supplied; created a manual seed clip and did not claim an AI highlight."
            )

        angle = command.angle or audience_reaction_angle()
        candidates = self._planner.plan(source_video, events, angle)
        if not candidates:
            raise RuntimeError("highlight planner returned no candidate clips")
        if command.chat_log_locator is not None and any(
            candidate.signal == "manual_seed" for candidate in candidates
        ):
            warnings.append(
                "The chat log contained no usable chat/gift events; created a manual seed clip."
            )

        event_by_id = {event.event_id: event for event in events}
        evidence: list[HighlightEvidence] = []
        clips: list[VideoClip] = []
        effects: list[EffectCue] = []
        audience_cues: list[AudienceCue] = []
        filters: list[FilterLayer] = []

        for candidate in candidates:
            evidence_id = self._ids.new("evidence")
            clip_id = self._ids.new("clip")
            evidence.append(
                HighlightEvidence(
                    evidence_id=evidence_id,
                    signal=candidate.signal,
                    source_range=candidate.source_range,
                    detail=candidate.detail,
                    raw_score=candidate.raw_score,
                    event_ids=candidate.event_ids,
                )
            )
            clips.append(
                VideoClip(
                    clip_id=clip_id,
                    source_range=candidate.source_range,
                    label=candidate.label,
                    score=HighlightScore(
                        normalized=candidate.normalized_score,
                        raw=candidate.raw_score,
                    ),
                    evidence_ids=(evidence_id,),
                    transform=Transform(),
                )
            )

            if candidate.effect_asset_id:
                effects.append(
                    EffectCue(
                        cue_id=self._ids.new("effect"),
                        anchor=ClipAnchor(
                            clip_id=clip_id,
                            offset_ms=0,
                            duration_ms=min(2_000, candidate.source_range.duration_ms),
                        ),
                        asset_id=candidate.effect_asset_id,
                        text=candidate.effect_text,
                    )
                )
            if candidate.filter_asset_id:
                filters.append(
                    FilterLayer(
                        layer_id=self._ids.new("filter"),
                        clip_id=clip_id,
                        asset_id=candidate.filter_asset_id,
                        intensity=1.0,
                    )
                )

            for event_id in candidate.featured_event_ids:
                event = event_by_id.get(event_id)
                if event is None:
                    continue
                cue = self._audience_cue(event, clip_id, candidate.source_range)
                if cue is not None:
                    audience_cues.append(cue)

        default_title = f"{Path(media.locator).stem} 精華"
        return EditableHighlightProject(
            project_id=self._ids.new("project"),
            revision=1,
            parent_revision=None,
            title=command.title.strip() if command.title and command.title.strip() else default_title,
            source=ProjectSource(video=source_video, chat_log=chat_log_source),
            angle=angle,
            video_clips=tuple(clips),
            tracks=EditableTracks(
                subtitles=(),
                effects=tuple(effects),
                audience=tuple(audience_cues),
                filters=tuple(filters),
                audio=(),
            ),
            evidence=tuple(evidence),
            output=OutputSpec(),
            generation=GenerationMetadata(
                generator_id=self.GENERATOR_ID,
                generator_version=self.GENERATOR_VERSION,
                generated_at=self._clock.now_iso(),
                input_event_count=len(events),
                warnings=tuple(warnings),
            ),
        )

    def _audience_cue(
        self,
        event: AudienceEvent,
        clip_id: str,
        clip_range: TimeRange,
    ) -> AudienceCue | None:
        if not clip_range.start_ms <= event.at_ms < clip_range.end_ms:
            return None
        offset_ms = event.at_ms - clip_range.start_ms
        duration_ms = min(3_000, clip_range.duration_ms - offset_ms)
        if duration_ms <= 0:
            return None

        if event.kind is AudienceEventKind.GIFT:
            gift = event.gift_name or "禮物"
            units = max(1, event.gift_units)
            text = event.text or f"送出 {gift} ×{units}"
            style_id = "audience.gift-card"
        else:
            text = event.text or "觀眾互動"
            style_id = "audience.chat-card"

        return AudienceCue(
            cue_id=self._ids.new("audience"),
            anchor=ClipAnchor(
                clip_id=clip_id,
                offset_ms=offset_ms,
                duration_ms=duration_ms,
            ),
            source_event_id=event.event_id,
            event_kind=event.kind,
            author=event.author,
            text=text,
            style_id=style_id,
        )
