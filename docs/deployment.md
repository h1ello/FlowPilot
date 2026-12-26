# Linux staging runbook

Use a dedicated Linux host with Docker Engine and Docker Compose v2, a local
disk, and a DNS name you control. This is a single-host release candidate.
There is no automatic host failover. Begin with synthetic tickets.

## Preflight

Keep SSH keys outside the checkout. Configure a local SSH alias with the
provider's username, port, HostName and IdentityFile. Verify the server
fingerprint through the provider console before accepting a new host key.
On the server, inspect `ss -ltn`, `df -h`, `docker compose version` and DNS.
Check A and AAAA records. Stop if another service owns TCP 80 or 443.
Do not replace an existing proxy. Allow SSH only from trusted addresses.
Expose only TCP 80 and 443 for web traffic. Keep 8000, 8001 and 9090 private.

## First install

Check out the release tag. From the repository root, replace the example DNS
name and use a dedicated, initially empty directory on the server. Keep the
two exported variables for subsequent Compose commands. Never regenerate the
shared CSRF key during an ordinary upgrade.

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

Wait for Caddy to obtain a certificate. The unauthenticated response should
be 401. A request for /metrics should return 404. Open the HTTPS URL and
log in. Create an offline invoice ticket as operator. Review it from a
separate browser profile. Verify a single receipt. Only enable
[connectors](connectors.md) after testing tenant permissions. Place the
tenant files under the private connectors directory, readable by UID 10001.
The Compose stack ships without provider keys. Leave live mode disabled
operationally unless a separate secret and cost policy have been approved.

## Operations

Both application processes share the edge network namespace, one data
volume and a CSRF key. Caddy checks readiness and balances requests.
Each process allows 128 in-flight HTTP requests and two queue workers.
Each tenant can have 128 waiting jobs. Public runs always return 202 on
acceptance. Authenticated requests use Basic over TLS. Each process limits
failed or outstanding authorization attempts per address to 12 per minute.
Use an upstream identity provider and additional traffic controls before
handling sensitive production data.

Inspect alerts with the following command from the deploy directory.

```sh
docker compose exec primary python -c 'import httpx; print(httpx.get("http://127.0.0.1:9090/api/v1/alerts").json())'
```

Prometheus retains 14 days locally. Connect an Alertmanager separately for
paging. Watch availability, worker failures, sustained HTTP errors, latency
and queue depth. Both processes report the same database backlog, so use
max across instances. For saturation, check disk, SQLite locks and upstream
latency before increasing worker counts. The two workers per process limit
parallel graph jobs, including MCP subprocesses. No multi-host writes or
network filesystems are supported. Load test the target workload before
setting an SLO. Move the ledger and checkpoints to shared transactional
storage before scaling across machines.

## Backup and rollback

Drain the queue, stop ingress and both apps, and snapshot the data volume
as a unit. Preserve members.db, tenant databases, SQLite sidecars and the
private directory in separate encrypted backups. Protect the certificate
volume. Test restores on an isolated host. Record image digests and the
previous tag before upgrades. Recreate the whole stack together after an
edge change because containers share its network namespace. Use
`docker compose down` without volume deletion, rebuild the selected tag,
then run `docker compose up -d --no-build`. For rollback restore the
matching snapshot and prior images before admitting traffic. Check for
unresolved Feishu sends before replaying any external action.


### Single-workspace offline restore drill

The following commands create **one** workspace's SQLite snapshot. Drain the
queue and stop every application process, worker and admin writer first;
`--offline` confirms that prerequisite, not an automatic lock or service stop.
The command rejects queued/running jobs, incomplete simulated dispatch and
unresolved Feishu acknowledgements. For team mode, specify `--tenant east`
with the team data root. The snapshot deliberately excludes `members.db`,
connector secrets, private CSRF keys, certificates and other tenants. Use the
full encrypted volume backup above for disaster recovery of an entire team.

```sh
python -m flowpilot backup --data-dir .flowpilot --offline --destination /private/east-snapshot
python -m flowpilot verify-backup --snapshot /private/east-snapshot
python -m flowpilot restore-backup --snapshot /private/east-snapshot --destination /private/isolated-restore
```

Choose existing private parent directories on a local disk and fresh destination
names. These commands never overwrite existing directories. The snapshot
contains ticket data in plaintext, so keep it outside the repository, restrict
access and encrypt it separately; SHA-256 detects accidental corruption, not
malicious modification. Only restore snapshots you trust. The snapshot includes
committed SQLite data (including WAL pages), checks the databases and records
file hashes. Restore copies only the allowlisted databases, checks the copied
hashes and does not start workers or call providers.

To exercise a **synthetic** restored workspace, keep connectors and provider
credentials disabled and start `python -m flowpilot serve --data-dir
/private/isolated-restore --port 8002`. Inspect completed and pending tickets,
review a pending draft, and verify an already delivered run cannot be reviewed
again. This is a single-workspace, offline drill, not live backup consistency,
whole-team restore, encryption, failover or real Feishu replay assurance. Never
start a copy of production ticket data in the unauthenticated demo mode.
