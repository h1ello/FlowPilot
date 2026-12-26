# FlowPilot 开发路线图

<a name="010--local-support-workbench"></a>

## 0.1.0 · 本地客服工作台

| 阶段 | 已实现内容 | 复现方式 |
| --- | --- | --- |
| #003 提供方接入 | 有请求次数上限的 DeepSeek 虚构数据联调与使用量元数据 | [已记录结果](results/live.json) |
| #004 工作流可靠性 | SQLite 审批检查点、事务保护与模拟发件箱 | `tests/test_store.py` |
| #005 检索 | 24 篇 Markdown 文章，双语 BM25 与引用校验 | `tests/test_ranking.py` |
| #006 MCP | 本地状态、文章及工单范围内的记录查询，经审批转人工 | `tests/test_business.py` |
| #007 工作台 | 本地中文界面、CLI、审批历史与轨迹查看 | `python -m flowpilot serve` |
| #008 评估 | 34 个工作流及 30 条检索查询 | `python -m flowpilot eval` |
| #009 质量 | Windows 与 Ubuntu 离线 CI、Ruff 及发行包审计 | `python -m pytest -q` |
| #010 打包 | wheel、源码归档、MIT 许可证及演示资料 | [中文指南](guide-zh.md) |

[系统架构](architecture.md)说明手写 Agent 循环、LangGraph 与 SDK 如何共享工具接口。[面试演示](interview-zh.md)展示一次审批及一个失败案例。

<a name="020--reliability-and-team-review"></a>

## 0.2.0 · 可靠性与团队审批

| 阶段 | 已实现内容 | 复现方式 |
| --- | --- | --- |
| #011 独立检索测试 | 8 篇新文章、24 篇干扰文档、20 条标注查询 | [排序结果](results/holdout.json) |
| #012 团队工作区 | 独立租户数据库、本地认证、仅审批员可决定及身份记录 | [团队演示](guide-zh.md#团队模式) |
| #013 数据保留 | 按工作区与时间截止点清理、预览、检查点删除及回执最小化保留 | `tests/test_retention.py` |
| #013 恢复 | 持久化租约、拒绝过期 Worker、模拟投递去重 | `tests/test_delivery.py` |

<a name="030-rc1--enterprise-staging"></a>

## 0.3.0-rc.1 · 企业预发布环境

| 阶段 | 已实现内容 | 复现方式 |
| --- | --- | --- |
| 检索 | 本地 SVD 向量、BM25 与混合排名融合 | [对比结果](results/comparison.json) |
| 连接器 | Odoo 19 销售及 CRM 只读查询、经确认的飞书投递 | [模拟接口约定与租户配置](connectors.md) |
| 并发 | 持久化队列、Worker 领取任务、饱和限制 | [离线负载示例](results/load.json) |
| 运维 | 双进程、Caddy、Prometheus、告警规则 | [预发布环境部署手册](deployment.md) |

待完成的验收工作包括真实测试租户、目标主机 DNS 和 TLS、恢复演练、值班告警路由及具体业务负载容量测试。宣称检索质量提升前，需要在更大的盲测集上对比检索器。

<a name="unreleased--recovery-drill"></a>

## 未发布 · 恢复演练

| 阶段 | 已实现内容 | 复现方式 |
| --- | --- | --- |
| 离线快照 | 单工作区数据库备份、清单验证、隔离恢复 | `tests/test_snapshot.py` |

整个团队在目标主机上的备份与恢复仍待完成。
