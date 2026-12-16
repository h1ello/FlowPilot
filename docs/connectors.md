# Enterprise connections

No connector is enabled by default. Start a team workspace and use a
dedicated test tenant. Set `FLOWPILOT_CONNECTORS_DIR` to a private directory
outside the repository. Only the server process needs read access. For tenant
`east`, provision `east.json` there. Omit the section for an unused service.

```json
{
  "github": {"repository": "h1ello/FlowPilot"},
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

## Application page and GitHub

The reviewer menu **应用接入** distinguishes configured services from
the result of the last manual check. Configuration changes do not reset
history. Verify again after rotating credentials. An Odoo check reads only
the ID field with an impossible ID on both models. A Feishu check requests
a tenant token without sending a message or testing group permissions.

Choose **读取仓库动态** to call the [GitHub Issues API](https://docs.github.com/en/rest/issues/issues)
for the latest 15 updated issues and PRs, including closed items. The only
remote destination is api.github.com. No GitHub token is used. The public
API can throttle requests. Titles are untrusted content. Inspect the source
before importing. Only the first 350 title characters, repository, type
and number enter the ticket. No body, comments or author details are stored.
An import rechecks the title and repository. Repeat imports open the first
ticket until retention removes it. No automatic agent run or GitHub write
occurs. The workflow still uses the existing support knowledge base.

Checks, imports, lookups and send attempts log the actor, action, service,
time and result in each tenant database. Errors never include raw provider
responses in the activity table. The UI shows the latest 30 events. Applied
retention deletes older events at the same cutoff as evaluations. This local
log is not a tamper-proof compliance archive.

## Odoo ERP and CRM

Use an Odoo 19 account with external JSON-2 access and narrowly scoped record
rules. The Odoo database and credentials must correspond to the FlowPilot
tenant. Each lookup uses one [search_read request](https://www.odoo.com/documentation/19.0/developer/reference/external_api.html).
A reviewer opens a ticket containing `SO-15` or `CRM-15` and clicks the lookup
button. These are internal numeric database IDs for sale.order and crm.lead,
not order display numbers. Only order state or CRM stage is displayed. Access
control inside the provider still depends on the service account's record rules.
Results do not enter the model context. The autonomous tools use fixtures.

## Feishu

Enable the app's bot and the im:message:send_as_bot permission, authorize
the app and add the bot to the dedicated test group. Review the approved
draft and verify the chat ID in the separate send confirmation. Only the
approved text is sent. Approval itself never triggers external delivery.
See the [message API](https://open.feishu.cn/document/server-docs/im-v1/message/create).

The ledger reserves one attempt per run before network I/O. It sends a UUID
to Feishu. Automatic replays are disabled, including after a timeout.
For a sending or unknown result, inspect the group and provider logs before
taking manual action. These records are excluded from pruning. Do not retry
by creating a new ticket until the previous delivery is reconciled.

## Validation boundary

The offline suite checks HTTP paths, payloads, record IDs, authorization and
ambiguous failures with mock transports. No external test tenant was available.
Before enabling real data, validate both record-rule denial and successful
reads, send one approved synthetic draft to a dedicated test group, verify
its receipt, and confirm a repeated submission returns HTTP 409.
