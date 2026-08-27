# On-Orbit Collision Predictor

[![CI](https://github.com/SonaliChandThakur/on-orbit-collision-predictor/actions/workflows/ci.yml/badge.svg)](https://github.com/SonaliChandThakur/on-orbit-collision-predictor/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Conjunction assessment for satellite operators. Ingests CCSDS Conjunction Data
Messages, computes collision probability from the projected orbital covariance,
and forecasts how that risk will evolve as tracking converges on the time of
closest approach.

![Conjunction detail](docs/images/conjunction-detail.png)

---

## The problem

About 30,000 tracked objects are in orbit, and operators receive thousands of
conjunction warnings per satellite per year. Nearly all are false alarms. The
hard question is not *"are these two objects close?"* — it is **"is this close
approach worth spending propellant on?"**

Two things make that hard, and this project is built around both.

**Miss distance is a misleading number.** A 24 km miss sounds safe. But if the
in-track position uncertainty is 14 km, the objects are barely one sigma apart
and the probability is genuinely elevated. What matters is the miss measured in
units of combined uncertainty — the Mahalanobis distance. The screenshot above is
this exact case: a 15.9 km miss that still scores MEDIUM at 1.14σ.

**The number you have is not the number you will act on.** A CDM issued five days
out carries a large covariance. As tracks accumulate the covariance tightens and
the probability can move by orders of magnitude in *either* direction. Acting
today on a value that will be obsolete tomorrow is how operators either waste
propellant or react too late.

So the system computes the probability exactly, and separately forecasts where it
is heading.

---

## How it works

**Collision probability** follows the standard short-encounter formulation: both
RTN covariances are rotated into the inertial frame and summed, the geometry is
projected onto the encounter plane perpendicular to the relative velocity, and
the resulting 2D Gaussian is integrated over the combined hard-body disc
(Foster's method, NASA JSC-25898).

Three guards sit around that number: a **Monte Carlo cross-check** that samples
the same distribution independently, a **maximum-Pc dilution bound** that asks
what the worst case would be if the covariance were mis-scaled, and **PSD repair**
for covariances that arrive slightly indefinite after CDM rounding.

→ [docs/collision-probability.md](docs/collision-probability.md)

**The ML model does not compute probability** — Foster's integral already does
that exactly. It predicts risk *evolution*: given a CDM issued days out, what the
probability will be in the final CDM once tracking has converged. Gradient-boosted
trees over 25 features, with a regression head on `log₁₀(Pc)` and a calibrated
classifier on "crosses the 1e-4 alert threshold."

| Metric | Model | Persistence baseline |
|---|---|---|
| MAE (log₁₀ units) | **1.396** | 1.969 |
| R² | 0.505 | 0.487 |
| ROC AUC (threshold crossing) | **0.899** | — |

The baseline — "assume the final probability equals the one you already hold" — is
reported next to every metric. A model that cannot beat it is not worth
deploying. Training data is **simulated**; real CDM archives are export-controlled,
so these metrics are internally valid only.

→ [docs/risk-model.md](docs/risk-model.md)

---

## Features

- **CDM ingest** — single, bulk, or via the provider endpoint. Uppercase CCSDS
  keys and string-encoded numbers accepted as sent; unmodelled vendor fields
  preserved rather than dropped.
- **Assessment** — analytic + Monte Carlo + ML ensemble, with a recommended action
  and written rationale across a five-level risk ladder.
- **Encounter-plane visualisation** — the hard-body disc at true scale against
  1/2/3σ uncertainty ellipses, which makes *why* a probability is small legible
  at a glance.
- **3D orbit viewer** — both osculating orbits and the conjunction point.
- **What-if analysis** — assess raw state vectors with nothing persisted.
- **Accounts** — JWT with refresh rotation; four roles enforced server-side.
- **Reports** — shareable collections of assessments with analyst commentary and
  JSON export.
- **Admin console** — user and role management, rolling API latency, audit log.

| Dashboard | Model report |
|---|---|
| ![Dashboard](docs/images/dashboard.png) | ![Model report](docs/images/model-report.png) |

---

## Quick start

**Prerequisites:** Python 3.10–3.12, Node.js 20.9+. PostgreSQL/Supabase optional
— SQLite works out of the box. MATLAB optional, for the reference scripts only.

```bash
git clone https://github.com/SonaliChandThakur/on-orbit-collision-predictor.git
cd on-orbit-collision-predictor

# Backend
python -m venv env
env\Scripts\activate                 # Windows
source env/bin/activate              # macOS / Linux
pip install -r backend/requirements/base.txt

# Frontend + tooling
npm run setup

# Configuration
cp backend/.env.example backend/.env
cp frontend/.env.local.example frontend/.env.local

# Database, model, demo data
npm run migrate
npm run train      # ~90 s; optional, see below
npm run seed

npm run dev
```

| | URL |
|---|---|
| App | http://localhost:3000 |
| API | http://localhost:8000 |
| API docs | http://localhost:8000/api/docs |
| Django admin | http://localhost:8000/admin |

**Demo accounts** (from `npm run seed`):

| Role | Email | Password |
|---|---|---|
| Administrator | `admin@orbitpredictor.ca` | `AdminPass123!` |
| Analyst | `analyst@orbitpredictor.ca` | `AnalystPass123!` |
| Operator | `operator@orbitpredictor.ca` | `OperatorPass123!` |
| Viewer (read-only) | `viewer@orbitpredictor.ca` | `ViewerPass123!` |

`npm run train` is optional. Without it the API serves analytic-only predictions
and says so in the UI, rather than failing.

For Supabase, set `DATABASE_URL` in `backend/.env` to the URI from
*Project Settings → Database*.

---

## Structure

```
├── backend/
│   ├── engine/           Numerics. No Django imports — enforced by a test.
│   │   ├── physics.py    Encounter plane, Foster integral, Monte Carlo
│   │   ├── orbital.py    RTN frames, Keplerian elements, orbit sampling
│   │   ├── assessment.py Orchestration: geometry → Pc → forecast → action
│   │   └── ml/           Features, simulator, training, inference
│   ├── accounts/         Users, roles, profiles, audit log
│   ├── conjunctions/     CDMs, predictions, reports, dashboard
│   ├── monitoring/       Health, model status, admin metrics
│   ├── common/           Pagination, permissions, error shaping, middleware
│   └── config/           Settings, root URLconf, WSGI/ASGI
├── frontend/src/
│   ├── app/              App Router pages
│   ├── components/       charts · conjunction · layout · orbit · ui
│   └── lib/              API client, auth context, formatting, types
├── matlab/               Independent implementation of the Pc maths
├── docs/
└── scripts/
```

`engine/` importing nothing from Django is the load-bearing decision here.
Numerical code that only runs inside a web request does not get validated — this
way the physics is exercised from a plain shell, and
`engine/tests/test_boundary.py` fails the build if the boundary erodes.

→ [docs/architecture.md](docs/architecture.md) · [docs/api.md](docs/api.md)

---

## Tech stack

| Layer | Choice |
|---|---|
| Backend | Django 5, Django REST Framework, SimpleJWT, drf-spectacular |
| Engine | NumPy, SciPy |
| ML | scikit-learn — `HistGradientBoosting`, isotonic calibration |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind |
| Visualisation | D3 (charts), Three.js (3D orbits) |
| Database | PostgreSQL / Supabase in deployment, SQLite locally |
| Reference | MATLAB implementation of the probability maths |

---

## Tests

```bash
npm test              # backend suite + frontend typecheck and lint
npm run test:backend  # 58 tests
```

The physics tests check the code against things that were true before it existed:
the small-radius closed form, Monte Carlo agreement within four standard errors,
max-Pc against its analytic solution, trace and determinant invariance under RTN
rotation, and a 500 km circular orbit having a 94.6 minute period. Degenerate
inputs — zero relative velocity, head-on geometry, indefinite covariance — are
handled or rejected explicitly.

The MATLAB implementation reproduces the Python engine to 3×10⁻¹⁵ relative
difference. See [matlab/README.md](matlab/README.md) for how that was verified
and what it does and does not establish.

---

## Known limitations

- **Training data is simulated.** Real CDM archives are export-controlled. The
  simulator reproduces covariance shrinkage, miss-vector wander, and
  regime-dependent geometry, but the ML metrics are internally valid only.
- **Two-body osculating orbits.** No drag, J2, or third-body perturbation.
  Appropriate for encounter geometry at TCA; this is not a propagator.
- **Slow encounters are not special-cased.** The short-encounter assumption
  weakens at very low relative velocities. Zero relative velocity is rejected;
  slow GEO drift encounters are not switched to a non-linear formulation.
- **Alert emails are a stored preference only.** No mail backend is wired up.

---

## About

An independent implementation modelled on a space-agency collision-avoidance
brief. Not affiliated with, endorsed by, or commissioned by any space agency, and
built with no proprietary or export-controlled data.

## License

MIT — see [LICENSE](LICENSE).
