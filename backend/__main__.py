"""Developer CLI for the backend-only editable-project vertical slice."""

from __future__ import annotations

import argparse
import asyncio
from contextlib import suppress
import json
import signal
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

    api = commands.add_parser("api", help="run the Foundation HTTP/SSE API")
    api.add_argument("--host", default="127.0.0.1")
    api.add_argument("--port", type=int, default=8000)

    worker = commands.add_parser(
        "worker", help="run the durable Foundation worker"
    )
    worker.add_argument(
        "--once",
        action="store_true",
        help="claim at most one task, then exit (3 means no task was ready)",
    )
    return parser


async def _run_worker(*, once: bool) -> int:
    from backend.runtime import build_runtime

    runtime = build_runtime()
    try:
        if once:
            return 0 if await runtime.worker.run_once() else 3

        loop = asyncio.get_running_loop()
        stopped = asyncio.Event()
        installed_signals: list[signal.Signals] = []
        for item in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(item, stopped.set)
                installed_signals.append(item)
            except NotImplementedError:
                pass

        worker_task = asyncio.create_task(runtime.worker.run_forever())
        stop_task = asyncio.create_task(stopped.wait())
        done, _ = await asyncio.wait(
            {worker_task, stop_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        if worker_task in done:
            await worker_task
        else:
            worker_task.cancel()
            with suppress(asyncio.CancelledError):
                await worker_task
        stop_task.cancel()
        with suppress(asyncio.CancelledError):
            await stop_task
        for item in installed_signals:
            loop.remove_signal_handler(item)
        return 0
    finally:
        await runtime.close()


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "api":
            import uvicorn

            from backend.runtime import build_runtime

            runtime = build_runtime()
            try:
                uvicorn.run(runtime.app, host=args.host, port=args.port)
            finally:
                runtime.close_sync()
            return 0

        if args.command == "worker":
            return asyncio.run(_run_worker(once=args.once))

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
