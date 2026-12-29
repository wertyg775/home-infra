# Danish's Homelab

Welcome to my homelab. I use Infrastructure as Code to automate provisioning and updating self-hosted services in my homelab. Currently, I have 1 proxmox node and 1 workstation. Soon to be expanded

## Overview

Status: Ongoing

An attempt to learn infra as I start to fall in love with computers

### Hardware

- Ubuntu GPU Workstation

  ![GPU Workstation](images/gpu_workstation.jpeg)

  - CPU: `AMD Ryzen 7 5800x 8 cores 16 threads`
  - GPU 1: `Radeon VII: 16GB VRAM`
  - GPU 2: `MI50: 16GB VRAM`
  - RAM: `64GB DDR4`
  - SSD: `1TB`
- Xeon PC
  
  ![Xeon PC](images/xeon-pc.jpeg)

  - CPU: `Intel Xeon E5-2670 8 cores 16 threads`
  - GPU: `GT 1030 2GB VRAM`
  - RAM: `16GB DDR3`
- Thinkpad X1 Carbon Gen 7
  
  ![X1-Carbon](images/x1-carbon.jpeg)

  - CPU: `Intel i5-8365u 4 cores 8 threads`
  - RAM: `16GB DDR4`
- Tp-link LS108G

  - Ports: `8`
  - Speed: `1000Mbps`

### Versions

- Proxmox 9.x
- debian 13

### Services

- Arr stack (qbittorrent, sonarr, prowlarr)
- Pihole
- Vaultwarden
- Nginx
- Prometheus
- Grafana

## Domain

The services are hosted on a private home.arpa subdomain.

URLs used:

- arr stack
  - sonarr.home.arpa
  - prowlarr.home.arpa
  - qbittorrent.home.arpa
- Vaulwarden
  - vault.home.arpa
- Grafana
  - grafana.home.arpa
