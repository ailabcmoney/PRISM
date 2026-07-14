"""Clark-derived deterministic planner for PRISM's audience-reaction angle.

Scoring follows Clark ``commentlog`` (15-second sliding windows, per-signal
population z-scores). Selection follows Clark ``dcut`` (score order, greedy
non-overlap, then source order). See ``backend/EDITORIAL_RULES_SSOT.md``.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Sequence

from backend.application.generate_project import HighlightCandidate
from backend.domain.model import (
    AudienceEvent,
    AudienceEventKind,
    EditorialAngleSnapshot,
    TimeRange,
    VideoSource,
)


_LAUGH = re.compile(r"(哈哈|笑死|ㄏㄏ|😂|🤣|xd+)", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class _Window:
    source_range: TimeRange
    events: tuple[AudienceEvent, ...]
    chat_count: int
    gift_units: int
    laugh_count: int


@dataclass(frozen=True, slots=True)
class _Draft:
    source_range: TimeRange
    label: str
    signal: str
    detail: str
    raw_score: float
    events: tuple[AudienceEvent, ...]


class ClarkCommentLogPlanner:
    """Apply only the Clark signals and selection rules enabled by the SSOT."""

    def plan(
        self,
        video: VideoSource,
        events: Sequence[AudienceEvent],
        angle: EditorialAngleSnapshot,
    ) -> tuple[HighlightCandidate, ...]:
        relevant_events = tuple(
            sorted(
                (
                    event
                    for event in events
                    if event.at_ms < video.duration_ms
                    and event.kind in (AudienceEventKind.CHAT, AudienceEventKind.GIFT)
                ),
                key=lambda event: (event.at_ms, event.event_id),
            )
        )
        if not relevant_events:
            return (self._manual_seed(video, angle),)

        windows = self._windows(video, relevant_events, angle)
        chat_z = self._population_zscores([window.chat_count for window in windows])
        gift_z = self._population_zscores([window.gift_units for window in windows])
        laugh_z = self._population_zscores([window.laugh_count for window in windows])

        drafts: list[_Draft] = []
        for index, window in enumerate(windows):
            # Clark dcut creates selectable candidates only for windows that
            # contain an event. Zero-event windows still belong to the session
            # population above and therefore influence the z-score baseline.
            if not window.events:
                continue

            contributions = {
                "chat_density": angle.weights.chat * chat_z[index],
                "gift_volume": angle.weights.gift * gift_z[index],
                "laugh_density": angle.weights.laugh * laugh_z[index],
            }
            dominant = max(contributions, key=contributions.get)
            raw_score = sum(contributions.values())
            label = {
                "gift_volume": "暴衝",
                "laugh_density": "爆笑",
                "chat_density": "一般",
            }[dominant]
            detail = (
                f"window=[{window.source_range.start_ms},{window.source_range.end_ms}); "
                f"chat={window.chat_count}, gift_units={window.gift_units}, "
                f"laugh={window.laugh_count}; "
                f"weighted_z(chat={contributions['chat_density']:.4f}, "
                f"gift={contributions['gift_volume']:.4f}, "
                f"laugh={contributions['laugh_density']:.4f}); "
                f"dominant={dominant}"
            )
            drafts.append(
                _Draft(
                    source_range=window.source_range,
                    label=label,
                    signal=dominant,
                    detail=detail,
                    raw_score=raw_score,
                    events=window.events,
                )
            )

        if not drafts:
            return (self._manual_seed(video, angle),)

        selected: list[_Draft] = []
        total_duration_ms = 0
        for draft in sorted(
            drafts,
            key=lambda item: (-item.raw_score, item.source_range.start_ms),
        ):
            if any(draft.source_range.overlaps(item.source_range) for item in selected):
                continue
            if total_duration_ms + draft.source_range.duration_ms > angle.max_total_duration_ms:
                continue
            selected.append(draft)
            total_duration_ms += draft.source_range.duration_ms
            if len(selected) >= angle.max_clips:
                break

        if not selected:
            return (self._manual_seed(video, angle),)

        highest_positive_score = max(0.0, *(draft.raw_score for draft in drafts))
        selected.sort(key=lambda item: item.source_range.start_ms)
        return tuple(
            HighlightCandidate(
                source_range=draft.source_range,
                label=draft.label,
                signal=draft.signal,
                detail=draft.detail,
                raw_score=round(draft.raw_score, 3),
                normalized_score=(
                    round(max(0.0, draft.raw_score) / highest_positive_score, 4)
                    if highest_positive_score > 0
                    else 0.0
                ),
                event_ids=tuple(event.event_id for event in draft.events),
                featured_event_ids=tuple(
                    event.event_id for event in self._featured_events(draft.events)
                ),
                effect_asset_id=None,
                effect_text=None,
                filter_asset_id=None,
            )
            for draft in selected
        )

    @staticmethod
    def _windows(
        video: VideoSource,
        events: tuple[AudienceEvent, ...],
        angle: EditorialAngleSnapshot,
    ) -> tuple[_Window, ...]:
        last_start_ms = (events[-1].at_ms // angle.step_size_ms) * angle.step_size_ms
        result: list[_Window] = []
        for start_ms in range(0, last_start_ms + 1, angle.step_size_ms):
            detector_end_ms = start_ms + angle.window_size_ms
            window_events = tuple(
                event for event in events if start_ms <= event.at_ms < detector_end_ms
            )
            chat_events = tuple(
                event for event in window_events if event.kind is AudienceEventKind.CHAT
            )
            gift_events = tuple(
                event for event in window_events if event.kind is AudienceEventKind.GIFT
            )
            result.append(
                _Window(
                    source_range=TimeRange(
                        start_ms=start_ms,
                        end_ms=min(video.duration_ms, detector_end_ms),
                    ),
                    events=window_events,
                    chat_count=len(chat_events),
                    gift_units=sum(max(1, event.gift_units) for event in gift_events),
                    laugh_count=sum(
                        1 for event in chat_events if _LAUGH.search(event.text or "")
                    ),
                )
            )
        return tuple(result)

    @staticmethod
    def _population_zscores(values: Sequence[int]) -> tuple[float, ...]:
        if not values:
            return ()
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        standard_deviation = math.sqrt(variance)
        if standard_deviation == 0:
            return tuple(0.0 for _ in values)
        return tuple((value - mean) / standard_deviation for value in values)

    @staticmethod
    def _featured_events(events: Sequence[AudienceEvent]) -> tuple[AudienceEvent, ...]:
        return tuple(
            sorted(
                events,
                key=lambda event: (
                    -int(event.kind is AudienceEventKind.GIFT),
                    -max(1, event.gift_units),
                    event.at_ms,
                    event.event_id,
                ),
            )[:5]
        )

    @staticmethod
    def _manual_seed(
        video: VideoSource,
        angle: EditorialAngleSnapshot,
    ) -> HighlightCandidate:
        duration_ms = min(
            video.duration_ms,
            angle.manual_seed_duration_ms,
            angle.max_total_duration_ms,
        )
        return HighlightCandidate(
            source_range=TimeRange(0, duration_ms),
            label="待人工挑選",
            signal="manual_seed",
            detail=(
                "No usable chat/gift reaction events; initialized a Clark "
                "crowdcut 12-second manual seed from the source start."
            ),
            raw_score=0.0,
            normalized_score=0.0,
            event_ids=(),
            featured_event_ids=(),
            effect_asset_id=None,
            effect_text=None,
            filter_asset_id=None,
        )
