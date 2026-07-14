"""Canonical editorial domain for an editable highlight project.

The classes in this module deliberately know nothing about HTTP, JSON field naming,
FFmpeg, or the current frontend view model.  They describe the information that
must survive every adapter so an edit can later be rendered faithfully.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import math


PROJECT_SCHEMA_VERSION = "prism.editable-highlight-project/1"


class DomainValidationError(ValueError):
    """Raised when a domain object would violate an editorial invariant."""


def _require_id(value: str, field_name: str) -> None:
    if not isinstance(value, str) or not value.strip():
        raise DomainValidationError(f"{field_name} must be a non-empty string")


def _require_finite(value: float, field_name: str) -> None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise DomainValidationError(f"{field_name} must be a finite number")


@dataclass(frozen=True, slots=True)
class TimeRange:
    """A half-open interval ``[start_ms, end_ms)`` on a media timeline."""

    start_ms: int
    end_ms: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.start_ms, int)
            or isinstance(self.start_ms, bool)
            or not isinstance(self.end_ms, int)
            or isinstance(self.end_ms, bool)
        ):
            raise DomainValidationError("time range boundaries must be integer milliseconds")
        if self.start_ms < 0:
            raise DomainValidationError("time range start_ms cannot be negative")
        if self.end_ms <= self.start_ms:
            raise DomainValidationError("time range end_ms must be greater than start_ms")

    @property
    def duration_ms(self) -> int:
        return self.end_ms - self.start_ms

    def overlaps(self, other: TimeRange) -> bool:
        return self.start_ms < other.end_ms and other.start_ms < self.end_ms

    def contains(self, other: TimeRange) -> bool:
        return self.start_ms <= other.start_ms and other.end_ms <= self.end_ms


class AudienceEventKind(str, Enum):
    CHAT = "chat"
    GIFT = "gift"
    VIEWERS = "viewers"
    STICKER = "sticker"
    SYSTEM = "system"


@dataclass(frozen=True, slots=True)
class AudienceEvent:
    event_id: str
    at_ms: int
    kind: AudienceEventKind
    author: str | None = None
    text: str | None = None
    gift_name: str | None = None
    gift_units: int = 0
    gift_value: float | None = None
    confidence: float = 1.0

    def __post_init__(self) -> None:
        _require_id(self.event_id, "event_id")
        if not isinstance(self.at_ms, int) or isinstance(self.at_ms, bool) or self.at_ms < 0:
            raise DomainValidationError("audience event at_ms must be a non-negative integer")
        if not isinstance(self.kind, AudienceEventKind):
            raise DomainValidationError("audience event kind is invalid")
        if not isinstance(self.gift_units, int) or isinstance(self.gift_units, bool) or self.gift_units < 0:
            raise DomainValidationError("gift_units must be a non-negative integer")
        if self.gift_value is not None:
            _require_finite(self.gift_value, "gift_value")
            if self.gift_value < 0:
                raise DomainValidationError("gift_value cannot be negative")
        _require_finite(self.confidence, "confidence")
        if not 0.0 <= self.confidence <= 1.0:
            raise DomainValidationError("confidence must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class VideoSource:
    source_id: str
    locator: str
    duration_ms: int
    width: int
    height: int
    frame_rate: str
    has_audio: bool

    def __post_init__(self) -> None:
        _require_id(self.source_id, "source_id")
        _require_id(self.locator, "video locator")
        if not isinstance(self.duration_ms, int) or isinstance(self.duration_ms, bool) or self.duration_ms <= 0:
            raise DomainValidationError("video duration_ms must be a positive integer")
        if self.width <= 0 or self.height <= 0:
            raise DomainValidationError("video dimensions must be positive")
        _require_id(self.frame_rate, "frame_rate")


@dataclass(frozen=True, slots=True)
class ChatLogSource:
    locator: str
    format: str
    content_sha256: str
    record_count: int
    event_count: int
    alignment_method: str
    alignment_offset_ms: int
    time_origin: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.locator, "chat log locator")
        _require_id(self.format, "chat log format")
        _require_id(self.alignment_method, "chat log alignment_method")
        if not isinstance(self.alignment_offset_ms, int) or isinstance(
            self.alignment_offset_ms, bool
        ):
            raise DomainValidationError("chat log alignment_offset_ms must be an integer")
        if len(self.content_sha256) != 64:
            raise DomainValidationError("chat log content_sha256 must be a SHA-256 hex digest")
        if self.record_count < 0 or self.event_count < 0 or self.event_count > self.record_count:
            raise DomainValidationError("chat log counts are inconsistent")


@dataclass(frozen=True, slots=True)
class ProjectSource:
    video: VideoSource
    chat_log: ChatLogSource | None = None


@dataclass(frozen=True, slots=True)
class SignalWeights:
    chat: float = 1.0
    gift: float = 1.5
    laugh: float = 1.2

    def __post_init__(self) -> None:
        for name in ("chat", "gift", "laugh"):
            value = getattr(self, name)
            _require_finite(value, f"weights.{name}")
            if value < 0:
                raise DomainValidationError(f"weights.{name} cannot be negative")


@dataclass(frozen=True, slots=True)
class EditorialAngleSnapshot:
    """Immutable generation policy captured with the result for reproducibility."""

    angle_id: str
    display_name: str
    planner_id: str
    weights: SignalWeights
    window_size_ms: int
    step_size_ms: int
    manual_seed_duration_ms: int
    max_clips: int
    max_total_duration_ms: int

    def __post_init__(self) -> None:
        _require_id(self.angle_id, "angle_id")
        _require_id(self.display_name, "angle display_name")
        _require_id(self.planner_id, "planner_id")
        if self.window_size_ms <= 0 or self.step_size_ms <= 0:
            raise DomainValidationError("window and step durations must be positive")
        if self.manual_seed_duration_ms <= 0:
            raise DomainValidationError("manual_seed_duration_ms must be positive")
        if self.max_clips <= 0 or self.max_total_duration_ms <= 0:
            raise DomainValidationError("angle limits must be positive")


def audience_reaction_angle() -> EditorialAngleSnapshot:
    """The first PRISM angle: select moments with strong audience reaction."""

    return EditorialAngleSnapshot(
        angle_id="angle.audience-reaction",
        display_name="觀眾反應精華",
        planner_id="planner.clark-commentlog-zscore+dcut-greedy/v1",
        weights=SignalWeights(),
        window_size_ms=15_000,
        step_size_ms=5_000,
        manual_seed_duration_ms=12_000,
        max_clips=3,
        max_total_duration_ms=60_000,
    )


@dataclass(frozen=True, slots=True)
class HighlightScore:
    normalized: float
    raw: float

    def __post_init__(self) -> None:
        _require_finite(self.normalized, "score.normalized")
        _require_finite(self.raw, "score.raw")
        if not 0.0 <= self.normalized <= 1.0:
            raise DomainValidationError("normalized score must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class HighlightEvidence:
    evidence_id: str
    signal: str
    source_range: TimeRange
    detail: str
    raw_score: float
    event_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_id(self.evidence_id, "evidence_id")
        _require_id(self.signal, "evidence signal")
        _require_id(self.detail, "evidence detail")
        _require_finite(self.raw_score, "evidence raw_score")
        for event_id in self.event_ids:
            _require_id(event_id, "evidence event_id")


@dataclass(frozen=True, slots=True)
class Transform:
    """Normalized framing; x/y are source-relative focal coordinates."""

    x: float = 0.5
    y: float = 0.5
    scale: float = 1.0

    def __post_init__(self) -> None:
        for name in ("x", "y", "scale"):
            _require_finite(getattr(self, name), f"transform.{name}")
        if not 0.0 <= self.x <= 1.0 or not 0.0 <= self.y <= 1.0:
            raise DomainValidationError("transform x and y must be between 0 and 1")
        if self.scale <= 0:
            raise DomainValidationError("transform scale must be positive")


@dataclass(frozen=True, slots=True)
class VideoClip:
    clip_id: str
    source_range: TimeRange
    label: str
    score: HighlightScore
    evidence_ids: tuple[str, ...]
    transform: Transform = field(default_factory=Transform)

    def __post_init__(self) -> None:
        _require_id(self.clip_id, "clip_id")
        _require_id(self.label, "clip label")
        if not self.evidence_ids:
            raise DomainValidationError("a generated video clip must reference evidence")
        for evidence_id in self.evidence_ids:
            _require_id(evidence_id, "clip evidence_id")


@dataclass(frozen=True, slots=True)
class ClipAnchor:
    """A cue range relative to a clip, stable when clips are reordered."""

    clip_id: str
    offset_ms: int
    duration_ms: int

    def __post_init__(self) -> None:
        _require_id(self.clip_id, "anchor clip_id")
        if not isinstance(self.offset_ms, int) or isinstance(self.offset_ms, bool) or self.offset_ms < 0:
            raise DomainValidationError("anchor offset_ms must be a non-negative integer")
        if not isinstance(self.duration_ms, int) or isinstance(self.duration_ms, bool) or self.duration_ms <= 0:
            raise DomainValidationError("anchor duration_ms must be a positive integer")


@dataclass(frozen=True, slots=True)
class SubtitleCue:
    cue_id: str
    anchor: ClipAnchor
    text: str
    style_id: str = "subtitle.default"

    def __post_init__(self) -> None:
        _require_id(self.cue_id, "subtitle cue_id")
        _require_id(self.text, "subtitle text")
        _require_id(self.style_id, "subtitle style_id")


@dataclass(frozen=True, slots=True)
class EffectCue:
    cue_id: str
    anchor: ClipAnchor
    asset_id: str
    text: str | None = None

    def __post_init__(self) -> None:
        _require_id(self.cue_id, "effect cue_id")
        _require_id(self.asset_id, "effect asset_id")


@dataclass(frozen=True, slots=True)
class AudienceCue:
    cue_id: str
    anchor: ClipAnchor
    source_event_id: str
    event_kind: AudienceEventKind
    author: str | None
    text: str
    style_id: str

    def __post_init__(self) -> None:
        _require_id(self.cue_id, "audience cue_id")
        _require_id(self.source_event_id, "source_event_id")
        _require_id(self.text, "audience cue text")
        _require_id(self.style_id, "audience cue style_id")


@dataclass(frozen=True, slots=True)
class FilterLayer:
    layer_id: str
    clip_id: str
    asset_id: str
    intensity: float = 1.0

    def __post_init__(self) -> None:
        _require_id(self.layer_id, "filter layer_id")
        _require_id(self.clip_id, "filter clip_id")
        _require_id(self.asset_id, "filter asset_id")
        _require_finite(self.intensity, "filter intensity")
        if not 0.0 <= self.intensity <= 1.0:
            raise DomainValidationError("filter intensity must be between 0 and 1")


@dataclass(frozen=True, slots=True)
class AudioCue:
    cue_id: str
    anchor: ClipAnchor
    asset_id: str
    gain_db: float = 0.0

    def __post_init__(self) -> None:
        _require_id(self.cue_id, "audio cue_id")
        _require_id(self.asset_id, "audio asset_id")
        _require_finite(self.gain_db, "audio gain_db")


@dataclass(frozen=True, slots=True)
class EditableTracks:
    subtitles: tuple[SubtitleCue, ...] = ()
    effects: tuple[EffectCue, ...] = ()
    audience: tuple[AudienceCue, ...] = ()
    filters: tuple[FilterLayer, ...] = ()
    audio: tuple[AudioCue, ...] = ()


@dataclass(frozen=True, slots=True)
class OutputSpec:
    width: int = 1080
    height: int = 1920
    frame_rate: str = "30/1"
    container: str = "mp4"

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise DomainValidationError("output dimensions must be positive")
        _require_id(self.frame_rate, "output frame_rate")
        _require_id(self.container, "output container")


@dataclass(frozen=True, slots=True)
class GenerationMetadata:
    generator_id: str
    generator_version: str
    generated_at: str
    input_event_count: int
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _require_id(self.generator_id, "generator_id")
        _require_id(self.generator_version, "generator_version")
        _require_id(self.generated_at, "generated_at")
        if self.input_event_count < 0:
            raise DomainValidationError("input_event_count cannot be negative")


@dataclass(frozen=True, slots=True)
class EditableHighlightProject:
    project_id: str
    revision: int
    parent_revision: int | None
    title: str
    source: ProjectSource
    angle: EditorialAngleSnapshot
    video_clips: tuple[VideoClip, ...]
    tracks: EditableTracks
    evidence: tuple[HighlightEvidence, ...]
    output: OutputSpec
    generation: GenerationMetadata
    schema_version: str = PROJECT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        _require_id(self.project_id, "project_id")
        _require_id(self.title, "project title")
        if self.schema_version != PROJECT_SCHEMA_VERSION:
            raise DomainValidationError(f"unsupported project schema_version: {self.schema_version}")
        if self.revision <= 0:
            raise DomainValidationError("project revision must be positive")
        if self.parent_revision is not None and not 0 < self.parent_revision < self.revision:
            raise DomainValidationError("parent_revision must be lower than revision")
        if not self.video_clips:
            raise DomainValidationError("project must contain at least one video clip")

        source_range = TimeRange(0, self.source.video.duration_ms)
        ids: list[str] = [self.project_id, self.source.video.source_id]
        evidence_by_id = {item.evidence_id: item for item in self.evidence}
        if len(evidence_by_id) != len(self.evidence):
            raise DomainValidationError("evidence IDs must be unique")
        ids.extend(evidence_by_id)

        clips_by_id: dict[str, VideoClip] = {}
        total_duration_ms = 0
        for clip in self.video_clips:
            if clip.clip_id in clips_by_id:
                raise DomainValidationError("video clip IDs must be unique")
            if not source_range.contains(clip.source_range):
                raise DomainValidationError(f"clip {clip.clip_id} exceeds the source video")
            missing = set(clip.evidence_ids) - evidence_by_id.keys()
            if missing:
                raise DomainValidationError(f"clip {clip.clip_id} references unknown evidence: {sorted(missing)}")
            clips_by_id[clip.clip_id] = clip
            total_duration_ms += clip.source_range.duration_ms
            ids.append(clip.clip_id)

        for item in self.evidence:
            if not source_range.contains(item.source_range):
                raise DomainValidationError(f"evidence {item.evidence_id} exceeds the source video")

        if total_duration_ms > self.angle.max_total_duration_ms:
            raise DomainValidationError("timeline exceeds the angle's maximum total duration")
        if len(self.video_clips) > self.angle.max_clips:
            raise DomainValidationError("timeline exceeds the angle's maximum clip count")

        anchored_items = (
            *self.tracks.subtitles,
            *self.tracks.effects,
            *self.tracks.audience,
            *self.tracks.audio,
        )
        for item in anchored_items:
            ids.append(item.cue_id)
            self._validate_anchor(item.anchor, clips_by_id)
        for layer in self.tracks.filters:
            ids.append(layer.layer_id)
            if layer.clip_id not in clips_by_id:
                raise DomainValidationError(f"filter {layer.layer_id} references unknown clip")

        if len(ids) != len(set(ids)):
            raise DomainValidationError("project entity IDs must be globally unique")

    @staticmethod
    def _validate_anchor(anchor: ClipAnchor, clips_by_id: dict[str, VideoClip]) -> None:
        clip = clips_by_id.get(anchor.clip_id)
        if clip is None:
            raise DomainValidationError(f"cue references unknown clip {anchor.clip_id}")
        if anchor.offset_ms + anchor.duration_ms > clip.source_range.duration_ms:
            raise DomainValidationError(f"cue on clip {anchor.clip_id} exceeds the clip duration")

    @property
    def duration_ms(self) -> int:
        return sum(clip.source_range.duration_ms for clip in self.video_clips)
