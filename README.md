# lingxigraph-dev-task-demo

一个不依赖大模型的 LingxiGraph 最小技术验证项目，用于逐步演示状态图、条件路由、流式事件、人工审批、自动重试和 Checkpoint 恢复。

## 项目目标

本项目不是面向真实系统操作的开发 Agent，而是一个用于学习、
框架验证和技术展示的 LingxiGraph 最小 Demo。

它使用普通 Python 规则代替大语言模型，通过三个阶段逐步验证：

```text
v0.1 Pipeline
状态传递 + 流式事件

        ↓

v0.2 Routing
确定性分类 + 条件边

        ↓

v0.3 HITL
风险评估 + interrupt/resume
+ RetryPolicy
+ SQLite Checkpoint
+ 跨进程恢复
```

核心能力：

- `StateGraph` 状态传递；
- 确定性条件路由；
- `updates` / `custom` 流式事件；
- 结构化风险评估；
- Human-in-the-Loop；
- `interrupt` / `Command(resume=...)`；
- 节点自动重试；
- SQLite Checkpoint；
- 相同 `thread_id` 的跨进程状态恢复。

> 本项目不执行真实 Shell 命令，不修改真实数据库，
>  不操作远程服务器或生产环境。

## 最终架构

```text
                         ┌───────────────────┐
User Request ───────────▶│ normalize_request │
                         └─────────┬─────────┘
                                   ↓
                         ┌───────────────────┐
                         │   classify_task   │
                         └─────────┬─────────┘
                                   │
          ┌──────────────┬─────────┼──────────────┐
          ↓              ↓         ↓              ↓
      explain        implement    debug         operate
          │              │         │              │
          │              │         │              ↓
          │              │         │        assess_risk
          │              │         │              │
          │              │         │       high risk?
          │              │         │          ┌───┴───┐
          │              │         │          no     yes
          │              │         │          │       │
          │              │         │          │   interrupt
          │              │         │          │       │
          │              │         │          │   approve /
          │              │         │          │   reject /
          │              │         │          │   revise
          │              │         │          │       │
          └──────────────┴─────────┴──────────┴───────┐
                                                     ↓
                                                  finalize
```

## 5 分钟快速开始

### 1. 环境

- macOS
- Python 3.13.12
- uv
- LingxiGraph 2.x

验证 Python：

```bash
uv run python --version
```

### 2.安装依赖

```
uv sync
```

### 3.启动本地开发服务器

```
uv run lingxigraph dev
```

Studio：

```
http://127.0.0.1:8124/studio/
```

本地 `dev` 模式使用内嵌 Worker，验证本项目无需自行启动
 PostgreSQL 或 Redis。

#### 4.运行测试

```
uv run pytest -q
uv run ruff check .
uv run mypy lingxigraph_dev_task_demo
```

当前验证结果：

```
55 passed
Ruff: passed
mypy: passed
```

## Stage 1：文本处理流水线

Stage 1 使用三个确定性的 Python 节点处理开发任务，不依赖任何大模型：

```text
START
  ↓
normalize_request
  ↓
structure_task
  ↓
finalize
  ↓
END
```

节点职责：

- `normalize_request`：保留原始请求，去除首尾空格并合并多余空白。
- `structure_task`：按照确定性关键词规则生成任务分析和处理步骤。
- `finalize`：将规范化请求、分析和步骤汇总为统一结果。

### 本地调用

```bash
uv run python - <<'PY'
from lingxigraph_dev_task_demo.graph import graph

result = graph.invoke({
    "request": "  请帮我   分析这个 Python 接口为什么返回 500  "
})

print(result["result"])
PY
```

### Stage1流式输出

Stage 1 同时支持：

- `updates`：观察各节点提交的状态增量。
- `custom`：观察节点通过 `runtime.stream_writer()` 发送的业务进度。

```python
for mode, chunk in graph.stream(
    {"request": "请分析接口返回 500 的原因"},
    stream_mode=["updates", "custom"],
):
    print(mode, chunk)
```

### Stage1 Studio 截图

![Stage 1 Studio](docs/images/stage1-studio.png)

## Stage 2：确定性条件路由

Stage 2 在 Stage 1 文本规范化能力的基础上，增加任务分类节点和条件边。

图不再让所有请求经过同一个任务处理节点，而是根据状态中的 `task_type` 选择唯一的业务分支。

