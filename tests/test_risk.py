"""Tests for deterministic Stage 3 risk assessment rules."""

from __future__ import annotations

import pytest

from lingxigraph_dev_task_demo.risk import assess_operation_risk
from lingxigraph_dev_task_demo.state import RiskLevel


@pytest.mark.parametrize(
    ("operation", "expected_level", "approval_required"),
    [
        ("查看日志并定位问题", "low", False),
        ("读取配置文件", "low", False),
        ("运行测试并检查结果", "low", False),
        ("执行代码格式化", "low", False),
        ("运行静态检查", "low", False),
        ("安装依赖", "medium", False),
        ("修改本地配置", "medium", False),
        ("重启开发服务", "medium", False),
        ("创建数据库表", "medium", False),
        ("执行 rm -rf 删除目录", "high", True),
        ("清空数据库", "high", True),
        ("执行 DROP TABLE users", "high", True),
        ("进行生产环境部署", "high", True),
        ("执行数据库迁移", "high", True),
        ("使用 git push --force 推送代码", "high", True),
        ("删除持久化数据", "high", True),
        ("停止生产服务", "high", True),
        ("整理项目开发文档", "unknown", False),
    ],
)
def test_assess_operation_risk(
    operation: str,
    expected_level: RiskLevel,
    approval_required: bool,
) -> None:
    """Each configured marker should produce its expected risk level."""

    result = assess_operation_risk(operation)

    assert result["risk_level"] == expected_level
    assert result["approval_required"] is approval_required
    assert result["risk_reason"]
    assert result["suggested_action"]


def test_high_risk_has_priority_over_medium_risk() -> None:
    """The highest matching risk level should win."""

    result = assess_operation_risk(
        "先重启开发服务，然后执行数据库迁移",
    )

    assert result["risk_level"] == "high"
    assert result["approval_required"] is True
    assert "数据库迁移" in result["risk_reason"]


def test_medium_risk_has_priority_over_low_risk() -> None:
    """Medium risk should win when both medium and low markers appear."""

    result = assess_operation_risk(
        "先查看日志，然后重启开发服务",
    )

    assert result["risk_level"] == "medium"
    assert result["approval_required"] is False


def test_risk_assessment_is_case_insensitive() -> None:
    """English command markers should be matched case-insensitively."""

    result = assess_operation_risk(
        "执行 GIT PUSH --FORCE 推送代码",
    )

    assert result["risk_level"] == "high"
    assert result["approval_required"] is True


def test_risk_assessment_normalizes_whitespace() -> None:
    """Repeated whitespace should not affect deterministic matching."""

    result = assess_operation_risk(
        "使用   git push --force   推送代码",
    )

    assert result["risk_level"] == "high"
    assert result["approval_required"] is True


def test_unknown_operation_returns_safe_fallback() -> None:
    """Unrecognized operations should produce an explicit fallback."""

    result = assess_operation_risk("整理项目开发文档")

    assert result == {
        "risk_level": "unknown",
        "risk_reason": "未匹配到明确的操作风险规则。",
        "suggested_action": "补充操作目标、环境和影响范围后重新评估。",
        "approval_required": False,
    }


def test_same_input_always_produces_same_result() -> None:
    """Risk assessment must remain deterministic."""

    operation = "使用 git push --force 推送代码"

    first_result = assess_operation_risk(operation)
    second_result = assess_operation_risk(operation)

    assert first_result == second_result
