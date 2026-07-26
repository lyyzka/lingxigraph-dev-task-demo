"""Tests for deterministic Stage 3 retry behavior."""

from __future__ import annotations

from lingxigraph import InMemorySaver

from lingxigraph_dev_task_demo.failure import failure_simulator
from lingxigraph_dev_task_demo.graphs.stage3_approval import (
    build_graph,
)


graph = build_graph(InMemorySaver())


def graph_config(thread_id: str) -> dict[str, dict[str, str]]:
    """Build a stable thread configuration."""

    return {
        "configurable": {
            "thread_id": thread_id,
        }
    }


def test_execution_without_failure_simulation_runs_once() -> None:
    """Normal execution should complete on its first attempt."""

    failure_simulator.reset()

    thread_id = "day5-retry-disabled-001"
    config = graph_config(thread_id)

    result = graph.invoke(
        {
            "request": "查看日志并定位接口问题",
            "simulate_failure": False,
        },
        config=config,
    )

    failure_key = f"{thread_id}:simulate_execution"

    assert result["execution_status"] == "simulated"
    assert result["execution_attempts"] == 1
    assert failure_simulator.attempts_for(failure_key) == 1


def test_first_failure_is_retried_and_second_attempt_succeeds() -> None:
    """The deterministic transient failure should be retried once."""

    failure_simulator.reset()

    thread_id = "day5-retry-enabled-001"
    config = graph_config(thread_id)

    result = graph.invoke(
        {
            "request": "查看日志并定位接口问题",
            "simulate_failure": True,
        },
        config=config,
    )

    failure_key = f"{thread_id}:simulate_execution"

    assert result["execution_status"] == "simulated"
    assert result["execution_attempts"] == 2
    assert failure_simulator.attempts_for(failure_key) == 2
