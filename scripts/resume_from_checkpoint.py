"""Inspect, reset, start, and resume a SQLite-checkpointed Stage 3 thread."""

from __future__ import annotations

import argparse
import json
from collections.abc import Mapping, Sequence
from typing import Any

from lingxigraph import Command, EmptyInputError

from lingxigraph_dev_task_demo.checkpoint import CHECKPOINT_PATH
from lingxigraph_dev_task_demo.graphs.stage3_approval import (
    checkpointer,
    graph,
)


def graph_config(thread_id: str) -> dict[str, dict[str, str]]:
    """Build the stable configuration used to identify one graph thread."""

    return {
        "configurable": {
            "thread_id": thread_id,
        }
    }


def interrupt_values(
    interrupts: Sequence[Any],
) -> list[Any]:
    """Extract JSON-serializable values from interrupt objects."""

    values: list[Any] = []

    for item in interrupts:
        values.append(
            getattr(
                item,
                "value",
                item,
            )
        )

    return values


def print_json(value: Mapping[str, Any]) -> None:
    """Print readable UTF-8 JSON."""

    print(
        json.dumps(
            dict(value),
            ensure_ascii=False,
            indent=2,
            default=str,
        )
    )


def thread_snapshot(thread_id: str) -> dict[str, Any]:
    """Read the latest persisted state for one thread."""

    config = graph_config(thread_id)

    try:
        snapshot = graph.get_state(config)
    except EmptyInputError:
        return {
            "database": str(CHECKPOINT_PATH),
            "thread_id": thread_id,
            "exists": False,
            "next": [],
            "interrupts": [],
            "values": {},
            "metadata": {},
        }

    return {
        "database": str(CHECKPOINT_PATH),
        "thread_id": thread_id,
        "exists": True,
        "next": list(snapshot.next),
        "interrupts": interrupt_values(
            snapshot.interrupts,
        ),
        "values": dict(snapshot.values),
        "metadata": dict(snapshot.metadata),
    }


def execution_summary(
    thread_id: str,
    result: Mapping[str, Any],
) -> dict[str, Any]:
    """Create a concise summary after start or resume."""

    interrupts = result.get(
        "__interrupt__",
        (),
    )

    if not isinstance(interrupts, Sequence):
        interrupts = ()

    snapshot = graph.get_state(graph_config(thread_id))

    return {
        "database": str(CHECKPOINT_PATH),
        "thread_id": thread_id,
        "paused": bool(interrupts),
        "next": list(snapshot.next),
        "interrupts": interrupt_values(
            interrupts,
        ),
        "normalized_request": result.get("normalized_request"),
        "task_type": result.get("task_type"),
        "risk_level": result.get("risk_level"),
        "approval_required": result.get("approval_required"),
        "approval_action": result.get("approval_action"),
        "execution_status": result.get("execution_status"),
        "execution_attempts": result.get("execution_attempts"),
    }


def reset_thread(thread_id: str) -> None:
    """Delete all checkpoints associated with one thread."""

    config = graph_config(thread_id)
    checkpointer.delete_thread(config)

    print_json(
        {
            "database": str(CHECKPOINT_PATH),
            "thread_id": thread_id,
            "reset": True,
        }
    )


def start_thread(
    thread_id: str,
    request: str,
    simulate_failure: bool,
) -> None:
    """Start a new thread and normally pause at the approval gate."""

    current = thread_snapshot(thread_id)

    if current["exists"]:
        raise SystemExit(
            f"thread {thread_id!r} 已存在；请先运行 reset 子命令，避免覆盖历史。"
        )

    config = graph_config(thread_id)

    result = graph.invoke(
        {
            "request": request,
            "simulate_failure": simulate_failure,
        },
        config=config,
    )

    print_json(
        execution_summary(
            thread_id,
            result,
        )
    )


def resume_thread(
    thread_id: str,
    action: str,
    revised_operation: str,
) -> None:
    """Resume a previously interrupted thread."""

    snapshot = graph.get_state(graph_config(thread_id))

    if not snapshot.interrupts:
        raise SystemExit(f"thread {thread_id!r} 当前没有可恢复的 interrupt。")

    decision: dict[str, str] = {
        "action": action,
    }

    if action == "revise":
        revised_operation = revised_operation.strip()

        if not revised_operation:
            raise SystemExit("revise 动作必须提供 --revised-operation。")

        decision["revised_operation"] = revised_operation

    result = graph.invoke(
        Command(
            resume=decision,
        ),
        config=graph_config(thread_id),
    )

    print_json(
        execution_summary(
            thread_id,
            result,
        )
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line parser."""

    parser = argparse.ArgumentParser(
        description=(
            "Demonstrate SQLite checkpoint recovery "
            "across independent Python processes."
        )
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    reset_parser = subparsers.add_parser(
        "reset",
        help="Delete all persisted state for one thread.",
    )
    reset_parser.add_argument(
        "--thread-id",
        required=True,
    )

    start_parser = subparsers.add_parser(
        "start",
        help="Start a thread and persist its interrupt.",
    )
    start_parser.add_argument(
        "--thread-id",
        required=True,
    )
    start_parser.add_argument(
        "--request",
        required=True,
    )
    start_parser.add_argument(
        "--simulate-failure",
        action="store_true",
    )

    status_parser = subparsers.add_parser(
        "status",
        help="Read the latest state from SQLite.",
    )
    status_parser.add_argument(
        "--thread-id",
        required=True,
    )

    resume_parser = subparsers.add_parser(
        "resume",
        help="Resume an interrupted thread.",
    )
    resume_parser.add_argument(
        "--thread-id",
        required=True,
    )
    resume_parser.add_argument(
        "--action",
        required=True,
        choices=[
            "approve",
            "reject",
            "revise",
        ],
    )
    resume_parser.add_argument(
        "--revised-operation",
        default="",
    )

    return parser


def main() -> None:
    """Dispatch the requested checkpoint operation."""

    parser = build_parser()
    args = parser.parse_args()

    if args.command == "reset":
        reset_thread(args.thread_id)
        return

    if args.command == "start":
        start_thread(
            args.thread_id,
            args.request,
            args.simulate_failure,
        )
        return

    if args.command == "status":
        print_json(thread_snapshot(args.thread_id))
        return

    if args.command == "resume":
        resume_thread(
            args.thread_id,
            args.action,
            args.revised_operation,
        )
        return

    parser.error(f"unsupported command: {args.command}")


if __name__ == "__main__":
    main()