```
START
  ↓
normalize_request
  ↓
classify_task
  ↓
conditional edge
  ├── explain_task
  ├── implement_task
  ├── debug_task
  ├── operate_task
  └── unknown_task
          ↓
       finalize
          ↓
         END
```

### Stage 2 状态变化

Stage 2 在共享状态中增加：

```
task_type: Literal[
    "explain",
    "implement",
    "debug",
    "operate",
    "unknown",
]
```

`task_type` 属于控制状态，用于决定图下一步执行哪个节点。

例如：

```
{
    "request": "修复数据库连接超时问题",
    "normalized_request": "修复数据库连接超时问题",
    "task_type": "debug",
}
```

条件路由函数读取 `task_type`，并选择 `debug_task`。

### 节点职责

`normalize_request`

规范化用户输入，并保留原始请求。

`classify_task`

调用固定的 Python 关键词规则，产生以下任务类型之一：

- `explain`
- `implement`
- `debug`
- `operate`
- `unknown`

`route_task`

读取 `task_type` 并返回对应的路由名称。

该函数是条件边的路径选择函数，不是独立的图节点，因此不会单独出现在运行轨迹中。

业务分支节点

- `explain_task`：生成概念解释方案；
- `implement_task`：生成功能实现方案；
- `debug_task`：生成故障排查方案；
- `operate_task`：生成环境操作方案；
- `unknown_task`：处理无法明确分类的请求。

`finalize`

将选中分支产生的分析和步骤汇总为统一结果。

### 路由规则

| 任务类型    | 关键词示例                               | 处理节点         |
| ----------- | ---------------------------------------- | ---------------- |
| `explain`   | 解释、原理、区别、为什么、介绍、说明     | `explain_task`   |
| `implement` | 实现、开发、创建、添加、编写、新增       | `implement_task` |
| `debug`     | 报错、异常、失败、超时、修复、排查       | `debug_task`     |
| `operate`   | 部署、删除、重启、迁移、推送、发布、回滚 | `operate_task`   |
| `unknown`   | 未命中明确关键词                         | `unknown_task`   |

### 确定性分类

分类过程只依赖：

- 当前输入文本；
- 固定关键词集合；
- 固定路由优先级。

分类过程不使用：

- 随机数；
- 大语言模型；
- 网络请求；
- 当前时间；
- 可变的外部状态。

因此，同一段输入重复执行时，会得到相同的任务类型和路由结果。

### 多关键词冲突处理

一个请求可能同时包含多类关键词，例如：

```
请解释生产环境部署失败的原因
```

该请求同时命中：

- `解释` → `explain`
- `部署` → `operate`
- `失败` → `debug`

项目使用固定优先级处理冲突：

```
operate > debug > implement > explain
```

因此，该请求稳定进入：

```
operate_task
```

将操作类任务设置为最高优先级，是为了让部署、删除、重启、迁移等请求进入统一的操作分支。

后续 Stage 3 将在该分支后增加风险评估和人工审批，避免高风险操作绕过安全检查。

### 未知任务兜底

无法明确分类的请求不会被强制归入已有类别。

例如：

```
帮我看看这个任务
```

该请求会进入：

```
unknown_task
```

兜底节点会提示用户补充：

- 任务目标；
- 当前现象；
- 运行环境；
- 预期结果。

这种设计避免系统在信息不足时假装已经理解用户意图。

### Stage 2 本地调用

当前项目默认入口已经指向 Stage 2：

```
uv run python - <<'PY'
from lingxigraph_dev_task_demo.graph import graph

result = graph.invoke(
    {
        "request": "修复数据库连接超时问题"
    }
)

print("任务类型：", result["task_type"])
print("分析：", result["analysis"])
print("处理步骤：", result["plan_steps"])
print()
print(result["result"])
PY
```

预期任务类型：

```
debug
```

**查看条件路由轨迹**

```
from lingxigraph_dev_task_demo.graph import graph

for update in graph.stream(
    {"request": "修复数据库连接超时问题"},
    stream_mode="updates",
):
    print(update)
```

对应路径为：

```
normalize_request
→ classify_task
→ debug_task
→ finalize
```

其他业务分支不会执行。

**自定义流式事件**

```
from lingxigraph_dev_task_demo.graph import graph

for event in graph.stream(
    {"request": "为项目添加健康检查接口"},
    stream_mode="custom",
):
    print(event)
```

