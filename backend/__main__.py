"""Developer CLI for the backend-only editable-project vertical slice."""

from __future__ import annotations

import argparse
import json
import sys

from backend.adapters.chat_log import AutoDetectChatLogReader, ChatLogFormatError
from backend.adapters.media_probe import FfprobeMediaProbe, MediaProbeError
from backend.adapters.reaction_planner import ClarkCommentLogPlanner
from backend.application.generate_project import (
    GenerateEditableHighlightCommand,
    GenerateEditableHighlightProject,
)
from backend.domain.model import DomainValidationError
from backend.domain.timeline import TimelineCompiler
from backend.serialization.project_json import ProjectFormatError, dump_project, load_project


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m backend",
        description="Generate and validate PRISM editable highlight project artifacts.",
    )
    commands = parser.add_subparsers(dest="command", required=True)

    generate = commands.add_parser(
        "generate",
        help="turn a local video and optional chat log into an editable project JSON",
    )
    generate.add_argument("--video", required=True, help="local source video path")
    generate.add_argument(
        "--chat-log",
        help="optional Clark JSONL, Anri event JSON, or Lang Live Kibana CSV",
    )
    generate.add_argument("--output", required=True, help="destination project JSON path")
    generate.add_argument("--title", help="optional project title")

    validate = commands.add_parser(
        "validate",
        help="load, validate, and compile an edited project JSON",
    )
    validate.add_argument("project", help="editable project JSON path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "generate":
            use_case = GenerateEditableHighlightProject(
                media_probe=FfprobeMediaProbe(),
                chat_log_reader=AutoDetectChatLogReader(),
                planner=ClarkCommentLogPlanner(),
            )
            project = use_case.execute(
                GenerateEditableHighlightCommand(
                    video_locator=args.video,
                    chat_log_locator=args.chat_log,
                    title=args.title,
                )
            )
            destination = dump_project(project, args.output)
            print(
                json.dumps(
                    {
                        "project_id": project.project_id,
                        "revision": project.revision,
                        "duration_ms": project.duration_ms,
                        "clip_count": len(project.video_clips),
                        "output": str(destination),
                        "warnings": project.generation.warnings,
                    },
                    ensure_ascii=False,
                )
            )
            return 0

        project = load_project(args.project)
        timeline = TimelineCompiler().compile(project)
        print(
            json.dumps(
                {
                    "valid": True,
                    "project_id": project.project_id,
                    "revision": project.revision,
                    "duration_ms": timeline.duration_ms,
                    "clip_count": len(timeline.video_clips),
                    "track_item_count": len(timeline.track_items),
                },
                ensure_ascii=False,
            )
        )
        return 0
    except (
        ChatLogFormatError,
        DomainValidationError,
        MediaProbeError,
        ProjectFormatError,
        RuntimeError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
