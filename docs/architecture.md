# 系统架构与运维边界

<a name="components"></a>

## 组件

```mermaid
flowchart LR
  Browser["浏览器"] --> API["本机回环地址上的 FastAPI"]
  API --> Store["工单存储"]
  Store --> Graph[LangGraph]
  CLI --> Graph
  Graph --> Step["受限 Agent 单步执行"]
  Loop["手写 Python 循环"] --> Step
  Step --> Model["离线策略或 OpenAI SDK"]
  Step --> KB["BM25 与本地 SVD 向量"]
  Step --> MCP["本地 stdio MCP"]
  Graph --> Checkpoints[("检查点数据库")]
  Store --> Ledger[("业务数据库")]
  API --> Cases["离线评估"]
  Cases --> Graph
```

CLI 与工作台采用同一套函数调用校验器。每个函数接收一个具名字符串参数。仅已注册的只读工具会进入模型的工具定义。第三次相同请求将停止循环。每轮最多接收四次工具调用。

工作台通过进程内文章检索避免每次搜索都启动子进程。同一检索功能也可通过 MCP 发现。故障、账户与订单查询使用新建的本地 MCP 子进程，超时设置为 20 秒。操作者请求转人工时，单独调用受限的 MCP 接口返回转人工单号。只有应用可以持久化这项模拟操作。飞书投递要求审批完成后由审批员单独确认。

<a name="approval-state"></a>

## 审批状态

```mermaid
stateDiagram-v2
  [*] --> new
  new --> queued
  queued --> running
  new --> running: 同步客户端
  running --> running: 工具观察结果
  running --> pending: 有依据的草稿
  running --> escalated: 证据不足
  running --> limit: 预算耗尽
  running --> failed: 异常
  pending --> sent: 批准
  pending --> rejected: 拒绝
  pending --> escalated: 手动转人工
```

审核是独立的 LangGraph 节点。恢复执行不会重新生成草稿。CLI 使用内存检查点存储；工作台在 SQLite 检查点存储中恢复相同运行 ID，并在记录结果前重新校验草稿。手动转人工路径在工作流中拒绝投递，并在应用业务账本中写入转人工记录。缺少来源时触发交接，不执行写入。

<a name="sqlite-relationships"></a>

## SQLite 数据关系

```mermaid
erDiagram
  TICKETS ||--o| RUNS : "启动"
  RUNS ||--o| DECISIONS : "接收审批"
  RUNS ||--o| OUTBOX : "排队"
  OUTBOX ||--o| DISPATCH : "发放租约"
  DISPATCH ||--o| RECEIPTS : "确认"
  RUNS ||--o{ CHECKPOINTS : "恢复"
  TICKETS { int id PK }
  RUNS { string id PK }
  DECISIONS { string run PK }
  OUTBOX { string run PK }
  CHECKPOINTS { string thread_id }
  EVALUATIONS { int id PK }
```

运行 ID 同时作为检查点线程 ID。工作流数据库和业务数据库相互独立。SQLite 的立即事务将审批、状态更新和发件箱插入操作串行化。唯一运行键可防止重复审批与重复投递。工作流恢复可能先于业务账本事务提交完成；重试相同决定时，可以协调匹配的已完成检查点。两个数据库之间不提供分布式事务。

<a name="local-team-and-recovery-model"></a>

## 本地团队与恢复机制

受信任的机器操作者通过 CLI 配置账户。团队工作区使用 HTTP Basic 凭据认证，对照带盐 PBKDF2-SHA256 摘要（600,000 次迭代）。注册表将每个用户名绑定到一个租户。重新配置账户可轮换凭据、修改角色。独立进程或浏览器配置文件避免共享缓存的凭据。演示仅使用本机回环地址。

公网预发布环境要求团队注册表、明确配置主机名、共享 Token 种子，以及通过 Caddy 启用 TLS。当前不提供 SSO 或按租户计费。

服务端根据认证身份确定工作区。工单、评估、检查点和接收端数据库按租户分区。仅审批员可批准、拒绝或转人工，操作员可以创建和运行工单。应用在服务端将审批决定关联到用户名。单用户模式将决定标注为 demo。历史决定的审批员字段仍为 null。

模型运行的恢复期限为 15 分钟。运行过期时，存在已中断审批检查点的任务重新进入待审批状态。其他未完成任务标记为失败，不重放模型请求。需要重试时创建新工单。仅当业务账本仍标记为 running 时，终态更新才能成功。

审批通过时，在一个事务中插入发件箱记录与投递记录。发送端领取带随机 Token 的 60 秒租约，在独立的模拟接收端数据库记录一次投递效果，再使用同一 Token 确认。过期 Token 无法完成任务。相同运行 ID 和载荷第二次投递时返回已有结果，载荷不同时拒绝。历史发件箱记录没有对应投递记录，不会被重放。`sent` 仅表示已进入本地队列，独立回执确认模拟投递完成。

Worker 在启动时及服务期间定期协调租约。CLI 也支持显式恢复。维护操作应在服务停止时运行。清理排除 new、running、pending 和尚未确认投递的工单。截止时间依据运行开始、审批决定与回执完成三者中最新的 UTC 时间计算。清理移除已过期的业务记录、检查点、写入和评估报告；仅保留不透明的回执键用于去重。备份、SQLite 日志、账户数据及导出文件需各自制定生命周期策略。

<a name="http-boundary"></a>

## HTTP 安全边界

浏览器在每次 POST 请求中通过 `X-CSRF-Token` 发送页面 Token，并附带匹配的 Origin。公网模式接受配置的 HTTPS 主机名。团队 Token 绑定租户、账户及角色。CSRF 防护独立于身份验证。

| 方法 | 接口 | 输入或结果 |
| --- | --- | --- |
| GET / POST | /api/tickets | 列出工单，或使用 `body` 创建工单 |
| GET | /api/tickets/{id} | 单张工单及运行状态 |
| POST | /api/tickets/{id}/run | `mode` 默认为 offline（离线）；真实模式要求 `confirm_cost: true` |
| GET | /api/runs/{id} | 草稿、轨迹、使用量、耗时、状态与审批 |
| POST | /api/runs/{id}/decision | `action` 为 approve、reject 或 escalate |
| POST / GET | /api/evaluations 和 /api/evaluations/{id} | 执行或读取固定样例评估报告 |
| GET | /api/metrics | 最新评估 ID 与运行汇总指标 |

<a name="measurement"></a>

## 指标与测量

每条检索标注对应一个预期文档。Recall@3 与倒数排名以 25 条可回答查询的前三条结果为准，另有五条查询用于测量拒答能力。小规模语料使用显式主题锚点、中文字符二元组与英文单词。这些分数不能证明对陌生词汇的泛化能力，ID 匹配也不能保证事实意义上的蕴含。

34 个工作流场景使用确定性策略与进程内固定测试数据。成功要求状态、来源、工具顺序与投递内容均符合预期。测试还单独验证实际 stdio 传输。成功的真实模型请求记录提供方的使用量、耗时（毫秒）及结束原因，缺少使用量时标记为不可用。不存储模型隐藏的推理过程。
