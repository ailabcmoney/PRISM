import unittest

from backend.adapters.reaction_planner import ClarkCommentLogPlanner
from backend.domain.model import (
    AudienceEvent,
    AudienceEventKind,
    VideoSource,
    audience_reaction_angle,
)


def video() -> VideoSource:
    return VideoSource(
        source_id="source-1",
        locator="/tmp/source.mp4",
        duration_ms=120_000,
        width=1920,
        height=1080,
        frame_rate="30/1",
        has_audio=True,
    )


class ClarkCommentLogPlannerTests(unittest.TestCase):
    def test_default_angle_snapshot_locks_the_ssot_constants(self) -> None:
        angle = audience_reaction_angle()

        self.assertEqual(
            "planner.clark-commentlog-zscore+dcut-greedy/v1",
            angle.planner_id,
        )
        self.assertEqual(15_000, angle.window_size_ms)
        self.assertEqual(5_000, angle.step_size_ms)
        self.assertEqual(12_000, angle.manual_seed_duration_ms)
        self.assertEqual(3, angle.max_clips)
        self.assertEqual((1.0, 1.5, 1.2), (
            angle.weights.chat,
            angle.weights.gift,
            angle.weights.laugh,
        ))

    def test_selects_non_overlapping_reaction_peaks_in_source_order(self) -> None:
        events = (
            AudienceEvent(
                event_id="gift-1",
                at_ms=21_000,
                kind=AudienceEventKind.GIFT,
                author="fan",
                gift_name="rocket",
                gift_units=10,
            ),
            AudienceEvent(
                event_id="laugh-1",
                at_ms=81_000,
                kind=AudienceEventKind.CHAT,
                text="哈哈笑死",
            ),
            AudienceEvent(
                event_id="laugh-2",
                at_ms=82_000,
                kind=AudienceEventKind.CHAT,
                text="太好笑了",
            ),
        )

        candidates = ClarkCommentLogPlanner().plan(
            video(), events, audience_reaction_angle()
        )

        self.assertEqual(2, len(candidates))
        self.assertEqual("gift_volume", candidates[0].signal)
        self.assertEqual("laugh_density", candidates[1].signal)
        self.assertEqual((10_000, 25_000), (
            candidates[0].source_range.start_ms,
            candidates[0].source_range.end_ms,
        ))
        self.assertEqual((70_000, 85_000), (
            candidates[1].source_range.start_ms,
            candidates[1].source_range.end_ms,
        ))
        self.assertAlmostEqual(2.222, candidates[0].raw_score, places=3)
        self.assertAlmostEqual(4.058, candidates[1].raw_score, places=3)
        self.assertEqual(0.5475, candidates[0].normalized_score)
        self.assertEqual(1.0, candidates[1].normalized_score)
        self.assertIn("laugh=1", candidates[1].detail)
        self.assertIn("gift-1", candidates[0].featured_event_ids)
        self.assertIsNone(candidates[0].effect_asset_id)
        self.assertIsNone(candidates[0].filter_asset_id)

    def test_returns_manual_seed_without_events(self) -> None:
        candidate = ClarkCommentLogPlanner().plan(
            video(), (), audience_reaction_angle()
        )[0]

        self.assertEqual("manual_seed", candidate.signal)
        self.assertEqual(0, candidate.source_range.start_ms)
        self.assertEqual(12_000, candidate.source_range.end_ms)
        self.assertEqual(0.0, candidate.raw_score)
        self.assertIsNone(candidate.effect_asset_id)


if __name__ == "__main__":
    unittest.main()
