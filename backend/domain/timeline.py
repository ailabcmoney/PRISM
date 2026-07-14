"""Resolve clip-relative editorial anchors onto the derived program timeline."""

from __future__ import annotations

from dataclasses import dataclass

from .model import EditableHighlightProject, TimeRange


@dataclass(frozen=True, slots=True)
class ResolvedVideoClip:
    clip_id: str
    source_range: TimeRange
    program_range: TimeRange


@dataclass(frozen=True, slots=True)
class ResolvedTrackItem:
    item_id: str
    track: str
    program_range: TimeRange


@dataclass(frozen=True, slots=True)
class ResolvedTimeline:
    duration_ms: int
    video_clips: tuple[ResolvedVideoClip, ...]
    track_items: tuple[ResolvedTrackItem, ...]


class TimelineCompiler:
    """Compile canonical source/clip anchors into read-only program times."""

    def compile(self, project: EditableHighlightProject) -> ResolvedTimeline:
        cursor_ms = 0
        resolved_clips: list[ResolvedVideoClip] = []
        program_start_by_clip: dict[str, int] = {}

        for clip in project.video_clips:
            program_start_by_clip[clip.clip_id] = cursor_ms
            program_range = TimeRange(cursor_ms, cursor_ms + clip.source_range.duration_ms)
            resolved_clips.append(
                ResolvedVideoClip(
                    clip_id=clip.clip_id,
                    source_range=clip.source_range,
                    program_range=program_range,
                )
            )
            cursor_ms = program_range.end_ms

        resolved_items: list[ResolvedTrackItem] = []
        track_groups = (
            ("subtitle", project.tracks.subtitles),
            ("effect", project.tracks.effects),
            ("audience", project.tracks.audience),
            ("audio", project.tracks.audio),
        )
        for track_name, items in track_groups:
            for item in items:
                start_ms = program_start_by_clip[item.anchor.clip_id] + item.anchor.offset_ms
                resolved_items.append(
                    ResolvedTrackItem(
                        item_id=item.cue_id,
                        track=track_name,
                        program_range=TimeRange(start_ms, start_ms + item.anchor.duration_ms),
                    )
                )

        clip_ranges = {item.clip_id: item.program_range for item in resolved_clips}
        for layer in project.tracks.filters:
            resolved_items.append(
                ResolvedTrackItem(
                    item_id=layer.layer_id,
                    track="filter",
                    program_range=clip_ranges[layer.clip_id],
                )
            )

        resolved_items.sort(key=lambda item: (item.program_range.start_ms, item.track, item.item_id))
        return ResolvedTimeline(
            duration_ms=cursor_ms,
            video_clips=tuple(resolved_clips),
            track_items=tuple(resolved_items),
        )
