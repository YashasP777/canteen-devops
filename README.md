# 🍽️ Campus Canteen — CI/CD, Monitoring & Self-Healing

A DevOps mini project. Students order food from the college canteen online and
the kitchen tracks each order. Around this simple app sits a complete DevOps setup:

| DevOps practice | What this project does | Tool |
|---|---|---|
| Containerisation | App, database and monitoring all run in containers | Docker, Docker Compose |
| Continuous Integration | Every push is linted and unit-tested automatically | GitHub Actions, flake8, pytest |
| Continuous Delivery | A Docker image is built, security-scanned and pushed to a registry | Docker, Trivy, GitHub Container Registry |
| Continuous Deployment | The new version is deployed to the laptop automatically | GitHub self-hosted runner |
| Monitoring | Live business and technical metrics on a dashboard | Prometheus, Grafana |
| Alerting | Alerts for app down, overloaded kitchen, slow orders, errors | Prometheus rules, Alertmanager |
| Self-healing | Crashed or unhealthy app restarts itself | Docker restart policy, health check, autoheal |

## Architecture

```mermaid
flowchart LR
    dev([👩‍💻 Developer]) -- git push --> gh[GitHub repo]
    gh --> ci["GitHub Actions<br/>1. Lint + Test<br/>2. Build + Trivy scan<br/>3. Push image"]
    ci -- image --> ghcr[(GitHub Container<br/>Registry)]
    ci -- deploy job --> runner[Self-hosted runner<br/>on laptop]
    runner -- docker compose pull + up --> stack

    subgraph stack [Docker Compose on laptop]
        app[Flask app<br/>:8080] --> db[(PostgreSQL)]
        prom[Prometheus<br/>:9090] -- scrape /metrics every 5s --> app
        prom --> am[Alertmanager<br/>:9093]
        graf[Grafana<br/>:3000] --> prom
        heal[autoheal] -. restarts if unhealthy .-> app
    end

    student([🧑‍🎓 Students]) --> app
```

## Project structure

```
canteen-devops/
├── app/                      Flask application
│   ├── app.py                routes, order logic, chaos endpoints
│   ├── db.py                 PostgreSQL (prod) / SQLite (tests) helper
│   ├── metrics.py            Prometheus metrics
│   ├── templates/, static/   web pages and styling
│   ├── tests/test_app.py     unit tests (pytest)
│   └── Dockerfile            container image with a HEALTHCHECK
├── monitoring/
│   ├── prometheus/           scrape config + alert rules
│   ├── alertmanager/         alert routing (optional Telegram)
│   └── grafana/              auto-loaded data source + dashboard
├── loadtest/lunch_rush.py    simulates a lunch rush for the demo
├── .github/workflows/ci-cd.yml   the CI/CD pipeline
├── docker-compose.yml        the whole stack
└── docs/VIVA_NOTES.md        explanations + likely viva questions
```

---

## Part 1 — Run it on your laptop (Windows)

**You need:** Docker Desktop (running), Git, and a GitHub account.

Open **PowerShell** in the project folder:

```powershell
docker compose up -d --build
```

The first run downloads images and takes a few minutes. Check that everything is running:

```powershell
docker compose ps
```

Then open:

| What | URL | Login |
|---|---|---|
| Canteen (students) | http://localhost:8080 | – |
| Kitchen board + chaos panel | http://localhost:8080/kitchen | – |
| Grafana dashboard | http://localhost:3000 | admin / admin (or view without login) |
| Prometheus (targets, alerts) | http://localhost:9090/alerts | – |
| Alertmanager | http://localhost:9093 | – |

Useful commands:

```powershell
docker compose logs -f app       # live app logs (Ctrl+C to exit)
docker compose restart app       # restart only the app
docker compose down              # stop everything (data is kept)
docker compose down -v           # stop and delete all data
```

## Part 2 — Set up the CI/CD pipeline

### 2.1 Push the code to GitHub

