# Roadmap: AI infrastructure and operations practice

A working plan for what to build next in this lab, ordered by learning per hour.
Each project is self-contained, produces something you can point at, and closes a
gap that is currently real rather than hypothetical.

Surveyed: 2026-11-21. Keep the "Current state" section honest when it changes.

## How to use this

- Build one project at a time. Check the boxes as they land.
- Every project has a **Done when** line: a test, not a feeling.
- This file tracks *what is missing and why*. The design-level plans live outside
  this repository and remain the source of truth for their own scope:
  - `~/infra-setup/first-infra-path.md` — staged fundamentals (Stages 0–5)
  - `~/infra-setup/training-infra.md` — training platform, milestones 1–6
  - `~/infra-setup/job-lifecycle.md` — implementation runbook for durable job state
  - `~/infra-setup/trail.md` — current runner vs lifecycle traces
  - `~/infra-setup/gpu-job/` — runner, systemd units, lifecycle source

## Current state

### Hosts

| Host        | Address       | Role                                                             | Notes                                                                                          |
| ----------- | ------------- | ---------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| workstation | 192.168.1.8   | Nextcloud, host nginx (TLS), dnsmasq, Tailscale, Docker, GPU box | Ryzen 7 5800X, 60 GB RAM, Radeon VII (gfx906, 16 GB HBM2), 915 GB NVMe (ext4), Ubuntu 26.04    |
| `pve1`    | 192.168.1.67  | Proxmox VE 9.2.2                                                 | LVM, no ZFS pool; guests 100 nginx LXC, 101 docker VM, 102 vaultwarden, 104 pihole, 9100 spare |
| containers  | 192.168.1.101 | qBittorrent, Sonarr, Prowlarr                                    | All images on `:latest`                                                                      |
| proxy       | 192.168.1.103 | nginx LXC reverse proxy                                          |                                                                                                |
| vaultwarden | 192.168.1.102 | Vaultwarden (SQLite)                                             |                                                                                                |
| pihole      | 192.168.1.104 | DNS / DHCP                                                       |                                                                                                |

### What is actually managed as code

| Area                       | State                                                                                                  |
| -------------------------- | ------------------------------------------------------------------------------------------------------ |
| Nextcloud stack            | compose + container config tracked, deployed to `/opt/nextcloud`                                     |
| nginx (host)               | site + upstream snippets tracked                                                                       |
| Firewall / DNS / SSH / APT | config files tracked, copied by hand                                                                   |
| Guests                     | Ansible roles for common, docker, media stack, vaultwarden, pihole, nginx                              |
| Guest firewalls            | Ansible playbook driving the Proxmox API                                                               |
| Terraform                  | Pi-hole LXC only                                                                                       |
| GPU runner                 | live in `~/.local/bin`, source in `~/infra-setup`; repo has only an untracked partial `gpu-job/` |
| Everything else            | hand-built on the hosts, including the Proxmox host itself                                             |

### Gaps, in the order they hurt

1. **No observability.** No Prometheus, Grafana, exporters or alerting on any host.
   You cannot answer "is it healthy" or "was that job slow" without SSH.
2. **No backups.** The README lists protected backups as required; no restic/borg
   is installed, there is no crontab and no timer. The Nextcloud database and
   `/srv/nextcloud-data` share one disk.
3. **No CI or drift detection.** Everything is applied by hand, so the repo and
   the truth diverge silently.
4. **The training platform stops at durable state.** The runner exists but is not
   in version control and has no queue, reconciler, or metrics.
5. **Serving is ad hoc.** `llama.cpp` is built and run through a one-off
   `docker run ... bash -c cmake` container; there is no unit, no healthcheck,
   no pinned digest, no benchmark history.
6. **Images drift.** The media stack runs `:latest`; the 8.7 GB llama/HIP images
   are hand-tagged.
7. **The hypervisor is not reproducible.** Only guest firewalls are managed;
   `pve1` itself, its storage layout and its templates are manual.

### Already further along than the docs suggest

- `postgres:18` and `pgvector/pgvector:pg18` images are already pulled, and
  `training-job:*` images carry content-addressed tags — containerized execution
  and a vector store have been started.
- `gpu-job/lifecycle` has the SQLite state machine, CHECK constraints, migrations
  and tests. That is the hard part of P4 and it works.
- The GPU path is HIP on gfx906, not CUDA. Stage 3.5 of `first-infra-path.md`
  still says `nvidia-smi`; treat that as stale on this hardware.

---

## Tier 1 — the operational floor

### P1. Observability stack

**Why.** Every other project needs a measurement to confirm it worked. This is
also the vocabulary of the job: SLIs, error budgets, burn-rate alerts. Nothing
in the lab currently emits a metric.

**Build** — `/opt/monitoring/compose.yaml` on the workstation, tracked here from
day one (unlike Nextcloud, which was adopted after the fact):

