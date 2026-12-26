## FlowPilot v0.3.0-rc.1

此预发布版本包含工单工作台、人工审批、本地 MCP 工具、LangGraph 检查点、固定评估样例以及团队工作区。

- 运行 `python -m flowpilot holdout --mode all`，比较 BM25、本地 SVD 向量与混合排名融合。三种策略在小规模留出集上的成绩相同。
- 查看 Odoo 19 销售订单状态和 CRM 阶段；经单独确认后，将已审批草稿发送至显式配置的飞书群。
- 持久化运行队列，实施背压，并使用 Prometheus 监控 Worker。
- 在单台 Linux 主机上，通过 Caddy 部署两个应用进程并自动配置 TLS。

在 Python 3.11 的 Conda 环境中安装附带的 wheel 包。运行 `python -m flowpilot serve` 并访问 http://127.0.0.1:8000，体验离线演示。升级前备份已有工作区。

<a name="validation-limits"></a>

### 验证范围与局限

连接器测试使用模拟响应，没有可用的真实 Odoo 或飞书租户。记录的负载测试使用本地离线任务。公网 DNS、真实证书、主机容量和真实业务投递都需要在预发布环境中进行检查。共享 SQLite 数据卷使此配置仅限单主机。

[部署指南](https://github.com/h1ello/FlowPilot/blob/v0.3.0-rc.1/docs/deployment.md)
· [业务连接器](https://github.com/h1ello/FlowPilot/blob/v0.3.0-rc.1/docs/connectors.md)
· [负载示例](https://github.com/h1ello/FlowPilot/blob/v0.3.0-rc.1/docs/results/load.json)