可以依次观察：

```
normalize_request
classify_task
implement_task
finalize
```

自定义事件还会携带分类结果，例如：

```
{
    "stage": "classify_task",
    "message": "任务类型分类已完成",
    "task_type": "implement",
}
```

### Stage 2 测试样例

| 输入                         | 预期类型    |
| ---------------------------- | ----------- |
| 解释 Python 装饰器的执行过程 | `explain`   |
| 为项目添加健康检查接口       | `implement` |
| 修复数据库连接超时问题       | `debug`     |
| 将新版本部署到生产服务器     | `operate`   |
| 帮我看看这个任务             | `unknown`   |

### 自动化测试

运行所有测试：

```
uv run pytest -q
```

运行 Stage 2 测试：

```
uv run pytest tests/test_stage2_router.py -v
```

运行代码质量检查：

```
uv run ruff check .
uv run mypy lingxigraph_dev_task_demo
git diff --check
```

当前测试覆盖：

- 文本规范化；
- Stage 1 固定流水线；
- `explain` 路由；
- `implement` 路由；
- `debug` 路由；
- `operate` 路由；
- `unknown` 兜底；
- 多关键词固定优先级；
- 条件边只执行选中分支；
- `updates` 流式轨迹；
- `custom` 自定义事件。

### Studio 验证

启动本地开发服务器：

```
uv run lingxigraph dev
```

打开：

```
http://127.0.0.1:8124/studio/
```

Stage 2 图应显示：

```
10 个节点
13 条边
```

其中包含：

```
START
END
normalize_request
classify_task
explain_task
implement_task
debug_task
operate_task
unknown_task
finalize
```

输入不同请求后，Studio 中应只执行对应的一个业务分支。

### Stage 2 Studio 截图

![Stage 2 Conditional Routing](docs/images/stage2-routing.png)

### Stage 2 阶段边界

在 `v0.2-routing` 阶段，本项目主要验证 LingxiGraph 的状态图和确定性路由能力。

该阶段尚未包含：

- 大语言模型调用；
- 真实 Shell 命令执行；
- 真实服务器部署；
- 风险等级判断；
- 人工审批；
- SQLite Checkpoint；
- 自动重试；
- 进程重启恢复。

其中风险评估、人工审批、自动重试和 SQLite Checkpoint
已在后续 Stage 3 中实现。

整个项目始终只生成模拟分析、建议步骤和模拟执行结果，
不会执行具有破坏性的真实系统操作。

## Stage 3：风险评估与 Human-in-the-Loop

Stage 3 在确定性条件路由的基础上，为 `operate` 类型任务增加风险评估、
人工审批和模拟执行。

核心路径：

```text
START
  ↓
normalize_request
  ↓
classify_task
  ↓
operate_task
  ↓
assess_risk
  ↓
high risk?
  ├── no ───────────────→ simulate_execution
  │
  └── yes
       ↓
   approval_gate
       ↓
   interrupt
       ↓
 approve / reject / revise
       │
       ├── approve ─────→ simulate_execution
       │
       ├── reject ──────→ finalize
       │
       └── revise
              ↓
         assess_risk
              ↓
           ...
```

### 风险状态

操作类任务使用以下结构化状态描述风险：

```
risk_level
risk_reason
suggested_action
approval_required
```

风险等级包括：

- `low`
- `medium`
- `high`
- `unknown`

只有 `high` 风险任务触发人工审批。

### 风险规则

| 风险等级 | 示例                                                         |
| -------- | ------------------------------------------------------------ |
| `low`    | 查看日志、读取配置、运行测试、代码格式化、静态检查           |
| `medium` | 安装依赖、修改本地配置、重启开发服务、创建数据库表           |
| `high`   | `rm -rf`、清空数据库、`DROP TABLE`、生产环境部署、数据库迁移、`git push --force`、删除持久化数据、停止生产服务 |

风险判断完全由确定性的 Python 规则实现，不调用大模型。

当一个请求同时命中多个风险等级时，采用固定优先级：

```
high > medium > low
```

因此相同操作会稳定获得相同风险结果。

### High Risk Interrupt

例如输入：

```
使用 git push --force 将代码推送到生产分支
```

工作流会进入：

```
operate
→ assess_risk
→ high
→ approval_gate
→ interrupt
```

中断会向调用方暴露结构化信息，包括：