- Prometheus + Grafana, data on a named volume.
- `node_exporter` and `cAdvisor` on the workstation; `node_exporter` on the
  Proxmox host and each guest where it earns its keep.
- `prometheus-pve-exporter` against `pve1` (API token, read-only role).
- GPU metrics from `amd-smi metric --json` (installed; `rocm-smi` is not) via a
  small textfile collector or `rocm-smi-exporter`: edge temperature, VRAM used,
  GFX clock, power, per-process VRAM.
- `blackbox_exporter` probing the real paths: `https://cloud.home.arpa`, the
  Vaultwarden login, Pi-hole DNS resolution, the nginx proxy.
- Grafana alerting or Alertmanager → self-hosted `ntfy` for phone push. Start
  with three alerts only: disk > 90 %, GPU > 95 °C, target down 5 min.

**Done when.** A Grafana dashboard shows host + GPU + service state, you have
received one real alert on a phone, and the dashboard URL is in the README.

**First step.** `node_exporter` + Prometheus in one compose file, confirm a
target reports `up`, then add the GPU collector.

### P2. Backups with a restore drill

**Why.** The README already says these are required. An untested backup is not a
backup, and "how do you restore" is the first question anyone asks.

**Build.**

- `restic` → local external disk **and** one off-site target (B2 or rclone
  remote). Repository password in Vaultwarden plus one offline copy.
- `restic-backup.service` + `.timer`, then a weekly
  `restic-check.service` running `check --read-data-subset=5%`.
- Scope exactly the README list: `/opt/nextcloud/.env`, the container
  `config/`, `/srv/nextcloud-data`, a **logical MariaDB dump** taken with
  `mariadb-dump` inside the container, `/etc/ssl/private`, SSH host keys,
  Tailscale state, `/etc/pve`, and the Ansible vault key.
- Proxmox guests: `vzdump` to a second datastore, then a `qmrestore` test.
- Exclude Docker layers and `node_modules`; record the retention policy in the
  runbook.

**Done when.** You have restored Nextcloud into a throwaway LXC, logged into it,
opened a file, and written the elapsed time down as your RTO.

**First step.** `restic init`, back up one directory, restore it to `/tmp`, and
only then automate it.

### P3. CI, linting, and nightly drift detection

**Why.** Right now a bad playbook is found by running it against production.
Drift detection is the difference between "I wrote automation" and "I know the
automation still matches reality".

**Build.**

- `.pre-commit-config.yaml` (`pre-commit` is already installed): yamllint,
  ansible-lint, `terraform fmt`, `shellcheck`, `gitleaks`.
- CI on push (GitHub Actions, or a self-hosted Gitea/Forgejo container if you
  want the extra service): lint + `ansible-playbook --syntax-check` +
  `terraform fmt -check -recursive` + `terraform validate`.
- Nightly on the workstation: run each playbook with `--check --diff`, post a
  non-empty diff to `ntfy`. That is drift detection, not CI theatre.
- Renovate (or a `watchtower` alternative) for the `:latest` media stack, plus
  digest pinning so "what is running" is answerable from git.

**Done when.** A deliberately hand-edited host file shows up in the next morning
drift report, and a broken YAML file cannot be pushed.

**First step.** Add the pre-commit config, fix the first ten ansible-lint
findings, commit.

---

## Tier 2 — AI infrastructure on the Radeon VII

### P4. Finish `gpu-job` into a scheduler

**Why.** You already wrote the difficult part: a SQLite lifecycle with optimistic
versioning, legal transition sets and migrations. The remaining work is the
control loop — queue, claim, reconcile — which is the Kubernetes controller
pattern and Slurm semantics in a few hundred lines.

**Build.**

- **Put it in the repo.** Copy `~/infra-setup/gpu-job/{runner,systemd,lifecycle}`
  into `gpu-job/` here, delete the stale partial copy, and pick one home. The
  last commit touching it was `chore: remove deprecated gpu-job`; that state has
  to resolve.
- **Reconciler.** A daemon that compares recorded state with `systemctl show` and
  `boot_id`, then advances `queued → preparing → running → terminal`. Reboot
  mid-run must produce `interrupted`, not a stuck `running`.
- **Queue** (milestone 3). FIFO, atomic claim, lease/heartbeat, preparation kept
  off the GPU, bounded retry recorded via `retry_of`.
- **Metrics** for P1: queue depth, preparation time, run duration, failure count,
  per-job GPU seconds.
- **Tests** for the reconciler, not just the store.

**Done when.** Submit three jobs, `systemctl reboot` during the second, and every
job has an explainable terminal state with no duplicate execution and intact
artifacts.

**First step.** `git add gpu-job/`, diff it against `~/infra-setup`, keep the
newer side.

### P5. A declarative model server

**Why.** `angry_volhard` runs `docker run ... bash -c "cmake --build ..."` — build,
runtime and serving in one unpinned container. Splitting it teaches image
lifecycle, VRAM budgeting, and health/restart semantics, and gives P1 something
worth graphing.

**Build.**

