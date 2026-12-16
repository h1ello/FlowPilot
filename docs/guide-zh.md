# FlowPilot 中文使用指南

FlowPilot 是面向客服工单的本地 Agent 工作台。默认使用固定策略和虚构数据，审批默认只写入本地模拟发件箱。配置企业连接器后，审批员可单独确认发送到飞书。

## 启动工作台

从仓库根目录打开已配置 Conda 的 PowerShell。已有 flowpilot 环境时执行以下命令。

```powershell
conda activate flowpilot
python -m pip install -e ".[dev]"
python -m flowpilot serve
```

首次安装可用 `conda env create -f environment.yml` 创建环境，激活后直接启动。
浏览器访问 [本地工作台](http://127.0.0.1:8000)，在运行服务的终端按 Ctrl+C 停止。

## 处理一条工单

1. 在工作概览选择“登录故障”，确认工单中只有虚构信息，点击“创建工单”。
2. 选择“离线演示”，点击“开始执行”。右侧轨迹展示工具参数、文章 KB-101 和模拟故障 INC-42。
3. 核对证据与回复。点击“批准并模拟发送”只会写入本地发件箱。“拒绝”不会产生发件记录。“转人工”会生成模拟升级记录。
4. 要验证恢复能力，可在审批前停止并重新启动服务，刷新页面，在“人工审批”中打开原工单继续处理。审批完成后无法重复提交。
5. 选择“无匹配依据”查看自动转人工状态。此时没有回复草稿，也不会自动创建外部工单。

![工单审批界面](images/review.png)

[查看手机宽度下的审批页面](images/mobile.png)

## 可复现的演示数据

| 工单示例 | 预期观察 |
| --- | --- |
| 30 名员工无法登录系统 | 知识库与服务状态两条依据 |
| 查询订单 ORD-1001 | 已付款，等待交付 |
| 查询订单 ORD-9999 | 无有效记录，转人工 |
| 账号状态 ACC-101 | 已停用，需管理员核实 |
| 如何开票 | 引用 KB-202 |

工作台默认在当前目录的 `.flowpilot/` 下保存数据。演示时可换用独立数据目录，原有记录会保留。

```powershell
python -m flowpilot serve --port 8030 --data-dir .flowpilot/interview
```

## 评估与验证

在“评估中心”点击“运行离线评估”，或在第二个已激活环境的终端执行以下命令。

```powershell
python -m flowpilot eval
python -m flowpilot eval --format markdown
python -m pytest -q
python -m ruff check .
python -m ruff format --check .
```

[查看评估截图](images/evaluation.png) · [查看逐项 JSON 结果](results/offline.json)

草稿生成率用于观察工单结果。离线策略没有模型费用，Token 显示为横线。评估案例中的工具故障和缺少依据如果按预期转人工，也算通过。

## 可选的真实模型

只对虚构数据启用。可编辑安装时，在仓库根目录根据 `.env.example` 填写自己的本地配置，已有环境变量优先。不要提交或展示密钥。使用 wheel 安装时用进程环境变量配置。

工作台选择“真实模型”后需要再次确认费用。每张工单最多 5 轮，单轮最多生成 512 Token。真实模型可能未给出有效引用，此时请人工核实。脚本 `examples/verify_live.py` 的 6 次请求限制只适用于该脚本和相同工作目录，不限制其他命令。

## 排查问题

| 现象 | 处理方法 |
| --- | --- |
| 模块找不到或资源丢失 | 检查 `python -c "import sys; print(sys.executable)"` 并重新安装当前项目 |
| 端口占用 | 使用 `--port 8030` 并访问对应端口 |
| 来源校验失败 | 重启后刷新原页面，确保地址为 127.0.0.1 或 localhost |
| 等待审批的记录消失 | 检查工作目录与 `--data-dir` 是否与原进程一致，CLI 单次演示使用内存 |
| 模型连接失败 | 核对网络、可信证书、模型名称及服务地址，不要关闭 TLS 校验 |
| 进程在运行中被中断 | 新建工单重新运行。当前支持待审批恢复，不自动重放中断的计费请求 |

数据库含业务正文，脱敏规则无法识别所有隐私信息。请勿直接将本地演示端口暴露到公网。使用虚构数据按 [Linux 部署指南](deployment.md) 验证 HTTPS、团队权限和监控。

工作台提交任务后会自动刷新。排队中的任务保存在数据库中。可运行 `python scripts/load_test.py` 复现离线并发测试。Odoo 与飞书仍需测试租户联调，详见[连接器配置](connectors.md)。

## 团队模式

保留原工作区，使用独立目录演示两个租户。请在本机交互终端分别设置至少 12 个字符的不同密码，用户名在整个团队目录内唯一。

```powershell
python -m flowpilot member east amy operator --data-dir .flowpilot/team
python -m flowpilot member east ben reviewer --data-dir .flowpilot/team
python -m flowpilot member west chen reviewer --data-dir .flowpilot/team
python -m flowpilot serve --team --data-dir .flowpilot/team --port 8030
```

使用不同浏览器配置文件访问 http://127.0.0.1:8030。amy 创建并运行工单，ben 可在同一租户审批，chen 看不到该工单。浏览器会缓存 HTTP Basic 凭据。重复执行同一账号的 member 命令可重置密码或修改角色。已存在成员库时，启动服务自动启用认证。

![审批人和模拟回执](images/team-review.png)

## 恢复与保留

重启后首次访问工作区会检查过期任务，也可以在停服后手动执行。下面的命令只针对 east 租户。单机模式省略团队目录和租户参数。

```powershell
python -m flowpilot recover --data-dir .flowpilot/team --tenant east
python -m flowpilot prune --days 30 --data-dir .flowpilot/team --tenant east
```

模型任务过期时间为 15 分钟，模拟投递租约为 60 秒。恢复时只恢复已有审批检查点或重试模拟投递，不自动重放真实模型请求。未过期的任务需要在到期后重新执行恢复。

清理默认只预览数量。确认已备份、停止工作台并核对租户后，才可在清理命令后加 `--apply`。清理会移除超过期限的已结束工单、审批、检查点及评估报告。保留待审核、未确认投递和运行中的记录。模拟接收端只保留用于防重的随机编号。不会清理账号和导出的文件。

## 独立检索评估

执行 `python -X utf8 -m flowpilot holdout`。新增的 8 篇测试文档只在独立评估时与原有 24 篇文档共同建索引。可在[结果明细](results/holdout.json)检查同义改写漏检和无关问题误检。
