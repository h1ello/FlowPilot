# FlowPilot

**面向业务自动化的可靠 AI Agent**

FlowPilot 将客服工单转化为附带引用依据的回复，供人工审核。默认演示在本地运行，无须 API Key。审批只写入模拟发件箱。完成明确配置后，团队审批员还可以单独确认，将已审批的文本发送至飞书。详见[业务连接器](docs/connectors.md)。

可选的[飞书群消息接入](docs/connectors.md#feishu-inbox)通过长连接接收群内 @机器人的文本，自动创建待启动工单。模型执行、审批和飞书发送仍需分别确认。

**v0.3.0-rc.1** 新增混合检索、持久化任务队列、可选业务连接器，以及配备私有 Prometheus 监控的 [Linux 预发布环境](docs/deployment.md)。真实企业租户与公网部署仍待验证，详见[预发布说明](docs/release-0.3.0-rc.1.md)。

尚未发布的变更新增[单工作区离线快照与恢复演练](docs/deployment.md#single-workspace-offline-restore-drill)，核对待审批检查点及本地投递回执。整个团队的加密备份与主机恢复仍是独立的运维工作。

0.2 版本新增[团队审批](#optional-local-team-workspace)、租户隔离、带租约的投递机制与数据保留控制。单用户演示无须密码，测试不同角色时请使用独立的团队工作区。

[中文指南](docs/guide-zh.md) · [系统架构](docs/architecture.md) ·
[评估数据](docs/results/offline.json) · [面试演示](docs/interview-zh.md)

![FlowPilot 工作台：虚构工单示例](docs/images/overview.png)

尚未发布的工作台改进让桌面端及窄屏上的概览、工单、审批队列与评估结果更易阅读。工作流分布根据当前工作区的真实工单状态统计，并非模拟监控数据。详见[手机端预览](docs/images/overview-mobile.png)和[设计与验证说明](docs/ui-design.md)。

<a name="quick-start"></a>

## 快速开始

安装后运行 `python -m flowpilot serve`，访问 http://127.0.0.1:8000。
选择示例、创建工单、运行离线 Agent 并核对引用依据。服务重启后，浏览器仍使用同一个本地数据库。仅对明确准备发送至已配置模型提供方的虚构工单，选择付费模式。

在已启用 Conda 的 PowerShell 中，从仓库根目录执行以下命令创建环境。已有环境时请参考[安装说明](#install-with-conda)。

```powershell
conda env create -f environment.yml
conda activate flowpilot
python -m flowpilot demo
python -m flowpilot eval
python -m flowpilot serve
```

CLI 演示的场景为 30 名员工无法登录。输入 `approve` 之前，依据文章 `KB-101` 和故障记录 `INC-42` 核对回复草稿。批准后模拟发件箱应有一条记录，拒绝后应为空。

```mermaid
flowchart LR
    T["工单"] --> A[Agent]
    A --> R["文章检索 / MCP 状态查询"]
    R --> A
    A --> C{"引用依据匹配？"}
    C -->|否| E["转人工"]
    C -->|是| H{"人工审批"}
    H -->|批准| O["模拟发件箱"]
    H -->|拒绝| X["结束"]
```

<a name="current-status"></a>

## 当前功能

FlowPilot 提供离线安装检查和同步 LLM 客户端。`LLMClient.chat()` 接收含 system、user 和 assistant 角色的文本消息，通过 OpenAI Python SDK 发起一次非流式聊天补全请求，禁用 SDK 自带的重试。默认模型提供方为 DeepSeek。

返回的 `LLMResponse` 包含回复、提供方返回的模型名称、结束原因和 Token 使用量。缺少使用量时表示为 `None`。配置、身份认证、超时、限流、连接及无效响应错误均通过 `LLMError` 的子类表示。

<a name="tool-calling-and-reference-data"></a>

## 工具调用与参考数据

将 `FLOWPILOT_RETRIEVAL` 设置为 `bm25`、`vector` 或 `hybrid`（默认）。
向量索引使用本地 TF-IDF、截断 SVD 和余弦相似度。混合检索通过倒数排名融合（RRF）合并排名。运行 `python -m flowpilot holdout --mode all`，与[已记录的结果](docs/results/comparison.json)对照。三种方式在这一小规模语料上的结果相同，均不使用托管嵌入服务。

`flowpilot.agent.run_agent` 中的手写循环支持白名单只读工具，并返回交互记录。默认最多执行五轮。

24 篇 Markdown 文章采用主题锚点和双语 BM25 排名。`retrieve(query, k=3)` 返回按相关性排序的段落。Agent 使用排名第一的段落，证据缺失时转人工。内置 Model Context Protocol（MCP）服务通过本地标准输入输出（stdio）提供知识检索、服务状态、订单（`ORD-1001`、`ORD-1002`）及账户（`ACC-101`、`ACC-102`）查询。只有审批处理程序可以请求模拟转人工单号，并写入发件箱。

<a name="review-a-ticket"></a>

## 审核工单

CLI 使用内存检查点。本地工作台将工单、执行轨迹、审批决定及模拟发件箱存储在 `.flowpilot/` 下的 SQLite 数据库中。请仅使用虚构数据。每张工单只能执行一次，且最多记录一次审批决定。

运行 `python -m flowpilot demo` 审核示例回复。离线策略使用检索段落及本地 MCP 状态。LangGraph 会在投递前暂停。输入 `approve` 将草稿加入模拟发件箱，其他交互响应均视为拒绝。检查点仅在当前进程生命周期内有效。

仅在确实要将工单内容发送到已配置的模型提供方时使用 `--live`。真实模式要求支持工具调用的模型，并进行交互式审批。离线策略是确定性的；引用校验只比较来源 ID，无法验证每一项陈述，仍需操作者核对草稿。

![登录故障工单暂停等待审核，并提供两条引用依据](docs/images/review.png)

```powershell
python -m flowpilot demo --ticket "invoice request" --decision reject
python -m flowpilot demo --ticket "office furniture"
```

第一条工单以 `rejected`（拒绝）结束；第二条因没有匹配文章而以 `escalated`（转人工）结束，两次均不产生模拟发件记录。

<a name="evaluate-offline"></a>

## 离线评估

运行 `python -m flowpilot eval` 输出 JSON，或添加 `--format markdown` 输出表格。
34 个场景检查最终状态、引用、工具调用顺序及发件箱内容。任意案例失败时，退出码为 1。策略和状态查询均采用确定性测试数据。这些指标反映工作流行为，并不表示托管模型的准确率。里程碑及验收标准详见[路线图](docs/roadmap.md)。

<a name="project-layout"></a>

## 项目结构

```text
src/flowpilot/       命令行、配置、Agent、客服工作流、MCP 与评估
src/flowpilot/llm/   聊天客户端、响应类型与异常
examples/chat.py     真实模型客服示例
tests/               离线单元、工作流、MCP 与 CLI 测试
docs/roadmap.md      开发路线图
pyproject.toml       打包、开发依赖、pytest 与 Ruff 配置
environment.yml      Conda 环境
.env.example         本地 LLM 配置模板
.gitignore           Git 排除的本地文件
AGENTS.md            编码与审查指南
CHANGELOG.md         未发布变更
```

<a name="install-with-conda"></a>

## 使用 Conda 安装

在已启用 Conda 的 PowerShell 中，从仓库根目录运行以下命令。Conda 管理 Python 3.11 和 pip；pip 以可编辑模式安装项目，并通过 `dev` 扩展安装 pytest、Ruff 等开发依赖。

首次创建环境：

```powershell
conda env create -f environment.yml
conda activate flowpilot
```

如果已有 Python 3.11 环境：

```powershell
conda activate flowpilot
python -m pip install -e ".[dev]"
```

<a name="optional-local-team-workspace"></a>

### 可选：本地团队工作区

共享演示请使用独立目录，并在交互提示中为各用户设置不同的、至少 12 字符的密码。

```powershell
python -m flowpilot member east amy operator --data-dir .flowpilot/team
python -m flowpilot member east ben reviewer --data-dir .flowpilot/team
python -m flowpilot serve --team --data-dir .flowpilot/team
```

浏览器在本机回环地址使用 HTTP Basic 认证。存在成员注册表时，启动自动启用认证。不同租户使用独立数据库，仅审批员可以作出审批决定。不同身份请使用独立浏览器配置文件。再次运行 `member` 可在同一租户内更换密码或角色。

演示服务仅限本机回环地址。浏览器通过 `Prefer: respond-async` 请求异步执行，轮询返回的运行 ID，直到状态不再是 `queued` 或 `running`。每个租户最多排队 128 个运行任务，每个进程有两个 Worker 从 SQLite 领取任务。队列已满时返回 HTTP 429，进程繁忙时返回 503，两者均带有 Retry-After。现有本地同步客户端可以省略该请求头。

运行 `python scripts/load_test.py` 复现[本机并发负载测试](docs/results/load.json)。它分批（每批 64 次）检查 32 个离线任务及 640 次读取，不涉及 TLS 或外部服务。这些测量值不能预测生产环境的容量。

<a name="recover-and-retain"></a>

### 恢复与数据保留

运行 `python -m flowpilot recover` 回收过期的模拟投递任务，并协调中断的模型运行。应用也会在启动后首次访问工作区时进行检查，绝不自动重复计费调用。

运行 `python -m flowpilot prune --days 30` 预览清理结果。先停止服务，再添加 `--apply` 重新执行以删除符合条件的记录。针对团队数据，可在上述命令中添加 `--data-dir .flowpilot/team --tenant east`。删除记录前请阅读[运维边界](docs/architecture.md)。

<a name="verify-offline"></a>

## 离线验证

运行 `python -m flowpilot holdout`，对 8 篇未见过的虚构文章与原有 24 篇干扰文档进行独立评估，使用相同的 BM25 参数，包含同义改写和领域外负样本。

[独立评估记录](docs/results/holdout.json)显示，16 个可回答问题中有 14 个在前三条结果命中目标文档，4 个缺少依据的问题中有 3 个正确拒答。这些数据与原有 30 条查询的回归集分开统计。

CI 使用 Python 3.11，在 Windows 和 Ubuntu 上运行同样的检查，无须提供方密钥，已禁用外部工作流追踪。

```powershell
python -m flowpilot
python -m pytest -v
python -m ruff check .
python -m ruff format --check .
```

CLI 打印 FlowPilot 启动确认信息。上述检查不需要 API Key；客户端测试隔离环境配置，使用模拟 HTTP 传输，SDK 请求不会到达模型提供方。

<a name="configure-and-run-the-live-example"></a>

## 配置与运行真实模型示例

如需付费的 DeepSeek 虚构数据联调，运行 `python examples/verify_live.py`。在同一工作目录的多次执行中，该脚本总共预留最多六次请求，每次补全限制在 512 Token 内，并打印指标而不输出回复文本。添加 `--invoice` 可执行较短的发票工作流。此配额仅适用于本地验证脚本，其他主动启用的真实模型命令独立计费。

采用可编辑安装时，如果仓库根目录尚无 `.env`，可将 `.env.example` 复制为 `.env`。请在本机填写密钥，不要将文件提交到 Git。已有环境变量（包括空值）优先。未显式指定配置时，会在创建客户端时加载设置。

| 配置项 | 默认值 | 用途 |
| --- | --- | --- |
| `LLM_API_KEY` | 必填 | 所选提供方的密钥 |
| `LLM_BASE_URL` | `https://api.deepseek.com` | OpenAI 兼容服务端点 |
| `LLM_MODEL` | `deepseek-flash` | 当前账户可用的模型 ID |
| `LLM_TIMEOUT` | `30` | 有限的正数超时时间（秒） |

切换提供方时，同时修改端点、模型和密钥。仅向 `api.deepseek.com` 发出的请求包含禁用思考模式的参数。
远程服务端点须使用 HTTPS；HTTP 仅允许 `localhost`、`127.0.0.1` 和 `[::1]`。保留 `/v1` 等 API 路径；显式指定端口时，必须在 1 至 65535 之间。基础 URL 不得包含凭据、查询参数与片段标识。

使用上下文管理器释放 SDK 连接池，即使发生请求失败也能清理资源。也可以显式多次调用 `close()`。如果通过 `client=` 注入 SDK 客户端，则由调用方负责关闭它。

```python
from flowpilot.llm.client import LLMClient

with LLMClient.live() as client:
    response = client.chat([{"role": "user", "content": "Hello"}])
    print(response.content)
```

以下命令会将虚构登录故障发送给已配置的提供方，可能产生费用。只有确实需要真实响应时才运行。

```powershell
python examples/chat.py
```

示例打印模型、回复、可用的输入/输出/总 Token 使用量，以及请求耗时，不会对客户账户执行操作。

<a name="build-and-license"></a>

## 构建与许可证

运行 `python -m build` 在 `dist/` 下生成 wheel 和源码归档。
详见[更新日志](CHANGELOG.md)与 [MIT 许可证](LICENSE)。
