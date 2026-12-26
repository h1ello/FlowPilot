# Linux 预发布环境部署手册

使用专用 Linux 主机，安装 Docker Engine 及 Docker Compose v2，配备本地磁盘，并使用你能够控制的 DNS 域名。本方案为单主机发布候选版本，不提供自动主机故障转移。请从虚构工单开始测试。

<a name="preflight"></a>

## 部署前检查

将 SSH 密钥放在项目目录之外。根据服务商提供的用户名、端口、HostName 和 IdentityFile 配置本地 SSH 别名。接受新的主机密钥前，须通过服务商控制台核实服务器指纹。

在服务器上检查 `ss -ltn`、`df -h`、`docker compose version` 及 DNS，核对 A 和 AAAA 记录。如有其他服务占用 TCP 80 或 443，应停止部署，不替换已有代理。仅允许受信任地址进行 SSH 访问。Web 流量只开放 TCP 80 和 443，8000、8001 和 9090 保持私有。

<a name="first-install"></a>

## 首次安装

检出发布标签。从仓库根目录开始，在服务器上替换示例域名，并使用专用且初始为空的目录。保留下面两个导出的变量以供后续 Compose 命令使用。常规升级时，切勿重新生成共享 CSRF 密钥。

```sh
export FLOWPILOT_PUBLIC_HOST=work.example.org
export FLOWPILOT_PRIVATE=/etc/flowpilot-private
sudo install -d -m 0700 -o 10001 -g 10001 "$FLOWPILOT_PRIVATE" "$FLOWPILOT_PRIVATE/connectors"
sudo sh -c 'umask 077; set -Ce; openssl rand -hex 32 > "$1/csrf"; chown 10001:10001 "$1/csrf"' sh "$FLOWPILOT_PRIVATE"
cd deploy
docker compose config --quiet
docker compose build primary
docker compose run --rm primary member east reviewer reviewer --data-dir /data
docker compose run --rm primary member east operator operator --data-dir /data
docker compose up -d --no-build
docker compose ps
curl -sS -o /dev/null -w '%{http_code}\\n' "https://$FLOWPILOT_PUBLIC_HOST/"
```

等待 Caddy 获取证书。未认证请求应返回 401；访问 /metrics 应返回 404。打开 HTTPS URL 并登录，使用操作员身份创建一条离线发票工单，再通过独立浏览器配置文件审批，核实只有一份回执。

仅在验证租户权限后才启用[连接器](connectors.md)。租户文件放在私有连接器目录下，须允许 UID 10001 读取。Compose 部署方案不包含模型提供方密钥。除非已审批独立的密钥和费用策略，否则保持真实模型模式在运维层面禁用。

<a name="operations"></a>

## 运维

两个应用进程共享边缘服务的网络命名空间、同一个数据卷及同一个 CSRF 密钥。Caddy 检查就绪状态并进行请求负载均衡。

每个进程最多允许 128 个进行中的 HTTP 请求及两个队列 Worker。每个租户最多可有 128 个等待执行的任务。公网运行任务受理后始终返回 202。认证请求使用 TLS 上的 Basic 认证。每个进程对每个地址的认证失败或未完成认证尝试限制为每分钟 12 次。在处理敏感的生产数据之前，应使用上游身份提供方和更多流量控制措施。

从 deploy 目录运行以下命令查看告警。

```sh
docker compose exec primary python -c 'import httpx; print(httpx.get("http://127.0.0.1:9090/api/v1/alerts").json())'
```

Prometheus 本地保留 14 天的数据。告警通知需另外连接 Alertmanager。监控可用性、Worker 失败、持续性 HTTP 错误、延迟及队列深度。两进程报告同一个数据库积压值，因此跨实例使用最大值。

出现饱和时，先检查磁盘、SQLite 锁以及上游延迟，再考虑增加 Worker 数量。每个进程的两个 Worker 限制并行工作流任务数，包括 MCP 子进程。不支持跨主机写入或网络文件系统。制定 SLO 前需对目标负载进行压力测试。跨机器扩展前须将业务账本和检查点迁移到共享事务存储。

<a name="backup-and-rollback"></a>

## 备份与回滚

清空待处理队列，停止入口流量及两个应用进程，对数据卷进行整体快照。将 members.db、租户数据库、SQLite 附属文件和私有目录分别保存在加密备份中。保护证书卷，并在隔离主机上测试恢复。升级前记录镜像摘要和上一版本标签。

边缘服务发生变化后，应一起重建整个部署环境，因为容器共享其网络命名空间。执行 `docker compose down`（不要删除数据卷），重新构建所选标签，再运行 `docker compose up -d --no-build`。回滚时，在放行流量前恢复匹配的快照和旧镜像。重放任何外部操作前，核对飞书是否有未解决的投递记录。

<a name="single-workspace-offline-restore-drill"></a>

### 单工作区离线恢复演练

以下命令为**一个**工作区创建 SQLite 快照。先清空队列并停止所有应用进程、Worker 和管理端写入者；`--offline` 只是确认已满足该条件，不会自动加锁或停止服务。

命令会拒绝存在排队或运行中的任务、未完成模拟投递以及飞书回执未解决的工作区。团队模式需通过团队数据根目录及 `--tenant east` 指定租户。快照有意排除 `members.db`、连接器密钥、私有 CSRF 密钥、证书和其他租户数据。整个团队的灾难恢复使用上文的完整加密数据卷备份。

```sh
python -m flowpilot backup --data-dir .flowpilot --offline --destination /private/east-snapshot
python -m flowpilot verify-backup --snapshot /private/east-snapshot
python -m flowpilot restore-backup --snapshot /private/east-snapshot --destination /private/isolated-restore
```

选择本地磁盘上已存在的私有父目录和全新的目标目录名称。这些命令不会覆盖已有目录。快照中以明文保存工单数据，请放在仓库之外、限制访问权限并单独加密；SHA-256 可检测意外损坏，但无法防止恶意篡改。仅恢复可信快照。快照包含已提交的 SQLite 数据（包括 WAL 页），同时检查数据库并记录文件哈希。恢复只复制白名单内的数据库，校验复制后的哈希，不启动 Worker 或调用任何提供方。

演练恢复后的**虚构数据**工作区时，保持连接器及提供方凭据禁用，并运行 `python -m flowpilot serve --data-dir /private/isolated-restore --port 8002`。查看已完成和待审批的工单，审核一份待审批草稿，并验证已经投递的运行不能再次审批。

这仅为单工作区离线演练，并不保证在线备份一致性、整团队恢复、加密、故障转移或真实飞书投递重放的可靠性。切勿在未认证的演示模式中启动生产工单数据的副本。
