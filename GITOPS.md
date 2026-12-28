## Weekend GitOps project
Project to target for DevOps roles and get used to k3s and CI/CD pipelines

### Base Infra (already done in home-infra):
   - Use your existing Terraform to spin up 2–3 lightweight VMs on Proxmox (e.g.,
   1 control plane + 2 workers) from your cloud-init template.
   - Use Ansible to configure firewall rules and bootstrap k3s on those VMs.
   - Keep your existing Nginx TLS reverse proxy in front (forwarding traffic to
   the k3s Ingress/NodePort) so nothing else on your LAN breaks.

### CI Pipeline (GitHub Actions):
   - Pick a real service to deploy (even a small API or training-server's
   backend/frontend).
   - On push/PR: lint & unit test → build Docker image → vulnerability scan
   (Trivy) → push tagged image (git sha) to GHCR → update the image tag in your
   GitOps repo.

### GitOps CD (ArgoCD + Helm inside k3s):
   - Because your Proxmox cluster is on a private LAN, pull-based GitOps with
   ArgoCD is ideal: GitHub Actions never needs inbound access to your home
   network—ArgoCD runs inside k3s, polls GitHub outbound, and reconciles your
   Helm charts automatically.
   - Add real production basics: dev/prod namespaces, liveness/readiness probes,
   CPU/memory requests & limits, sealed secrets (or SOPS), and rolling update /
   rollback verification.

### Observability (connects to your existing stack):
   - Deploy kube-prometheus-stack (or scrape kube-state-metrics + node-exporter
   from your existing Prometheus/Grafana) and set alerts for CrashLoopBackOff,
   pod OOMKills, and node disk/memory pressure.
