from pathlib import Path
import tempfile
import unittest

from backend.adapters.reaction_planner import ClarkCommentLogPlanner
from backend.application.generate_project import (
    ChatLogReadResult,
    GenerateEditableHighlightCommand,
    GenerateEditableHighlightProject,
    MediaProbeResult,
)
from backend.domain.model import AudienceEvent, AudienceEventKind
from backend.domain.timeline import TimelineCompiler
from backend.serialization.project_json import dump_project, load_project


class SequentialIds:
    def __init__(self) -> None:
        self.number = 0

    def new(self, prefix: str) -> str:
        self.number += 1
        return f"{prefix}-{self.number}"


class FixedClock:
    def now_iso(self) -> str:
        return "2026-07-14T00:00:00+00:00"


class FakeProbe:
    def probe(self, locator: str) -> MediaProbeResult:
        return MediaProbeResult(
            locator=str(Path(locator).resolve()),
            duration_ms=60_000,
            width=1920,
            height=1080,
            frame_rate="30/1",
            has_audio=True,
        )


class FakeLogReader:
    def __init__(self) -> None:
        self.calls = 0

    def read(
        self,
        locator: str,
        *,
        video_duration_ms: int | None = None,
    ) -> ChatLogReadResult:
        self.calls += 1
        if video_duration_ms != 60_000:
            raise AssertionError("application must pass the probed video duration")
        return ChatLogReadResult(
            locator=str(Path(locator).resolve()),
            format="test-log",
            content_sha256="a" * 64,
            record_count=1,
            events=(
                AudienceEvent(
                    event_id="source-event-1",
                    at_ms=12_000,
                    kind=AudienceEventKind.CHAT,
                    author="viewer",
                    text="太強了 666",
                ),
            ),
            alignment_method="test-origin",
            alignment_offset_ms=123,
            time_origin="2026-07-14T00:00:00Z",
        )


class GenerateEditableHighlightProjectTests(unittest.TestCase):
    def use_case(self, log_reader: FakeLogReader) -> GenerateEditableHighlightProject:
        return GenerateEditableHighlightProject(
            media_probe=FakeProbe(),
            chat_log_reader=log_reader,
            planner=ClarkCommentLogPlanner(),
            id_factory=SequentialIds(),
            clock=FixedClock(),
        )

    def test_generates_round_trippable_editable_project(self) -> None:
        reader = FakeLogReader()
        project = self.use_case(reader).execute(
            GenerateEditableHighlightCommand(
                video_locator="source.mp4",
                chat_log_locator="chat.log",
                title="My highlight",
            )
        )

        self.assertEqual(1, reader.calls)
        self.assertEqual("My highlight", project.title)
        self.assertEqual(1, project.revision)
        self.assertEqual("test-origin", project.source.chat_log.alignment_method)
        self.assertEqual(1, len(project.video_clips))
        self.assertEqual(0, len(project.tracks.effects))
        self.assertEqual(1, len(project.tracks.audience))
        self.assertEqual(0, len(project.tracks.filters))

        timeline = TimelineCompiler().compile(project)
        audience_item = next(item for item in timeline.track_items if item.track == "audience")
        self.assertEqual(12_000, audience_item.program_range.start_ms)

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "project.json"
            dump_project(project, path)
            restored = load_project(path)
        self.assertEqual(project, restored)

    def test_generates_fallback_without_reading_log(self) -> None:
        reader = FakeLogReader()
        project = self.use_case(reader).execute(
            GenerateEditableHighlightCommand(video_locator="source.mp4")
        )

        self.assertEqual(0, reader.calls)
        self.assertIsNone(project.source.chat_log)
        self.assertEqual("manual_seed", project.evidence[0].signal)
        self.assertEqual(12_000, project.video_clips[0].source_range.end_ms)
        self.assertTrue(any("No chat log supplied" in item for item in project.generation.warnings))


if __name__ == "__main__":
    unittest.main()