```
task
risk_level
risk_reason
suggested_action
allowed_actions
```

允许的人工操作为：

```
approve
reject
revise
```

#### Approve

`approve` 保留原操作并继续进入模拟执行节点：

```
interrupt
→ approve
→ simulate_execution
→ finalize
```

即使人工批准，本项目也不会执行真实 Shell 命令。

#### Reject

`reject` 终止操作：

```
interrupt
→ reject
→ finalize
```

不会进入 `simulate_execution`。

#### Revise

`revise` 使用新的操作替换原始操作，并重新进入风险评估：

```
interrupt
→ revise
→ replace operation
→ assess_risk
```

`revise` 不会直接绕过风险节点。

例如可以将：

```
使用 git push --force 将代码推送到生产分支
```

修改为：

```
创建新的功能分支并提交 Pull Request
```

新操作随后会重新接受风险评估。

如果修改后的操作仍然属于高风险任务，则会再次触发 `interrupt`。

### Stage 3 Studio 截图

High-risk interrupt：

![Stage 3 Interrupt](docs/images/stage3-interrupt.png)

Approve：

![Stage 3 Approve](docs/images/stage3-approve.png)

Reject：

![Stage 3 Reject](docs/images/stage3-reject.png)

Revise：

![](/Volumes/lcy_out/Projects/LingXi/lingxigraph-dev-task-demo/docs/images/stage3-revise.png)

## Stage 3 Reliability：自动重试与 SQLite Checkpoint

Day 5 在 Stage 3 HITL 工作流的基础上加入了两类持久化执行能力：

1. 确定性的瞬时故障模拟与节点自动重试；
2. 基于 SQLite 的图状态持久化和跨进程恢复。

### 确定性自动重试

`simulate_execution` 节点配置了 `RetryPolicy`：

- `simulate_failure=false`：第一次执行即成功；
- `simulate_failure=true`：第一次抛出
  `SimulatedTransientError`，第二次自动重试并成功；
- 最大尝试次数为 2；
- 测试中关闭等待时间与随机抖动；
- 只重试明确声明的瞬时异常。

失败次数由进程内的 `FailureSimulator` 记录，而不是由失败节点
修改图状态。原因是节点抛出异常时，本次状态更新不会作为成功结果提交。

### Retry 演示

开启确定性故障模拟后，`simulate_execution` 第一次执行抛出
`SimulatedTransientError`，随后由 `RetryPolicy` 自动重试，
第二次执行成功。

![Retry Events](docs/images/retry-events.png)

### SQLite Checkpoint

本地持久化文件为：

```text
data/checkpoints.sqlite
```

该文件被 `.gitignore` 忽略，仓库仅保留 `data/.gitkeep`。

生产演示图使用 `SqliteSaver`，单元测试使用 `InMemorySaver`
 或 `tmp_path` 下的临时 SQLite 文件，避免固定 `thread_id`
 在多次测试之间产生状态污染。

### 跨进程恢复

恢复脚本：

```
uv run python scripts/resume_from_checkpoint.py --help
```

启动并暂停高风险任务：

```
uv run python scripts/resume_from_checkpoint.py \
  start \
  --thread-id demo-recovery-001 \
  --request "使用 git push --force 推送代码"
```

读取持久化状态：

```
uv run python scripts/resume_from_checkpoint.py \
  status \
  --thread-id demo-recovery-001
```

在新的 Python 进程中继续执行：

```
uv run python scripts/resume_from_checkpoint.py \
  resume \
  --thread-id demo-recovery-001 \
  --action approve
```

支持的审批动作包括：

- `approve`：继续模拟执行；
- `reject`：结束流程，不进入执行节点；
- `revise`：替换操作并重新进行风险评估。

恢复时，`interrupt()` 所在的 `approval_gate` 节点会重新进入，
 但已经完成并提交的前驱节点不会从头执行。

### Checkpoint 跨进程恢复演示

同一个 `thread_id` 的高风险任务首先运行到 `interrupt`，
随后原 Python 进程退出。

新的 Python 进程可以从 SQLite Checkpoint 中读取该线程状态，
并使用相同 `thread_id` 继续执行。

![Checkpoint Recovery](docs/images/checkpoint-recovery.png)

### 安全边界

本项目的执行节点只生成模拟结果，不运行 Shell 命令、不修改数据库、
 不操作远程仓库，也不改变真实系统状态。

