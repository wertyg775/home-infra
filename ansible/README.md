# Ansible config

This README contains documentation on VMs set up for my homelab.

## Configured VMs

| Inventory host  | `.env` variable    | Role                             |
| --------------- | -------------------- | -------------------------------- |
| `pve1`        | `PROXMOX_HOST`     | Proxmox VE host                  |
| `containers`  | `ARR_HOST`         | VM for hosting docker containers |
| `vaultwarden` | `VAULTWARDEN_HOST` | Vaultwarden                      |
| `proxy`       | `NGINX_PROXY_HOST` | Nginx reverse proxy LXC          |
| `pihole`      | `PIHOLE_HOST`      | Pi-hole LXC                      |

## Roles (tasks)

### Media VM

| Role            | State                                                                                     |
| --------------- | ----------------------------------------------------------------------------------------- |
| `common`      | timezone, baseline packages, unattended upgrades, SSH hardening, optional UFW             |
| `docker`      | Docker apt repo + key, engine/Compose packages, `/etc/docker/daemon.json`, docker group |
| `media_stack` | `/srv/media` tree (and optional NFS mount), compose file, running containers            |

## Prerequisites

Install Ansible on control node:

```bash
# Debian/Ubuntu
sudo apt install -y ansible-core

# Fedora/RHEL
sudo dnf install ansible-core

# Install requirements.yaml
ansible-galaxy collection install -r requirements.yml
```

## Run

1. Copy `../.env.example` to `../.env` and set host IPs, `HOMELAB_USER`,
   SSH key paths, LAN CIDR, and CA paths.
2. From the `ansible` directory, load `.env` into your shell:

```bash
cd ansible
source ../scripts/env.sh
```

3. Run the playbooks in order (add `--check --diff` to dry-run any playbook):

```bash
# One-time LXC bootstraps (fresh containers only)
ansible-playbook bootstrap-pihole.yml
ansible-playbook bootstrap-nginx.yml

# Verify SSH reachability
ansible all -m ping

# Configure services in dependency order
ansible-playbook pihole.yml -e @pihole-secrets.yml --ask-vault-pass --ask-become-pass
ansible-playbook arr.yml
ansible-playbook nginx.yml --ask-become-pass
ansible-playbook vaultwarden.yml --limit vaultwarden --ask-become-pass
ansible-playbook vaultwarden.yml --limit proxy --ask-become-pass
ansible-playbook proxmox-firewall.yml
```

## Updating images

`compose_pull` defaults to `missing`, so images stay put until you ask.
To upgrade:

```bash
ansible-playbook arr.yml --tags stack -e compose_pull=always
```

Pin a version in `group_vars` for a fixed release
(`lscr.io/linuxserver/sonarr:4`).
