# 企业业务连接器

默认不启用任何连接器。启动团队工作区并使用专用测试租户。将 `FLOWPILOT_CONNECTORS_DIR` 设置为仓库外部的私有目录，仅服务端进程需要读取权限。例如租户 `east`，在该目录配置 `east.json`。未使用的服务可省略对应配置段。

```json
{
  "odoo": {
    "origin": "https://odoo.example.com",
    "database": "example",
    "key": "REPLACE_LOCALLY"
  },
  "feishu": {
    "app_id": "cli_example",
    "secret": "REPLACE_LOCALLY",
    "chat_id": "oc_example",
    "label": "Test group"
  }
}
```

## Odoo ERP 和 CRM

使用具备外部 JSON-2 接口访问权限以及最小范围记录规则的 Odoo 19 账户。Odoo 数据库和凭据必须对应 FlowPilot 租户。每次查询发起一次 [search_read 请求](https://www.odoo.com/documentation/19.0/developer/reference/external_api.html)。

审批员打开包含 `SO-15` 或 `CRM-15` 的工单并点击查询按钮。这些是 sale.order 和 crm.lead 的内部数据库数值 ID，而非订单展示编号。仅展示订单状态或 CRM 阶段。提供方内部的访问控制仍取决于服务账户的记录规则。查询结果不会进入模型上下文；自主工具使用固定测试数据。

<a name="feishu"></a>

## 飞书

启用应用机器人与 im:message:send_as_bot 权限，完成应用授权，并将机器人添加到专用测试群。检查已审批的草稿，并在独立的发送确认环节核对会话 ID。仅发送已审批文本，审批本身不会触发外部投递。
详见[飞书消息 API](https://open.feishu.cn/document/server-docs/im-v1/message/create)。

业务账本在发起网络 I/O 前为每次运行预留一次尝试，并向飞书发送 UUID。自动重放已禁用，包括出现超时之后。如果结果为发送中或未知，请先核查群内消息与提供方日志，再决定手动操作。清理流程不删除这些记录。在上一条投递完成协调之前，不要通过新建工单来重试。

<a name="validation-boundary"></a>

## 验证边界

离线测试通过模拟传输检查 HTTP 路径、载荷、记录 ID、授权与存在不确定性的失败情况。暂无可用的外部测试租户。

启用真实数据之前，应验证记录规则拒绝与成功读取两种情况；向专用测试群发送一条已审批的虚构草稿，确认收到消息，并检查重复提交返回 HTTP 409。