1. Create a new **empty** repository on GitHub, e.g. `canteen-devops` (no README).
2. In PowerShell, inside the project folder:

```powershell
git init
git add .
git commit -m "Initial commit: canteen app with CI/CD and monitoring"
git branch -M main
git remote add origin https://github.com/<your-username>/canteen-devops.git
git push -u origin main
```

3. Open the **Actions** tab on GitHub. The pipeline runs **Lint & Test** and then
   **Build, Scan & Push image**. When it's green, your image is under **Packages** on your profile.

At this point you already have CI plus continuous delivery. The deploy job is skipped until you finish step 2.2.

### 2.2 Automatic deployment to your laptop (self-hosted runner)

GitHub's servers can't reach your laptop, so the laptop runs a small agent (a
"self-hosted runner") that picks up the deploy job.

1. On GitHub: **Settings → Actions → Runners → New self-hosted runner → Windows**.
2. Follow the commands shown there in PowerShell. Create a folder such as `C:\actions-runner`,
   download the runner, then run `config.cmd`. Press Enter to accept the defaults.
3. Start it with `.\run.cmd` and keep that window open during the demo. It should say
   *"Listening for Jobs"*.
4. On GitHub: **Settings → Secrets and variables → Actions → Variables → New repository variable**
   - Name: `DEPLOY_ENABLED`  Value: `true`
5. Make any change, commit and push. The pipeline now has 3 green jobs, and the footer of
   http://localhost:8080 shows the new version (the git commit id).

> The runner window must be open and Docker Desktop must be running for the deploy job to work.

## Part 3 — Demo script (about 5 minutes)

**1. Show the app (30s).** Place an order at http://localhost:8080, then move it through the
stages at http://localhost:8080/kitchen.

**2. CI/CD (1.5 min).** Make a visible change, e.g. in `app/templates/index.html` change
`Skip the queue. Order ahead.` to `Hungry? Order now!`. Then:

```powershell
git commit -am "Change homepage headline"
git push
```

Show the pipeline running on the Actions tab. When it finishes, refresh the site: the new
headline and new version appear without any manual deployment.

**3. Monitoring: lunch rush (1.5 min).** Open Grafana, then run:

```powershell
docker compose --profile demo run --rm lunch-rush
```

Watch **Orders per minute** spike and the **Kitchen queue** turn red. The
**KitchenOverloaded** alert fires (check http://localhost:9090/alerts). After the rush,
the queue drains and the alert resolves.

**4. Self-healing (1.5 min).** On the kitchen page, use the chaos panel:
- **💥 Crash the app** stops the process. Docker's restart policy brings it back within
  seconds, and the **CanteenAppRestarted** alert shows it happened.
- **🩺 Break health check** makes `/health` fail. After about 15–20 seconds Docker marks the
  container *unhealthy* and **autoheal** restarts it. Watch the *Self-healing* panel in Grafana
  drop to 0 and come back to 1.
- To show a real outage alert, run `docker compose stop app`. After about 15s **CanteenAppDown**
  fires. Then run `docker compose start app`.

## Run the tests without Docker (optional)

```powershell
cd app
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements-dev.txt
pytest -v
```

## Troubleshooting

| Problem | Fix |
|---|---|
| `port is already allocated` | Another program uses 8080/3000/9090. Stop it, or change the left side of the port in `docker-compose.yml` (e.g. `"8081:8080"`). |
| `docker: command not found` / pipe errors | Start Docker Desktop and wait until it says *Running*. |
| Grafana panels say "No data" | Wait 10–20 seconds, place an order, and check http://localhost:9090/targets shows the app as **UP**. |
| Deploy job stuck on "Waiting for a runner" | Start the runner (`.\run.cmd`) or remove the `DEPLOY_ENABLED` variable. |
| Deploy fails with `denied` when pulling | On GitHub, open the package → **Package settings** → add the repo under *Manage Actions access*. |
| Autoheal doesn't restart the app | In Docker Desktop → Settings → General, make sure **"Use the WSL 2 based engine"** is ticked. |
