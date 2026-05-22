# Redis Cluster Lifecycle Tool

A CLI tool for managing the full lifecycle of a Redis Cluster — provision, seed data, rolling upgrade, and verify — using Ansible and Docker/Podman.

## Tech Stack

- **Bash** — thin CLI entrypoint (`redis-tool`)
- **Ansible** — all remote execution (install, configure, cluster ops)
- **Python 3** — helper scripts for data seeding and cluster parsing (stdlib only)
- **Docker / Podman** — 6-node local cluster on a fixed subnet
- **Redis 7.x** — cluster mode, 3 masters + 3 replicas, 16384 hash slots

## Prerequisites

- Docker Engine or Podman (Podman preferred — fully open source, Apache 2.0)
- Docker Compose or podman-compose
- Ansible >= 2.14
- Python 3 (on host, for local scripts)

## Bringing Up the Infrastructure

```bash
# With Docker
cd infra && docker compose up -d

# With Podman
cd infra && podman-compose up -d
```

This starts 6 Ubuntu 22.04 containers with SSH and fixed IPs:

| Container    | IP          |
|---|---|
| redis-node-1 | 10.10.0.11 |
| redis-node-2 | 10.10.0.12 |
| redis-node-3 | 10.10.0.13 |
| redis-node-4 | 10.10.0.14 |
| redis-node-5 | 10.10.0.15 |
| redis-node-6 | 10.10.0.16 |

Verify SSH connectivity:
```bash
cd ansible && ansible all -m ping
```

## All Commands

### Provision a Redis cluster

```bash
./redis-tool provision --version 7.0.15 --masters 3 --replicas-per-master 1
```

Installs Redis from source on all 6 nodes, configures cluster mode, forms the cluster, and prints the final topology.

### Seed data

```bash
./redis-tool data seed --keys 1000
```

Inserts 1000 deterministic key-value pairs (`key:0001` → `sha256("key:0001")`), distributed across all masters via hash slots.

### Verify data

```bash
./redis-tool data verify
```

Reads all 1000 keys, recomputes expected SHA256 values, prints `PASS — 1000/1000 keys verified` or `FAIL`.

### Cluster status

```bash
./redis-tool status
```

Prints live topology — role, slots, key count, version, memory, and replication info per node.

### Rolling upgrade

```bash
./redis-tool upgrade --target-version 7.2.6 --strategy rolling
```

Zero-downtime rolling upgrade. See strategy below.

### Full verification

```bash
./redis-tool verify --full
```

Runs 5 independent health checks and prints `[PASS]` or `[FAIL]` for each.

## Rolling Upgrade Strategy

The upgrade runs in two phases to maintain zero slot downtime:

**1. Pre-flight**
- Assert `cluster_state:ok`
- Ping all 6 nodes
- Assert current version ≠ target version (idempotency guard)
- Run data verify as pre-upgrade integrity baseline

**2. Upgrade replicas first (`serial: 1`)**

Each replica is upgraded one at a time:
- Stop Redis
- Install new version from source (reuses `install.yml` with `redis_version=target_version`)
- Start Redis with existing config
- `wait_for port 6379` (timeout 60s)
- Poll `cluster_state:ok` (retries: 40, delay: 3s — max 120s)
- Poll `master_link_status:up` (retries: 20, delay: 3s — max 60s)
- Only moves to next node when both pass

Replicas are safe to upgrade without failover because they hold no master slots.

**3. Upgrade masters (`serial: 1`, with `CLUSTER FAILOVER`)**

Each master is upgraded one at a time:
- Find this master's replica via `cluster nodes`
- Issue `CLUSTER FAILOVER` on the replica — replica becomes new master gracefully (no slot downtime)
- Poll until old master shows `myself,slave` in cluster nodes
- Stop Redis on old master (now a replica)
- Install new version
- Start Redis, rejoin as replica
- Poll `master_link_status:up` and `cluster_state:ok`

`CLUSTER FAILOVER` is graceful — it pauses writes on the old master, syncs the replica fully, then promotes. No keys are lost.

**4. Post-upgrade**
- Assert all 6 nodes on target version
- Run data verify — all 1000 keys must still pass
- Print `UPGRADE COMPLETE`

**Failure behaviour:** Any failed step stops the entire upgrade immediately via `block/rescue`. The cluster is left in its current state — no automatic rollback.

## Full Verify Checks

| # | Check | Pass condition |
|---|---|---|
| 1 | Data integrity | 1000/1000 keys present with correct SHA256 |
| 2 | Version consistency | All 6 nodes report same version |
| 3 | Topology health | 16384 slots covered, every master has ≥1 replica |
| 4 | Cluster state | `cluster_state:ok` |
| 5 | Replication lag | `master_link_status:up` on all replicas |

## Repository Layout

```
redis-cluster-lifecycle-tool/
├── redis-tool                   # CLI entrypoint (Bash)
├── scripts/
│   ├── seed_keys.py             # inserts 1000 deterministic SHA256 key-value pairs
│   ├── verify_keys.py           # verifies all keys against expected SHA256
│   └── parse_cluster_nodes.py  # parses cluster nodes output into JSON
├── ansible/
│   ├── ansible.cfg
│   ├── inventory/hosts.ini      # redis_masters + redis_replicas groups
│   ├── playbooks/
│   │   ├── provision.yml
│   │   ├── data_seed.yml
│   │   ├── data_verify.yml
│   │   ├── status.yml
│   │   ├── upgrade.yml
│   │   └── verify.yml
│   └── roles/redis/             # install / configure / service / cluster_init
├── infra/
│   ├── Containerfile            # Ubuntu 22.04 + SSH + ansible user
│   └── compose.yml              # 6 containers, static IPs 10.10.0.11–16
└── output/                      # terminal output captures
```

## Assumptions and Trade-offs

- **Build from source** — Redis is built from source using `make MALLOC=libc` (not `make -j$(nproc)`) to avoid jemalloc dependency issues inside containers. Slower on first run but ensures exact version.
- **No systemd** — containers don't run systemd. Redis is started with `redis-server --daemonize yes` and stopped with `redis-cli shutdown nosave`. This is intentional for container environments.
- **Inventory groups are static** — `redis_masters` and `redis_replicas` in `hosts.ini` reflect initial topology. After a rolling upgrade using `CLUSTER FAILOVER`, the actual master/replica roles swap. The `verify.yml` and `status.yml` use live `cluster nodes` output (not inventory groups) to determine actual roles.
- **Idempotent install** — `install.yml` checks if the correct version is already installed before building from source. Re-running provision skips the build if the version matches.
- **Single strategy** — only `rolling` is implemented for upgrade. The `--strategy` flag is accepted but currently `rolling` is the only supported value.

## Known Limitations

- **No automatic rollback** — if upgrade fails mid-way, the cluster is left in a mixed-version state. A manual rollback requires re-running provision with the old version on the affected nodes.
- **Containers don't persist across restarts** — Redis is not set to autostart. If containers are restarted, provision must be re-run.
- **Cluster FAILOVER after upgrade** — after a rolling upgrade, original replicas become masters and original masters become replicas. The `hosts.ini` inventory groups no longer reflect actual roles. This is expected behaviour and handled in `verify.yml` via live topology lookup.
- **Sequential install** — Redis builds from source one node at a time by default (Ansible `serial` not set for provision). Can be parallelised by removing `serial` from the role play.
