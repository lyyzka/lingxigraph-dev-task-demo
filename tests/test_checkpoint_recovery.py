"""Tests for SQLite checkpoint persistence and recovery."""

from __future__ import annotations

from pathlib import Path

from lingxigraph import Command

from lingxigraph_dev_task_demo.checkpoint import (
    create_sqlite_saver,
)
from lingxigraph_dev_task_demo.graphs.stage3_approval import (
    build_graph,
)


def graph_config(thread_id: str) -> dict[str, dict[str, str]]:
    """Build a stable checkpoint thread configuration."""

    return {
        "configurable": {
            "thread_id": thread_id,
        }
    }


def test_interrupted_thread_survives_sqlite_reopen(
    tmp_path: Path,
) -> None:
    """A fresh saver over the same file should resume the thread."""

    database = tmp_path / "checkpoints.sqlite"
    config = graph_config("demo-recovery-001")

    with create_sqlite_saver(database) as first_saver:
        first_graph = build_graph(first_saver)

        paused = first_graph.invoke(
            {
                "request": "使用 git push --force 推送代码",
                "simulate_failure": False,
            },
            config=config,
        )

        assert "__interrupt__" in paused
        assert database.exists()

        first_snapshot = first_graph.get_state(config)

        assert first_snapshot.values["normalized_request"] == (
            "使用 git push --force 推送代码"
        )
        assert first_snapshot.values["risk_level"] == "high"
        assert first_snapshot.values["approval_required"] is True

    # 模拟旧进程完全退出后，新进程重新打开相同 SQLite 文件。
    with create_sqlite_saver(database) as second_saver:
        second_graph = build_graph(second_saver)
        restored_snapshot = second_graph.get_state(config)

        assert restored_snapshot.values["normalized_request"] == (
            "使用 git push --force 推送代码"
        )
        assert restored_snapshot.values["risk_level"] == "high"
        assert restored_snapshot.values["approval_required"] is True

        resumed = second_graph.invoke(
            Command(
                resume={
                    "action": "approve",
                }
            ),
            config=config,
        )

        assert "__interrupt__" not in resumed
        assert resumed["approval_action"] == "approve"
        assert resumed["execution_status"] == "simulated"
        assert resumed["execution_attempts"] == 1


def test_reject_survives_sqlite_reopen(
    tmp_path: Path,
) -> None:
    """Reject should finish without entering simulated execution."""

    database = tmp_path / "reject-checkpoints.sqlite"
    config = graph_config("demo-recovery-reject-001")

    with create_sqlite_saver(database) as first_saver:
        first_graph = build_graph(first_saver)

        paused = first_graph.invoke(
            {
                "request": "执行数据库迁移",
                "simulate_failure": False,
            },
            config=config,
        )

        assert "__interrupt__" in paused

    with create_sqlite_saver(database) as second_saver:
        second_graph = build_graph(second_saver)

        resumed = second_graph.invoke(
            Command(
                resume={
                    "action": "reject",
                }
            ),
            config=config,
        )

        assert "__interrupt__" not in resumed
        assert resumed["approval_action"] == "reject"
        assert resumed["execution_status"] == "rejected"
        assert resumed.get("execution_attempts") is None


def test_revision_survives_sqlite_reopen_and_reassesses_risk(
    tmp_path: Path,
) -> None:
    """A persisted revision should be evaluated as a new operation."""

    database = tmp_path / "revise-checkpoints.sqlite"
    config = graph_config("demo-recovery-revise-001")

    with create_sqlite_saver(database) as first_saver:
        first_graph = build_graph(first_saver)

        paused = first_graph.invoke(
            {
                "request": "使用 git push --force 推送代码",
                "simulate_failure": False,
            },
            config=config,
        )

        assert "__interrupt__" in paused

    with create_sqlite_saver(database) as second_saver:
        second_graph = build_graph(second_saver)

        resumed = second_graph.invoke(
            Command(
                resume={
                    "action": "revise",
                    "revised_operation": "查看日志并创建新分支",
                }
            ),
            config=config,
        )

        assert "__interrupt__" not in resumed
        assert resumed["approval_action"] == "revise"
        assert resumed["normalized_request"] == ("查看日志并创建新分支")
        assert resumed["risk_level"] == "low"
        assert resumed["approval_required"] is False
        assert resumed["execution_status"] == "simulated"
        assert resumed["execution_attempts"] == 1


def test_resume_does_not_rerun_completed_predecessors(
    tmp_path: Path,
) -> None:
    """Recovery should restart at the interrupt node, not at START."""

    database = tmp_path / "trace-checkpoints.sqlite"
    config = graph_config("demo-recovery-trace-001")

    with create_sqlite_saver(database) as first_saver:
        first_graph = build_graph(first_saver)

        paused = first_graph.invoke(
            {
                "request": "使用 git push --force 推送代码",
                "simulate_failure": False,
            },
            config=config,
        )

        assert "__interrupt__" in paused

    with create_sqlite_saver(database) as second_saver:
        second_graph = build_graph(second_saver)

        updates = list(
            second_graph.stream(
                Command(
                    resume={
                        "action": "approve",
                    }
                ),
                config=config,
                stream_mode="updates",
            )
        )

    node_names = [
        node_name
        for update in updates
        if isinstance(update, dict)
        for node_name in update
        if node_name != "__interrupt__"
    ]

    assert node_names == [
        "approval_gate",
        "simulate_execution",
        "finalize",
    ]

    assert "normalize_request" not in node_names
    assert "classify_stage3_task" not in node_names
    assert "operate_task" not in node_names
    assert "assess_risk" not in node_names
