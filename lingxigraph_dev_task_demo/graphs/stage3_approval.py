"""Stage 3: deterministic risk assessment and human approval."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from lingxigraph import (
    END,
    START,
    Checkpointer,
    RetryPolicy,
    Runtime,
    StateGraph,
    interrupt,
)

from lingxigraph_dev_task_demo.checkpoint import (
    create_sqlite_saver,
)
from lingxigraph_dev_task_demo.failure import (
    SimulatedTransientError,
    failure_simulator,
)
from lingxigraph_dev_task_demo.graphs.stage2_router import (
    Stage2Context,
    debug_task,
    explain_task,
    implement_task,
    normalize_request,
    operate_task,
    unknown_task,
)
from lingxigraph_dev_task_demo.risk import (
    RiskAssessment,
    assess_operation_risk,
)
from lingxigraph_dev_task_demo.rules import (
    classify_task_type,
    normalize_whitespace,
)
from lingxigraph_dev_task_demo.state import (
    ApprovalAction,
    DeveloperTaskState,
    TaskType,
)


RiskRoute = Literal[
    "automatic",
    "approval_required",
]

ApprovalRoute = Literal[
    "approved",
    "rejected",
    "revised",
]


def classify_stage3_task(
    state: DeveloperTaskState,
    runtime: Runtime[Stage2Context],
) -> dict[str, TaskType]:
    """Classify known operational risks before general task routing."""

    normalized_request = state["normalized_request"]
    risk_assessment = assess_operation_risk(normalized_request)

    if risk_assessment["risk_level"] != "unknown":
        task_type: TaskType = "operate"
        classification_source = "risk_rule"
    else:
        task_type = classify_task_type(normalized_request)
        classification_source = "task_rule"

    runtime.stream_writer(
        {
            "stage": "classify_stage3_task",
            "message": "Stage 3 任务类型分类已完成",
            "task_type": task_type,
            "classification_source": classification_source,
        }
    )

    return {
        "task_type": task_type,
    }


def route_task(state: DeveloperTaskState) -> TaskType:
    """Return the branch selected by Stage 3 classification."""

    return state.get("task_type", "unknown")


def assess_risk(
    state: DeveloperTaskState,
    runtime: Runtime[Stage2Context],
) -> RiskAssessment:
    """Assess the normalized operation using deterministic rules."""

    assessment = assess_operation_risk(state["normalized_request"])

    runtime.stream_writer(
        {
            "stage": "assess_risk",
            "message": "操作风险评估已完成",
            "risk_level": assessment["risk_level"],
            "approval_required": assessment["approval_required"],
        }
    )

    return assessment


def route_risk(state: DeveloperTaskState) -> RiskRoute:
    """Route high-risk operations to approval."""

    if state.get("approval_required", False):
        return "approval_required"

    return "automatic"


def approval_gate(
    state: DeveloperTaskState,
    runtime: Runtime[Stage2Context],
) -> dict[str, str]:
    """Pause a high-risk operation and wait for a human decision.

    The node is re-executed after resume. Therefore, no real side effects
    may occur before or around the interrupt call.
    """

    decision = interrupt(
        {
            "task": state["normalized_request"],
            "risk_level": state["risk_level"],
            "risk_reason": state["risk_reason"],
            "suggested_action": state["suggested_action"],
            "allowed_actions": [
                "approve",
                "reject",
                "revise",
            ],
        }
    )

    if not isinstance(decision, dict):
        action: ApprovalAction = "reject"
        revised_operation = ""
        execution_status = "invalid_approval"
    else:
        raw_action = decision.get("action")
        raw_revision = decision.get("revised_operation", "")

        revised_operation = raw_revision if isinstance(raw_revision, str) else ""

        if raw_action == "approve":
            action = "approve"
            execution_status = "approved"
        elif raw_action == "reject":
            action = "reject"
            execution_status = "rejected"
        elif raw_action == "revise":
            if normalize_whitespace(revised_operation):
                action = "revise"
                execution_status = "revision_requested"
            else:
                action = "reject"
                execution_status = "invalid_revision"
        else:
            action = "reject"
            execution_status = "invalid_approval"

    runtime.stream_writer(
        {
            "stage": "approval_gate",
            "message": "已接收人工审批结果",
            "approval_action": action,
            "execution_status": execution_status,
        }
    )

    return {
        "approval_action": action,
        "revised_operation": revised_operation,
        "execution_status": execution_status,
    }


def route_approval(
    state: DeveloperTaskState,
) -> ApprovalRoute:
    """Route according to the validated approval action."""

    action = state.get("approval_action", "pending")

    if action == "approve":
        return "approved"

    if action == "revise":
        return "revised"

    return "rejected"


def apply_revision(
    state: DeveloperTaskState,
    runtime: Runtime[Stage2Context],
) -> dict[str, str | bool]:
    """Replace the operation and send it through risk assessment again."""

    revised_operation = normalize_whitespace(state.get("revised_operation", ""))

    runtime.stream_writer(
        {
            "stage": "apply_revision",
            "message": "已使用修订操作替换原操作",
            "revised_operation": revised_operation,
        }
    )

    return {
        "normalized_request": revised_operation,
        "task_type": "operate",
        "risk_level": "unknown",
        "risk_reason": "",
        "suggested_action": "",
        "approval_required": False,
        "execution_status": "risk_reassessment",
    }


def simulate_execution(
    state: DeveloperTaskState,
    runtime: Runtime[Stage2Context],
) -> dict[str, str | int]:
    """Simulate execution with an optional first-attempt failure.

    This node never executes shell commands or changes the real system.
    Failure bookkeeping lives outside graph state because a failed node
    invocation does not commit a successful state update.
    """

    configurable = runtime.config.get("configurable", {})
    thread_id = "unknown-thread"

    if isinstance(configurable, Mapping):
        raw_thread_id = configurable.get("thread_id")
        if raw_thread_id:
            thread_id = str(raw_thread_id)

    failure_key = f"{thread_id}:simulate_execution"
    attempt = failure_simulator.next_attempt(failure_key)

    if state.get("simulate_failure", False) and attempt == 1:
        runtime.stream_writer(
            {
                "stage": "simulate_execution",
                "message": "模拟瞬时故障，等待自动重试",
                "attempt": attempt,
                "execution_status": "retryable_failure",
            }
        )

        raise SimulatedTransientError("deterministic first-attempt failure")

    runtime.stream_writer(
        {
            "stage": "simulate_execution",
            "message": "操作已完成模拟执行",
            "risk_level": state.get(
                "risk_level",
                "unknown",
            ),
            "attempt": attempt,
            "execution_status": "simulated",
        }
    )

    return {
        "execution_status": "simulated",
        "execution_attempts": attempt,
    }


def finalize(
    state: DeveloperTaskState,
    runtime: Runtime[Stage2Context],
) -> dict[str, str]:
    """Create a unified Stage 3 result."""

    numbered_steps = "\n".join(
        f"{index}. {step}"
        for index, step in enumerate(
            state["plan_steps"],
            start=1,
        )
    )

    task_type = state.get("task_type", "unknown")

    if task_type == "operate":
        risk_level = state.get(
            "risk_level",
            "unknown",
        )
        risk_reason = state.get(
            "risk_reason",
            "该操作尚未完成风险评估。",
        )
        suggested_action = state.get(
            "suggested_action",
            "请补充操作信息后重新评估。",
        )
        execution_status = state.get(
            "execution_status",
            "not_started",
        )
        approval_action = state.get(
            "approval_action",
            "not_required",
        )

        result = (
            f"规范化请求：{state['normalized_request']}\n\n"
            f"任务类型：{task_type}\n\n"
            f"风险等级：{risk_level}\n\n"
            f"风险原因：{risk_reason}\n\n"
            f"建议操作：{suggested_action}\n\n"
            f"审批动作：{approval_action}\n\n"
            f"执行状态：{execution_status}\n\n"
            "安全说明：本 Demo 只生成模拟结果，"
            "不执行真实系统命令。\n\n"
            f"分析：{state['analysis']}\n\n"
            f"建议步骤：\n{numbered_steps}"
        )
    else:
        result = (
            f"规范化请求：{state['normalized_request']}\n\n"
            f"任务类型：{task_type}\n\n"
            f"分析：{state['analysis']}\n\n"
            f"建议步骤：\n{numbered_steps}"
        )

    runtime.stream_writer(
        {
            "stage": "finalize",
            "message": "Stage 3 HITL 流程执行完成",
            "task_type": task_type,
            "execution_status": state.get(
                "execution_status",
                "not_applicable",
            ),
        }
    )

    return {
        "result": result,
    }


builder = StateGraph(
    DeveloperTaskState,
    context_schema=Stage2Context,
    name="stage3_approval",
    version="0.3.1",
)

builder.add_node("normalize_request", normalize_request)
builder.add_node(
    "classify_stage3_task",
    classify_stage3_task,
)

builder.add_node("explain_task", explain_task)
builder.add_node("implement_task", implement_task)
builder.add_node("debug_task", debug_task)
builder.add_node("operate_task", operate_task)
builder.add_node("unknown_task", unknown_task)

builder.add_node("assess_risk", assess_risk)
builder.add_node("approval_gate", approval_gate)
builder.add_node("apply_revision", apply_revision)
builder.add_node(
    "simulate_execution",
    simulate_execution,
    retry=RetryPolicy(
        max_attempts=2,
        initial_interval=0,
        jitter=False,
        retry_on=SimulatedTransientError,
    ),
)
builder.add_node("finalize", finalize)

builder.add_edge(START, "normalize_request")
builder.add_edge(
    "normalize_request",
    "classify_stage3_task",
)

builder.add_conditional_edges(
    "classify_stage3_task",
    route_task,
    {
        "explain": "explain_task",
        "implement": "implement_task",
        "debug": "debug_task",
        "operate": "operate_task",
        "unknown": "unknown_task",
    },
)

builder.add_edge("explain_task", "finalize")
builder.add_edge("implement_task", "finalize")
builder.add_edge("debug_task", "finalize")
builder.add_edge("unknown_task", "finalize")

builder.add_edge("operate_task", "assess_risk")

builder.add_conditional_edges(
    "assess_risk",
    route_risk,
    {
        "automatic": "simulate_execution",
        "approval_required": "approval_gate",
    },
)

builder.add_conditional_edges(
    "approval_gate",
    route_approval,
    {
        "approved": "simulate_execution",
        "rejected": "finalize",
        "revised": "apply_revision",
    },
)

# revise 不能绕过风险检查：
# 新操作重新生成操作建议，然后再次进入 assess_risk。
builder.add_edge("apply_revision", "operate_task")

builder.add_edge("simulate_execution", "finalize")
builder.add_edge("finalize", END)


def build_graph(checkpointer: Checkpointer):
    """Compile Stage 3 with the supplied checkpoint backend."""

    return builder.compile(
        checkpointer=checkpointer,
    )


checkpointer = create_sqlite_saver()
graph = build_graph(checkpointer)
