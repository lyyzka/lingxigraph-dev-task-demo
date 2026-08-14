from lingxigraph_dev_task_demo.failure import failure_simulator
from lingxigraph_dev_task_demo.graph import graph

REQUEST = "重启开发服务并检查运行状态"

thread_id = "demo-retry-day6-001"
failure_key = f"{thread_id}:simulate_execution"

config = {
    "configurable": {
        "thread_id": thread_id,
    }
}

failure_simulator.reset()

print("=" * 68)
print("LingxiGraph Retry Demo")
print("=" * 68)
print(f"thread_id: {thread_id}")
print(f"request: {REQUEST}")
print("simulate_failure: True")
print()
print("Expected behavior:")
print("  attempt 1 -> SimulatedTransientError")
print("  RetryPolicy -> retry")
print("  attempt 2 -> success")
print()
print("-" * 68)

result = graph.invoke(
    {
        "request": REQUEST,
        "simulate_failure": True,
    },
    config=config,
)

print("-" * 68)
print("Actual result")
print(f"execution_status: {result['execution_status']}")
print(f"execution_attempts: {result['execution_attempts']}")
print(f"failure_simulator attempts: {failure_simulator.attempts_for(failure_key)}")
print("=" * 68)