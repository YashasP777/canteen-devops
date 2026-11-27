# Viva Notes — Campus Canteen DevOps Project

## 1. The 30-second explanation

> "I built a canteen ordering app and automated its whole lifecycle. When I push
> code to GitHub, GitHub Actions automatically tests it, builds a Docker image,
> scans it for security problems, pushes it to a registry and deploys it to my
> machine. Prometheus collects metrics like orders per minute and kitchen queue
> length, Grafana shows them live, and alerts fire if something goes wrong. If
> the app crashes or becomes unhealthy, Docker restarts it automatically. That's
> self-healing."

## 2. Problem statement

College canteens have long queues at lunch time and nobody knows how long an
order will take. The app lets students order ahead and track status. The
DevOps goal is to deliver updates to this app **quickly, safely and
automatically**, and to **know immediately** when something goes wrong.

## 3. Each tool in one line

| Tool | Role in my project | Why I chose it |
|---|---|---|
| **Git + GitHub** | Version control, triggers the pipeline | Industry standard, free |
| **Flask (Python)** | The web app | Lightweight and easy to read |
| **PostgreSQL** | Stores orders | Reliable relational database |
| **Docker** | Packages the app with all its dependencies into an image | "Works on my machine" problem solved: same image everywhere |
| **Docker Compose** | Runs 6 containers together with one command | Simple multi-container setup on one machine |
| **GitHub Actions** | CI/CD pipeline | Built into GitHub, no separate server needed (unlike Jenkins) |
| **pytest / flake8** | Unit tests / code-style checks | Catch bugs before deployment |
| **Trivy** | Scans the Docker image for known vulnerabilities (CVEs) | Adds security to the pipeline (DevSecOps) |
| **GHCR** | Stores built images | Free and integrated with GitHub |
| **Self-hosted runner** | Agent on my laptop that runs the deploy job | GitHub's cloud can't reach my laptop directly |
| **Prometheus** | Collects metrics every 5s and evaluates alert rules | Standard for container monitoring, pull-based |
| **Grafana** | Dashboards | Visualises Prometheus data |
| **Alertmanager** | Groups and sends alerts (e.g. to Telegram) | Separates "detecting" from "notifying" |
| **autoheal** | Restarts containers whose health check fails | Docker alone doesn't restart *unhealthy* containers |

## 4. Pipeline flow (draw this on the board)

```
git push → [Lint & Test] → [Build image → Trivy scan → Push to GHCR] → [Deploy on laptop → Smoke test]
               CI                      Continuous Delivery                 Continuous Deployment
```

- If a test fails, the pipeline **stops** and nothing broken gets deployed.
- Each image is tagged with the **git commit id** (e.g. `a1b2c3d`), so we always know
  exactly which code is running. It's shown in the app footer and on Grafana.
- **Smoke test:** after deploying, the pipeline calls `/health`. If the app isn't healthy,
  the job fails and we know immediately.

## 5. Self-healing: two levels

1. **Process dies** → container exits → Docker's `restart: unless-stopped` starts it again.
2. **Process alive but broken** (e.g. lost DB connection) → Docker `HEALTHCHECK` calls
   `/health` every 5s → after 3 failures the container is *unhealthy* → **autoheal** restarts it.

Monitoring confirms it: the `CanteenAppRestarted` alert fires and the Grafana
"Self-healing" panel shows the dip and recovery.

## 6. Metrics I collect

- **Business:** orders per minute by item, orders waiting, average preparation time,
  revenue today, best sellers.
- **Technical:** request rate, 95th-percentile response time, error rate, up/down, health.
- **Counter** = only goes up (orders placed). **Gauge** = goes up and down (orders waiting).
  **Histogram** = distribution (prep time, latency → percentiles).

## 7. Alerts

| Alert | Condition |
|---|---|
| CanteenAppDown | Prometheus can't reach the app for 15s |
| CanteenAppUnhealthy | Health check failing |
| CanteenAppRestarted | App process restarted in the last 2 min |
| KitchenOverloaded | More than 15 orders waiting for 20s |
| SlowFoodPreparation | Average prep time above 60s |
| HighErrorRate | More than 20% of requests return 5xx |

## 8. Likely viva questions

**What is DevOps?**
A culture and set of practices that bring development and operations together.
The aim is to deliver software faster and more reliably through automation,
continuous feedback and shared responsibility.

**What is the difference between CI, Continuous Delivery and Continuous Deployment?**
CI means code is automatically built and tested on every change. Continuous Delivery means
the code is always in a deployable state, with an image ready in the registry. Continuous
Deployment means every passing change goes to the environment automatically. My project
does all three.

**Docker image vs container?**
An image is a read-only template, like a class. A container is a running instance of the
image, like an object.

**Docker vs virtual machine?**
Containers share the host OS kernel, so they are lightweight and start in seconds. VMs
include a full guest OS, so they are heavy and slow to start.

**Why Docker Compose and not Kubernetes?**
Everything runs on one machine, so Compose is simpler and enough. Kubernetes is for
running containers across many machines with scaling and scheduling. It would be the
next step if the canteen app served many colleges.

**Why GitHub Actions instead of Jenkins?**
Actions is built into GitHub, needs no server to maintain, and the pipeline is a YAML
file stored with the code ("pipeline as code"). Jenkins would need its own server.

**What is a self-hosted runner?**
A machine you own that runs GitHub Actions jobs. I use one because GitHub's cloud
runners can't reach my laptop to deploy.

**Pull vs push monitoring?**
Prometheus *pulls* (scrapes) metrics from `/metrics` every 5 seconds. The app just
exposes numbers; it doesn't need to know where Prometheus is.

**What does Trivy do?**
It scans the image's OS packages and Python libraries against vulnerability databases
and reports HIGH or CRITICAL CVEs. This is the "Sec" in DevSecOps.

**What happens to data when containers restart?**
PostgreSQL stores data in a Docker **volume** (`db-data`), which lives outside the
container, so orders survive restarts and redeploys.

**Why run the container as a non-root user?**
If an attacker breaks into the app, they don't get root inside the container. It's a
security best practice.

**How do the tests run without PostgreSQL?**
The database helper also supports SQLite, so tests use a temporary SQLite file. They are
fast and need no external services.

**What would you improve with more time?**
Kubernetes with Helm for scaling, Terraform to create cloud servers, blue-green deployments
for zero downtime, centralised logging with Loki, and secrets stored in a vault instead
of in the compose file.

## 9. Limitations (be honest; examiners like it)

- Passwords are in `docker-compose.yml` for simplicity. In production use secrets.
- It runs on a single machine, so there's no high availability.
- Chaos endpoints are for demos only and are controlled by `CHAOS_ENABLED`.
