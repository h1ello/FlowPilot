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

<a name="feishu-inbox"></a>

## 飞书群消息接入

适用于飞书企业自建应用。先按下方说明配置机器人和目标群。每个应用只运行一个监听实例，使用与团队工作台相同的租户、连接器目录和数据目录。飞书对同一应用的多个长连接分发事件，避免其他实例抢走消息。

1. 在飞书开放平台为机器人申请群聊中 @机器人消息的读取权限 `im:message.group_at_msg:readonly`。无需读取所有群消息。
2. 在仓库根目录使用已激活的 `flowpilot` 环境，另开一个终端运行以下命令。将两个路径替换为现有的团队目录和私有配置目录。更新后也要重启工作台，确保加载来源群校验逻辑。

```bash
python -m pip install -e '.[feishu]'
export FLOWPILOT_CONNECTORS_DIR=/path/to/connectors
python -m flowpilot feishu-listen --tenant east --data-dir /path/to/team
```

3. 等待长连接建立，在应用的「事件与回调」中选择长连接接收事件，订阅「接收消息」`im.message.receive_v1`，保存并发布生效。连接成功本身不能证明事件已订阅。
4. 在目标群从提及列表选中机器人，发送「@机器人 如何申请企业发票？」。刷新工单中心，应出现一条带「飞书群」标记的未运行工单。选择模型执行，审核后单独确认发送。回复发到来源群，暂不跟踪会话线程。
5. 用 Ctrl+C 停止监听。更换配置和离线备份前先停止监听。不要在多个租户间共享同一应用。

只接收指定应用、指定群中用户明确提及本机器人的纯文本。去掉机器人提及后限 1 至 500 字符。私聊、图片、空消息和超长消息会忽略。入库沿用工单脱敏规则，切勿发送敏感数据。应用和消息 ID 的摘要随建单原子写入，清理工单后保留去重记录。更换应用或群后，原飞书工单不能投递至新目标。监听不会自动计费或向群发消息。

## 飞书

启用应用机器人与 im:message:send_as_bot 权限，完成应用授权，并将机器人添加到专用测试群。检查已审批的草稿，并在独立的发送确认环节核对会话 ID。仅发送已审批文本，审批本身不会触发外部投递。
详见[飞书消息 API](https://open.feishu.cn/document/server-docs/im-v1/message/create)。

业务账本在发起网络 I/O 前为每次运行预留一次尝试，并向飞书发送 UUID。自动重放已禁用，包括出现超时之后。如果结果为发送中或未知，请先核查群内消息与提供方日志，再决定手动操作。清理流程不删除这些记录。在上一条投递完成协调之前，不要通过新建工单来重试。

<a name="validation-boundary"></a>

## 验证边界

离线测试通过模拟传输检查 HTTP 路径、载荷、记录 ID、授权与存在不确定性的失败情况。暂无可用的外部测试租户。

启用真实数据之前，应验证记录规则拒绝与成功读取两种情况；向专用测试群发送一条已审批的虚构草稿，确认收到消息，并检查重复提交返回 HTTP 409。
