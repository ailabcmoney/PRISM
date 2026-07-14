from dataclasses import replace
import unittest

from backend.domain.model import (
    ClipAnchor,
    DomainValidationError,
    EditableHighlightProject,
    EditableTracks,
    EffectCue,
    FilterLayer,
    GenerationMetadata,
    HighlightEvidence,
    HighlightScore,
    OutputSpec,
    ProjectSource,
    TimeRange,
    VideoClip,
    VideoSource,
    audience_reaction_angle,
)
from backend.domain.timeline import TimelineCompiler


def make_project() -> EditableHighlightProject:
    evidence = (
        HighlightEvidence(
            evidence_id="evidence-1",
            signal="test.one",
            source_range=TimeRange(1_000, 4_000),
            detail="first",
            raw_score=5.0,
        ),
        HighlightEvidence(
            evidence_id="evidence-2",
            signal="test.two",
            source_range=TimeRange(10_000, 15_000),
            detail="second",
            raw_score=3.0,
        ),
    )
    clips = (
        VideoClip(
            clip_id="clip-1",
            source_range=TimeRange(1_000, 4_000),
            label="one",
            score=HighlightScore(normalized=1.0, raw=5.0),
            evidence_ids=("evidence-1",),
        ),
        VideoClip(
            clip_id="clip-2",
            source_range=TimeRange(10_000, 15_000),
            label="two",
            score=HighlightScore(normalized=0.6, raw=3.0),
            evidence_ids=("evidence-2",),
        ),
    )
    tracks = EditableTracks(
        effects=(
            EffectCue(
                cue_id="effect-1",
                anchor=ClipAnchor(clip_id="clip-2", offset_ms=1_000, duration_ms=2_000),
                asset_id="effect.test",
            ),
        ),
        filters=(
            FilterLayer(
                layer_id="filter-1",
                clip_id="clip-1",
                asset_id="filter.test",
            ),
        ),
    )
    return EditableHighlightProject(
        project_id="project-1",
        revision=1,
        parent_revision=None,
        title="test project",
        source=ProjectSource(
            video=VideoSource(
                source_id="source-1",
                locator="/tmp/source.mp4",
                duration_ms=30_000,
                width=1920,
                height=1080,
                frame_rate="30/1",
                has_audio=True,
            )
        ),
        angle=audience_reaction_angle(),
        video_clips=clips,
        tracks=tracks,
        evidence=evidence,
        output=OutputSpec(),
        generation=GenerationMetadata(
            generator_id="test-generator",
            generator_version="1",
            generated_at="2026-07-14T00:00:00+00:00",
            input_event_count=0,
        ),
    )


class TimeRangeTests(unittest.TestCase):
    def test_uses_half_open_overlap_semantics(self) -> None:
        first = TimeRange(0, 1_000)
        touching = TimeRange(1_000, 2_000)
        overlapping = TimeRange(999, 2_000)

        self.assertFalse(first.overlaps(touching))
        self.assertTrue(first.overlaps(overlapping))

    def test_rejects_invalid_boundaries(self) -> None:
        with self.assertRaises(DomainValidationError):
            TimeRange(-1, 1)
        with self.assertRaises(DomainValidationError):
            TimeRange(1, 1)


class ProjectInvariantTests(unittest.TestCase):
    def test_accepts_negative_raw_z_score_but_not_negative_ui_score(self) -> None:
        self.assertEqual(-1.25, HighlightScore(normalized=0.0, raw=-1.25).raw)
        with self.assertRaises(DomainValidationError):
            HighlightScore(normalized=-0.1, raw=-1.25)

    def test_rejects_clip_outside_source(self) -> None:
        project = make_project()
        invalid_clip = replace(
            project.video_clips[1], source_range=TimeRange(29_000, 31_000)
        )
        with self.assertRaisesRegex(DomainValidationError, "exceeds the source video"):
            replace(project, video_clips=(project.video_clips[0], invalid_clip))

    def test_rejects_cue_outside_clip(self) -> None:
        project = make_project()
        invalid_effect = replace(
            project.tracks.effects[0],
            anchor=ClipAnchor(clip_id="clip-2", offset_ms=4_000, duration_ms=2_000),
        )
        with self.assertRaisesRegex(DomainValidationError, "exceeds the clip duration"):
            replace(project, tracks=replace(project.tracks, effects=(invalid_effect,)))


class TimelineCompilerTests(unittest.TestCase):
    def test_resolves_source_clips_and_clip_relative_cues(self) -> None:
        timeline = TimelineCompiler().compile(make_project())

        self.assertEqual(8_000, timeline.duration_ms)
        self.assertEqual(TimeRange(0, 3_000), timeline.video_clips[0].program_range)
        self.assertEqual(TimeRange(3_000, 8_000), timeline.video_clips[1].program_range)
        by_id = {item.item_id: item for item in timeline.track_items}
        self.assertEqual(TimeRange(4_000, 6_000), by_id["effect-1"].program_range)
        self.assertEqual(TimeRange(0, 3_000), by_id["filter-1"].program_range)

    def test_reordering_clips_moves_anchored_track_items(self) -> None:
        project = make_project()
        reordered = replace(project, video_clips=tuple(reversed(project.video_clips)))

        timeline = TimelineCompiler().compile(reordered)

        by_id = {item.item_id: item for item in timeline.track_items}
        self.assertEqual(TimeRange(1_000, 3_000), by_id["effect-1"].program_range)
        self.assertEqual(TimeRange(5_000, 8_000), by_id["filter-1"].program_range)


if __name__ == "__main__":
    unittest.main()
