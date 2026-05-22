# Redis Cluster Lifecycle Tool

A CLI tool for managing the full lifecycle of a Redis Cluster — provision, seed data, upgrade, verify — using Ansible and Docker.

## Tech Stack

- **Bash** — thin CLI entrypoint (`redis-tool`)
- **Ansible** — all remote execution (install, configure, cluster ops)
- **Python 3** — helper scripts for data seeding and cluster parsing (stdlib only)
- **Docker Compose** — 6-node local cluster on a fixed subnet
- **Redis 7.x** — cluster mode, 3 masters + 3 replicas, 16384 hash slots

## Prerequisites

- Docker + Docker Compose (or Podman)
- Ansible >= 2.14
- Python 3 (local, for scripts)

## Repository Layout

```
redis-cluster-lifecycle-tool/
├── redis-tool                   # CLI entrypoint
├── scripts/
│   ├── seed_keys.py             # inserts 1000 deterministic key-value pairs
│   ├── verify_keys.py           # verifies all 1000 keys against expected SHA256
│   └── parse_cluster_nodes.py  # parses redis-cli cluster nodes into JSON
├── ansible/
│   ├── ansible.cfg
│   ├── inventory/hosts.ini      # 6 nodes: redis_masters + redis_replicas
│   ├── playbooks/
│   │   ├── provision.yml        # install Redis, configure cluster mode, form cluster
│   │   ├── data_seed.yml        # seed 1000 keys
│   │   ├── data_verify.yml      # verify 1000 keys
│   │   ├── status.yml           # print cluster topology table
│   │   ├── upgrade.yml          # rolling upgrade with zero downtime
│   │   └── verify.yml           # 5-check full verification
│   └── roles/redis/             # install / configure / service / cluster_init tasks
├── infra/
│   ├── Containerfile            # Ubuntu 22.04 + SSH + ansible user
│   └── compose.yml              # 6 containers, static IPs 10.10.0.11–16
└── output/                      # terminal output captures and phase logs
```

## Quick Start

### 1. Start containers

```bash
cd infra && docker compose up -d && cd ..
```

### 2. Verify SSH connectivity

```bash
cd ansible && ansible all -m ping && cd ..
```

### 3. Provision cluster (Redis 7.0.15)

```bash
./redis-tool provision --version 7.0.15 --masters 3 --replicas-per-master 1
```

### 4. Seed data

```bash
./redis-tool data seed --keys 1000
```

### 5. Verify data

```bash
./redis-tool data verify
```

### 6. Check status

```bash
./redis-tool status
```

### 7. Rolling upgrade to 7.2.6

```bash
./redis-tool upgrade --target-version 7.2.6 --strategy rolling
```

### 8. Full verification

```bash
./redis-tool verify --full
```

## All Commands

| Command | What it does |
|---|---|
| `./redis-tool provision --version X` | Install Redis, configure cluster mode, form 6-node cluster |
| `./redis-tool data seed --keys N` | Insert N deterministic SHA256 key-value pairs |
| `./redis-tool data verify` | Verify all keys match expected SHA256 values |
| `./redis-tool status` | Print live cluster topology — role, slots, version, memory, link |
| `./redis-tool upgrade --target-version X --strategy rolling` | Zero-downtime rolling upgrade |
| `./redis-tool verify --full` | Run 5 independent health checks, print [PASS]/[FAIL] per check |

## Architecture

```
redis-tool (Bash)
    └── ansible-playbook (via run_playbook helper)
            └── Ansible playbooks
                    └── Python scripts (seed_keys.py, verify_keys.py, parse_cluster_nodes.py)
```

- `redis-tool` only handles argument parsing, prereq checks, and playbook invocation
- All Redis operations, SSH, and remote logic live in Ansible playbooks
- Python scripts handle tasks where Bash parsing is impractical (SHA256, JSON topology)

## Cluster Topology

```
10.10.0.11  redis-node-1   master / replica (changes after upgrade)
10.10.0.12  redis-node-2   master / replica
10.10.0.13  redis-node-3   master / replica
10.10.0.14  redis-node-4   replica / master
10.10.0.15  redis-node-5   replica / master
10.10.0.16  redis-node-6   replica / master
```

Subnet: `10.10.0.0/24` — static IPs, no DHCP.

## Rolling Upgrade Strategy

1. **Pre-flight** — assert `cluster_state:ok`, ping all 6 nodes, verify data integrity
2. **Upgrade replicas first** (`serial: 1`) — stop, install, start, wait for sync
3. **Upgrade masters** (`serial: 1`) — `CLUSTER FAILOVER` on replica first (zero slot downtime), then stop/upgrade/restart old master
4. **Post-upgrade** — assert all nodes on target version, re-verify data integrity

## Full Verify Checks

| # | Check | Pass condition |
|---|---|---|
| 1 | Data integrity | 1000/1000 keys present with correct SHA256 |
| 2 | Version consistency | All 6 nodes report same version |
| 3 | Topology health | 16384 slots covered, every master has ≥1 replica |
| 4 | Cluster state | `cluster_state:ok` |
| 5 | Replication lag | `master_link_status:up` on all replicas |
