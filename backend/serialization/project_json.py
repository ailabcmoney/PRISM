"""Canonical JSON persistence for editable highlight projects.

This is an internal artifact format, not the frontend HTTP contract.  API
presenters may project it into a different shape without changing the domain.
"""

from __future__ import annotations

from dataclasses import fields, is_dataclass
from enum import Enum
import json
from pathlib import Path
from typing import Any, Mapping

from backend.domain.model import (
    PROJECT_SCHEMA_VERSION,
    AudioCue,
    AudienceCue,
    AudienceEventKind,
    ChatLogSource,
    ClipAnchor,
    DomainValidationError,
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
    SignalWeights,
    SubtitleCue,
    TimeRange,
    Transform,
    VideoClip,
    VideoSource,
)


class ProjectFormatError(ValueError):
    pass


def _encode(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if is_dataclass(value):
        return {item.name: _encode(getattr(value, item.name)) for item in fields(value)}
    if isinstance(value, tuple):
        return [_encode(item) for item in value]
    if isinstance(value, list):
        return [_encode(item) for item in value]
    if isinstance(value, dict):
        return {key: _encode(item) for key, item in value.items()}
    return value


def project_to_dict(project: EditableHighlightProject) -> dict[str, Any]:
    return _encode(project)


def project_to_json(project: EditableHighlightProject, *, indent: int = 2) -> str:
    return json.dumps(project_to_dict(project), ensure_ascii=False, indent=indent) + "\n"


def dump_project(project: EditableHighlightProject, path: str | Path) -> Path:
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.tmp")
    temporary.write_text(project_to_json(project), encoding="utf-8")
    temporary.replace(destination)
    return destination


def load_project(path: str | Path) -> EditableHighlightProject:
    source = Path(path)
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ProjectFormatError(f"project file does not exist: {source}") from exc
    except json.JSONDecodeError as exc:
        raise ProjectFormatError(f"invalid project JSON: {exc.msg}") from exc
    return project_from_dict(payload)


def project_from_dict(payload: object) -> EditableHighlightProject:
    if not isinstance(payload, Mapping):
        raise ProjectFormatError("project JSON must be an object")
    try:
        schema_version = str(payload["schema_version"])
        if schema_version != PROJECT_SCHEMA_VERSION:
            raise ProjectFormatError(f"unsupported project schema_version: {schema_version}")

        source_data = _mapping(payload["source"], "source")
        video_data = _mapping(source_data["video"], "source.video")
        chat_data_raw = source_data.get("chat_log")
        chat_log = None
        if chat_data_raw is not None:
            chat_data = _mapping(chat_data_raw, "source.chat_log")
            chat_log = ChatLogSource(
                locator=str(chat_data["locator"]),
                format=str(chat_data["format"]),
                content_sha256=str(chat_data["content_sha256"]),
                record_count=int(chat_data["record_count"]),
                event_count=int(chat_data["event_count"]),
                alignment_method=str(chat_data["alignment_method"]),
                alignment_offset_ms=int(chat_data["alignment_offset_ms"]),
                time_origin=_optional_str(chat_data.get("time_origin")),
            )
        source = ProjectSource(
            video=VideoSource(
                source_id=str(video_data["source_id"]),
                locator=str(video_data["locator"]),
                duration_ms=int(video_data["duration_ms"]),
                width=int(video_data["width"]),
                height=int(video_data["height"]),
                frame_rate=str(video_data["frame_rate"]),
                has_audio=_strict_bool(video_data["has_audio"], "source.video.has_audio"),
            ),
            chat_log=chat_log,
        )

        angle_data = _mapping(payload["angle"], "angle")
        weights_data = _mapping(angle_data["weights"], "angle.weights")
        angle = EditorialAngleSnapshot(
            angle_id=str(angle_data["angle_id"]),
            display_name=str(angle_data["display_name"]),
            planner_id=str(angle_data["planner_id"]),
            weights=SignalWeights(
                chat=float(weights_data["chat"]),
                gift=float(weights_data["gift"]),
                laugh=float(weights_data["laugh"]),
            ),
            window_size_ms=int(angle_data["window_size_ms"]),
            step_size_ms=int(angle_data["step_size_ms"]),
            manual_seed_duration_ms=int(angle_data["manual_seed_duration_ms"]),
            max_clips=int(angle_data["max_clips"]),
            max_total_duration_ms=int(angle_data["max_total_duration_ms"]),
        )

        evidence = tuple(_evidence(item) for item in _list(payload["evidence"], "evidence"))
        clips = tuple(_video_clip(item) for item in _list(payload["video_clips"], "video_clips"))
        tracks_data = _mapping(payload["tracks"], "tracks")
        tracks = EditableTracks(
            subtitles=tuple(
                _subtitle(item) for item in _list(tracks_data["subtitles"], "tracks.subtitles")
            ),
            effects=tuple(
                _effect(item) for item in _list(tracks_data["effects"], "tracks.effects")
            ),
            audience=tuple(
                _audience(item) for item in _list(tracks_data["audience"], "tracks.audience")
            ),
            filters=tuple(
                _filter(item) for item in _list(tracks_data["filters"], "tracks.filters")
            ),
            audio=tuple(_audio(item) for item in _list(tracks_data["audio"], "tracks.audio")),
        )

        output_data = _mapping(payload["output"], "output")
        generation_data = _mapping(payload["generation"], "generation")
        return EditableHighlightProject(
            project_id=str(payload["project_id"]),
            revision=int(payload["revision"]),
            parent_revision=_optional_int(payload.get("parent_revision")),
            title=str(payload["title"]),
            source=source,
            angle=angle,
            video_clips=clips,
            tracks=tracks,
            evidence=evidence,
            output=OutputSpec(
                width=int(output_data["width"]),
                height=int(output_data["height"]),
                frame_rate=str(output_data["frame_rate"]),
                container=str(output_data["container"]),
            ),
            generation=GenerationMetadata(
                generator_id=str(generation_data["generator_id"]),
                generator_version=str(generation_data["generator_version"]),
                generated_at=str(generation_data["generated_at"]),
                input_event_count=int(generation_data["input_event_count"]),
                warnings=tuple(
                    str(item)
                    for item in _list(generation_data.get("warnings", []), "generation.warnings")
                ),
            ),
            schema_version=schema_version,
        )
    except ProjectFormatError:
        raise
    except (DomainValidationError, KeyError, TypeError, ValueError) as exc:
        raise ProjectFormatError(f"invalid editable project: {exc}") from exc


def _range(value: object, name: str = "range") -> TimeRange:
    data = _mapping(value, name)
    return TimeRange(start_ms=int(data["start_ms"]), end_ms=int(data["end_ms"]))


def _anchor(value: object) -> ClipAnchor:
    data = _mapping(value, "anchor")
    return ClipAnchor(
        clip_id=str(data["clip_id"]),
        offset_ms=int(data["offset_ms"]),
        duration_ms=int(data["duration_ms"]),
    )


def _evidence(value: object) -> HighlightEvidence:
    data = _mapping(value, "evidence item")
    return HighlightEvidence(
        evidence_id=str(data["evidence_id"]),
        signal=str(data["signal"]),
        source_range=_range(data["source_range"], "evidence.source_range"),
        detail=str(data["detail"]),
        raw_score=float(data["raw_score"]),
        event_ids=tuple(str(item) for item in _list(data.get("event_ids", []), "event_ids")),
    )


def _video_clip(value: object) -> VideoClip:
    data = _mapping(value, "video clip")
    score = _mapping(data["score"], "video clip score")
    transform = _mapping(data["transform"], "video clip transform")
    return VideoClip(
        clip_id=str(data["clip_id"]),
        source_range=_range(data["source_range"], "video clip source_range"),
        label=str(data["label"]),
        score=HighlightScore(normalized=float(score["normalized"]), raw=float(score["raw"])),
        evidence_ids=tuple(
            str(item) for item in _list(data["evidence_ids"], "video clip evidence_ids")
        ),
        transform=Transform(
            x=float(transform["x"]),
            y=float(transform["y"]),
            scale=float(transform["scale"]),
        ),
    )


def _subtitle(value: object) -> SubtitleCue:
    data = _mapping(value, "subtitle cue")
    return SubtitleCue(
        cue_id=str(data["cue_id"]),
        anchor=_anchor(data["anchor"]),
        text=str(data["text"]),
        style_id=str(data["style_id"]),
    )


def _effect(value: object) -> EffectCue:
    data = _mapping(value, "effect cue")
    return EffectCue(
        cue_id=str(data["cue_id"]),
        anchor=_anchor(data["anchor"]),
        asset_id=str(data["asset_id"]),
        text=_optional_str(data.get("text")),
    )


def _audience(value: object) -> AudienceCue:
    data = _mapping(value, "audience cue")
    return AudienceCue(
        cue_id=str(data["cue_id"]),
        anchor=_anchor(data["anchor"]),
        source_event_id=str(data["source_event_id"]),
        event_kind=AudienceEventKind(str(data["event_kind"])),
        author=_optional_str(data.get("author")),
        text=str(data["text"]),
        style_id=str(data["style_id"]),
    )


def _filter(value: object) -> FilterLayer:
    data = _mapping(value, "filter layer")
    return FilterLayer(
        layer_id=str(data["layer_id"]),
        clip_id=str(data["clip_id"]),
        asset_id=str(data["asset_id"]),
        intensity=float(data["intensity"]),
    )


def _audio(value: object) -> AudioCue:
    data = _mapping(value, "audio cue")
    return AudioCue(
        cue_id=str(data["cue_id"]),
        anchor=_anchor(data["anchor"]),
        asset_id=str(data["asset_id"]),
        gain_db=float(data["gain_db"]),
    )


def _mapping(value: object, name: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ProjectFormatError(f"{name} must be an object")
    return value


def _list(value: object, name: str) -> list[Any]:
    if not isinstance(value, list):
        raise ProjectFormatError(f"{name} must be an array")
    return value


def _optional_str(value: object) -> str | None:
    return None if value is None else str(value)


def _optional_int(value: object) -> int | None:
    return None if value is None else int(value)


def _strict_bool(value: object, name: str) -> bool:
    if not isinstance(value, bool):
        raise ProjectFormatError(f"{name} must be a boolean")
    return value
