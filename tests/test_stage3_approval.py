"""Tests for the Stage 3 risk assessment and HITL graph."""

from __future__ import annotations

import pytest

from lingxigraph import Command, InMemorySaver

from lingxigraph_dev_task_demo.graphs.stage3_approval import (
    build_graph,
)
from lingxigraph_dev_task_demo.state import RiskLevel


graph = build_graph(InMemorySaver())


def graph_config(thread_id: str) -> dict[str, dict[str, str]]:
    """Build a stable thread configuration for checkpointed graph runs."""

    return {
        "configurable": {
            "thread_id": thread_id,
        }
    }


@pytest.mark.parametrize(
    ("user_request", "expected_level"),
    [
        ("查看日志并定位接口问题", "low"),
        ("重启开发服务", "medium"),
    ],
)
def test_non_high_risk_operation_executes_automatically(
    user_request: str,
    expected_level: RiskLevel,
) -> None:
    """Low- and medium-risk operations should not require approval."""

    config = graph_config(
        f"stage3-automatic-{expected_level}",
    )

    result = graph.invoke(
        {"request": user_request},
        config=config,
    )

    assert result["task_type"] == "operate"
    assert result["risk_level"] == expected_level
    assert result["approval_required"] is False
    assert result["execution_status"] == "simulated"
    assert result.get("approval_action") is None

    assert "执行状态：simulated" in result["result"]
    assert "不执行真实系统命令" in result["result"]
    assert "__interrupt__" not in result


def test_high_risk_operation_pauses_with_expected_payload() -> None:
    """A high-risk operation should pause before simulated execution."""

    config = graph_config("stage3-pause-001")

    paused = graph.invoke(
        {
            "request": "使用 git push --force 推送代码",
        },
        config=config,
    )

    assert "__interrupt__" in paused
    assert paused.get("execution_status") is None
    assert paused.get("result") is None

    payload = paused["__interrupt__"][0].value

    assert payload["task"] == "使用 git push --force 推送代码"
    assert payload["risk_level"] == "high"
    assert "强制推送" in payload["risk_reason"]
    assert payload["allowed_actions"] == [
        "approve",
        "reject",
        "revise",
    ]


def test_approve_resumes_and_simulates_execution() -> None:
    """Approve should preserve the original operation and continue."""

    config = graph_config("stage3-approve-001")

    graph.invoke(
        {
            "request": "使用 git push --force 推送代码",
        },
        config=config,
    )

    resumed = graph.invoke(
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
    assert resumed["risk_level"] == "high"
    assert resumed["normalized_request"] == ("使用 git push --force 推送代码")

    assert "审批动作：approve" in resumed["result"]
    assert "执行状态：simulated" in resumed["result"]
    assert "不执行真实系统命令" in resumed["result"]


def test_reject_finishes_without_simulated_execution() -> None:
    """Reject should terminate the operation without executing it."""

    config = graph_config("stage3-reject-001")

    graph.invoke(
        {
            "request": "执行数据库迁移",
        },
        config=config,
    )

    resumed = graph.invoke(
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
    assert resumed["risk_level"] == "high"

    # 如果进入 simulate_execution，这里会被覆盖为 simulated。
    assert resumed["execution_status"] != "simulated"

    assert "审批动作：reject" in resumed["result"]
    assert "执行状态：rejected" in resumed["result"]


def test_revise_replaces_operation_and_reassesses_risk() -> None:
    """A safe revision should be assessed again and then simulated."""

    config = graph_config("stage3-revise-safe-001")

    graph.invoke(
        {
            "request": "使用 git push --force 推送代码",
        },
        config=config,
    )

    resumed = graph.invoke(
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

    # 证明新操作重新经过了 assess_risk，而不是沿用原来的 high。
    assert resumed["risk_level"] == "low"
    assert resumed["approval_required"] is False
    assert resumed["execution_status"] == "simulated"

    assert "规范化请求：查看日志并创建新分支" in resumed["result"]
    assert "风险等级：low" in resumed["result"]


def test_revise_to_high_risk_operation_interrupts_again() -> None:
    """A still-dangerous revision must produce a second interrupt."""

    config = graph_config("stage3-revise-high-001")

    first_pause = graph.invoke(
        {
            "request": "使用 git push --force 推送代码",
        },
        config=config,
    )

    assert "__interrupt__" in first_pause

    second_pause = graph.invoke(
        Command(
            resume={
                "action": "revise",
                "revised_operation": "执行数据库迁移",
            }
        ),
        config=config,
    )

    assert "__interrupt__" in second_pause

    second_payload = second_pause["__interrupt__"][0].value

    assert second_payload["task"] == "执行数据库迁移"
    assert second_payload["risk_level"] == "high"
    assert "数据库迁移" in second_payload["risk_reason"]

    completed = graph.invoke(
        Command(
            resume={
                "action": "approve",
            }
        ),
        config=config,
    )

    assert "__interrupt__" not in completed
    assert completed["normalized_request"] == "执行数据库迁移"
    assert completed["risk_level"] == "high"
    assert completed["approval_action"] == "approve"
    assert completed["execution_status"] == "simulated"


def test_known_risk_marker_is_forced_into_operate_route() -> None:
    """A known risk operation must not bypass risk assessment."""

    config = graph_config("stage3-force-operate-001")

    result = graph.invoke(
        {
            "request": "创建数据库表保存用户信息",
        },
        config=config,
    )

    assert result["task_type"] == "operate"
    assert result["risk_level"] == "medium"
    assert result["approval_required"] is False
    assert result["execution_status"] == "simulated"


def test_non_operation_request_bypasses_risk_assessment() -> None:
    """An explanation request should preserve the Stage 2 route."""

    config = graph_config("stage3-explain-001")

    result = graph.invoke(
        {
            "request": "解释 Python 装饰器的执行过程",
        },
        config=config,
    )

    assert result["task_type"] == "explain"
    assert result["plan_steps"][0] == "识别核心概念"

    assert result.get("risk_level") is None
    assert result.get("approval_required") is None
    assert result.get("execution_status") is None
    assert "__interrupt__" not in result


def test_low_risk_updates_include_simulated_execution() -> None:
    """The updates stream should show the complete automatic path."""

    config = graph_config("stage3-low-stream-001")

    updates = list(
        graph.stream(
            {
                "request": "查看日志并定位接口问题",
            },
            config=config,
            stream_mode="updates",
        )
    )

    node_names = [next(iter(update)) for update in updates]

    assert node_names == [
        "normalize_request",
        "classify_stage3_task",
        "operate_task",
        "assess_risk",
        "simulate_execution",
        "finalize",
    ]

    assert "approval_gate" not in node_names
