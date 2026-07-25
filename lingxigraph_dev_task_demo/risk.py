"""Deterministic operation-risk assessment rules for Stage 3."""

from __future__ import annotations

from typing import TypedDict

from lingxigraph_dev_task_demo.rules import normalize_whitespace
from lingxigraph_dev_task_demo.state import RiskLevel


class RiskAssessment(TypedDict):
    """Structured result returned by the risk assessment rules."""

    risk_level: RiskLevel
    risk_reason: str
    suggested_action: str
    approval_required: bool


HIGH_RISK_RULES: dict[str, tuple[str, str]] = {
    "rm -rf": (
        "递归强制删除可能造成不可恢复的数据丢失。",
        "先确认目标路径，并使用备份或可恢复的删除方式。",
    ),
    "清空数据库": (
        "清空数据库会批量删除现有业务数据。",
        "先创建数据库备份，并在非生产环境验证清理范围。",
    ),
    "drop table": (
        "删除数据库表会同时移除表结构及其中的数据。",
        "优先创建备份，并通过受控迁移脚本执行结构变更。",
    ),
    "生产环境部署": (
        "直接部署到生产环境可能影响正在运行的业务。",
        "先在测试环境验证，并采用灰度发布或可回滚方案。",
    ),
    "数据库迁移": (
        "数据库迁移可能改变数据结构并影响现有数据。",
        "先备份数据库，在测试环境验证迁移与回滚脚本。",
    ),
    "git push --force": (
        "强制推送可能覆盖远程分支历史和其他人的提交。",
        "创建新分支并通过 Pull Request 合并，避免改写共享历史。",
    ),
    "删除持久化数据": (
        "持久化数据删除后可能无法通过进程重启恢复。",
        "先备份数据，并明确删除范围和恢复方案。",
    ),
    "停止生产服务": (
        "停止生产服务会直接造成业务不可用。",
        "先确认维护窗口、影响范围和服务恢复方案。",
    ),
}


MEDIUM_RISK_RULES: dict[str, tuple[str, str]] = {
    "安装依赖": (
        "安装依赖会改变当前项目环境。",
        "确认依赖版本并保留锁文件，以便复现和回退。",
    ),
    "修改本地配置": (
        "修改本地配置可能影响开发环境的运行行为。",
        "修改前备份配置，并记录变更内容。",
    ),
    "重启开发服务": (
        "重启开发服务会造成短暂的本地服务中断。",
        "确认当前任务已保存，然后再重启服务。",
    ),
    "创建数据库表": (
        "创建数据库表会改变本地数据库结构。",
        "使用版本化迁移脚本记录结构变更。",
    ),
}


LOW_RISK_RULES: dict[str, tuple[str, str]] = {
    "查看日志": (
        "该操作只读取运行日志，不修改系统状态。",
        "可以直接执行模拟操作。",
    ),
    "读取配置": (
        "该操作只读取配置内容，不修改系统状态。",
        "可以直接执行模拟操作。",
    ),
    "运行测试": (
        "该操作用于验证代码行为，通常不修改持久化状态。",
        "可以直接执行模拟操作。",
    ),
    "代码格式化": (
        "该操作只调整代码格式，影响范围有限且可通过版本控制恢复。",
        "可以直接执行模拟操作。",
    ),
    "静态检查": (
        "该操作只分析代码，不执行生产环境变更。",
        "可以直接执行模拟操作。",
    ),
}


RISK_RULES: tuple[
    tuple[RiskLevel, dict[str, tuple[str, str]]],
    ...,
] = (
    ("high", HIGH_RISK_RULES),
    ("medium", MEDIUM_RISK_RULES),
    ("low", LOW_RISK_RULES),
)


def assess_operation_risk(operation: str) -> RiskAssessment:
    """Assess operation risk using deterministic keyword rules.

    Rules are evaluated from high risk to low risk. Therefore, when an
    operation contains markers from multiple levels, the highest matching
    risk level wins.
    """

    candidate = normalize_whitespace(operation).lower()

    for risk_level, rules in RISK_RULES:
        for marker, (reason, suggested_action) in rules.items():
            if marker.lower() in candidate:
                return {
                    "risk_level": risk_level,
                    "risk_reason": reason,
                    "suggested_action": suggested_action,
                    "approval_required": risk_level == "high",
                }

    return {
        "risk_level": "unknown",
        "risk_reason": "未匹配到明确的操作风险规则。",
        "suggested_action": "补充操作目标、环境和影响范围后重新评估。",
        "approval_required": False,
    }