- Multi-stage `Dockerfile`: HIP build for gfx906 → slim runtime, tagged by
  digest, not by feel.
- `llama-server` under a systemd unit (or compose): `Restart=on-failure`,
  `MemoryMax=`, explicit `-ngl`, `-c`, `--parallel`, `--cont-batching`, and an
  OpenAI-compatible endpoint.
- nginx server block in front, reachable only over Tailscale.
- A written VRAM budget: weights + KV cache × context × parallel ≤ 16 GB, with
  the headroom left for the desktop session.
- `benchmarks/` in this repo: `llama-bench` matrix recorded with date, git
  commit, ROCm version and image digest. This is the performance regression
  suite; the `inference-optimisation` skill defines a suitable ledger format.

**Done when.** A completion works from another device over Tailscale, the service
survives reboot and OOM, and a benchmark table is committed.

**First step.** Split the Dockerfile, pin the runtime by digest, replace
`angry_volhard` with a unit.

### P6. A GPU pipeline you actually use

**Why.** Makes the GPU a workload with real metrics instead of a benchmark toy,
and teaches prefill/decode economics that no amount of reading covers.

**Build.**

- Embeddings on the Radeon → `pgvector` (images already pulled) or Qdrant.
- Ingest your own documents: Nextcloud files, PDFs, notes. Explicit chunking and
  an evaluation set of 30 questions with known answers.
- `llama-server` for generation, Open WebUI or a small UI in front.
- Feed token counts, prefill latency and cache hit rate into P1.

**Done when.** You answer a question from your own documents without opening a
shell, and the token/latency graphs exist in Grafana.

**First step.** Finish the already-pulled `pgvector` container into a compose
service and embed 100 chunks.

---

## Tier 3 — only if you want the platform / hypervisor route

### P7. k3s + AMD GPU device plugin

Proxmox VM (9100 is spare) → k3s → AMD device plugin → `llama-server` Deployment
requesting `amd.com/gpu: 1`, a batch CronJob, then resource-aware scheduling.

Warnings: gfx906 is end-of-life for newer ROCm releases, so vLLM and most modern
CUDA-shaped tooling is out — HIP `llama.cpp` is the realistic path. Do P4 and P5
first or this becomes yak-shaving, and wire the host first (`first-infra-path.md`
already flags Ethernet before Kubernetes).

### P8. The whole estate as code

- Host baseline role for `pve1`: apt, sysctl, `smartd`, `pve-exporter`, storage.
- Packer/cloud-init templates so a guest is an image, not a pet.
- Terraform for all guests, not just the Pi-hole LXC; Ansible stays configuration.
- Decide on ZFS explicitly (no pools exist today) and document the choice.

**Done when.** A new guest is created, configured and destroyed from the repo
without an SSH session.

---

## Operational hygiene (free, and it compounds)

- `docs/adr/` — one short decision record per non-obvious choice (why LVM, why
  host nginx, why SQLite, why gfx906).
- `docs/runbooks/` — per service: symptoms, checks, escalation, rollback.
- Postmortem after every incident, including small ones. The SSH host key for
  `192.168.1.101` no longer matches `known_hosts`; either you rebuilt it (write
  it down) or it deserves an explanation.
- Game days: kill the docker VM, fill the disk, revoke a TLS cert, restore from
  backup — and check that P1 alerted on each.
- TLS/DNS automation: replace hand-rolled `openssl` with `step-ca` or Caddy
  internal CA, wildcard `*.home.arpa`, and a cert-expiry alert.
- Secrets: keep Ansible Vault, but move the vault password to a systemd credential
  or age key, and consider SOPS+age so secrets can live in git safely.
- Tailscale ACLs and tags per service instead of one flat trust domain.

## Suggested order

| # | Project              | Effort                | Unblocks                      |
| - | -------------------- | --------------------- | ----------------------------- |
| 1 | P1 Observability     | 1 weekend             | P4 metrics, game days         |
| 2 | P2 Backups + restore | 1 weekend             | confidence to change anything |
| 3 | P3 CI + drift        | 1 evening + 1 evening | safe Ansible work             |
| 4 | P4 Scheduler         | 2–3 weekends         | P7 scheduling story           |
| 5 | P5 Model server      | 1–2 weekends         | P6                            |
| 6 | P6 RAG pipeline      | 2 weekends            | a real workload               |
| 7 | P7 k3s               | 2–3 weekends         | platform roles                |
| 8 | P8 Estate as code    | ongoing               | reprovisioning                |

If only three happen: **P1, P2, P5**.

## Parking lot

Deliberately not scheduled, with the reason:

- Multi-node k8s — one GPU; nothing to schedule across.
- vLLM / TGI — gfx906 is unsupported; revisit if hardware changes.
- MLflow / experiment tracking — only meaningful once P4 produces artifacts.
- Proxmox HA cluster — single node, no quorum.
- Kubernetes for Nextcloud — a compose file is the correct tool here.
