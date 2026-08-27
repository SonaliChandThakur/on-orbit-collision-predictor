# Architecture

## Layering

```
┌─────────────────────────────────────────────────────────┐
│  frontend/            Next.js · React · TypeScript      │
│  Client-rendered SPA. No server actions, no SSR data.   │
└───────────────────────────┬─────────────────────────────┘
                            │  JSON over HTTP, JWT bearer
┌───────────────────────────▼─────────────────────────────┐
│  backend/                                               │
│                                                         │
│  accounts/      conjunctions/      monitoring/          │
│  auth, roles    CDMs, predictions  health, metrics      │
│  audit log      reports, dashboard                      │
│         │              │                 │              │
│         └──────────────┼─────────────────┘              │
│                        │  common/  pagination,          │
│                        │           permissions,         │
│                        │           error shaping        │
│  ──────────────────────┼──────────────────────────────  │
│                        ▼                                │
│  engine/     NumPy · SciPy · scikit-learn               │
│              NO Django imports below this line          │
└─────────────────────────────────────────────────────────┘
```

## The engine boundary

`engine/` contains every numerical routine in the project and imports nothing
from Django, DRF, or any app package. It can be driven from a plain shell:

```python
from engine import ConjunctionInput, ObjectState, assess
result = assess(conjunction, model=None)   # analytic only
```

This is not a stylistic preference. Numerical code that can only run inside a web
request is numerical code that does not get validated — you cannot easily sweep
it, compare it against a reference implementation, or run it under a different
interpreter. Keeping the boundary means the physics is testable in isolation, and
`engine/tests/test_physics.py` runs on plain `unittest.TestCase` with no database
and no settings module.

The rule is enforced, not just documented. `engine/tests/test_boundary.py` parses
every module under `engine/` and fails if any of them imports `django`,
`rest_framework`, or an app package. An earlier iteration of this codebase
claimed the boundary in its README while `predictor.py` reached for
`django.conf.settings` to find its artifact directory — exactly the kind of drift
the test exists to catch.

Configuration therefore flows **inward**:

| Concern | Owner |
|---|---|
| Where model artifacts live | `conjunctions/services.py` reads `settings.COLLISION_ENGINE["MODEL_DIR"]` |
| Monte Carlo sample count | `conjunctions/services.py` reads settings, passes as an argument |
| Which model to use | `assess(..., model=...)` — the caller supplies it |

## Request flow

A prediction request, end to end:

```
POST /api/predictions/run/  {"cdm": 42}
  │
  ├─ conjunctions/views/predictions.py
  │    validates with PredictionRequestSerializer
  │
  ├─ conjunctions/services.py
  │    cdm_to_conjunction()   ORM row  → engine.ConjunctionInput
  │    get_risk_model()       settings → engine.ml.RiskModel
  │    run_assessment()       calls engine.assess()
  │
  ├─ engine/assessment.py
  │    compute_geometry()          rotate + sum covariances, project to 2D
  │    foster_probability()        analytic Pc
  │    monte_carlo_probability()   independent cross-check
  │    maximum_probability()       covariance-dilution bound
  │    build_features()            25-feature vector
  │    model.predict()             risk-evolution forecast
  │    _recommendation()           action + written rationale
  │
  ├─ conjunctions/services.py
  │    persist_prediction()   AssessmentResult → CollisionPrediction row
  │
  └─ accounts/services.py
       log_activity()         audit entry
```

Views validate and delegate. Services translate between the ORM and the engine.
The engine computes. No layer reaches past its neighbour.

## App boundaries

**`accounts/`** owns identity: the custom `User` (email as the login field),
`Profile`, and the append-only `ActivityLog`. It also owns administrative user
management, because changing a role is an identity operation.

**`conjunctions/`** owns the domain: `ConjunctionDataMessage`,
`CollisionPrediction`, `Report`, plus the services that connect them to the
engine. `views/` and `serializers/` are packages split by resource rather than
single files, because a 600-line `views.py` stops being navigable.

**`monitoring/`** owns operational endpoints that read across both apps — health,
model status, aggregate metrics. It defines no models, so it is a plain package
rather than a Django app.

**`common/`** holds what every app needs and none of them owns: pagination, the
uniform error envelope, request-timing middleware, and the role-based permission
classes.

## Some decisions worth explaining

**Risk filtering uses a subquery, not a denormalised column.** Filtering CDMs by
their latest assessment could be done by caching `latest_risk_level` on the CDM
row, but that value would drift the moment an assessment was re-run. Instead
`cdm_queryset()` annotates it with a `Subquery`, so the filter is always correct
by construction.

**The ML forecast can raise the reported probability, never lower it.** The
reported value is `max(analytic, forecast)`. The analytic figure is a measurement
of the CDM in hand; the forecast is a prediction about a future one. A model is
allowed to raise an alarm, not to suppress one.

**A missing model degrades, it does not fail.** On a fresh clone with no trained
artifact, `RiskModel.available` is `False`, assessments run analytic-only, and
both the API response and the UI say so.

**The published ingest URL is preserved.** `POST /api/cdms/create/` is
functionally identical to `POST /api/cdms/` and exists only because it is the URL
CDM providers are configured against. Breaking a published integration endpoint
for tidiness would be the wrong trade.

## Frontend structure

```
src/
├── app/                    App Router pages; (app)/ is the authenticated shell
├── components/
│   ├── charts/             D3 visualisations, one per file + geometry.ts
│   ├── conjunction/        Domain components shared across pages
│   ├── layout/             Navigation
│   ├── orbit/              Three.js viewer
│   └── ui/                 Primitives, re-exported through index.ts
└── lib/
    ├── api.ts              Typed client; token refresh; error envelope
    ├── auth.tsx            Auth context and session restore
    ├── format.ts           Probability, distance, and risk formatting
    └── types.ts            Response types mirroring the API
```

Every page is a client component. There is no SSR data fetching, no server
action, and no `next/image` — the app is a SPA over a separate API, and keeping
it that way means the Next.js surface area stays small.

`lib/api.ts` shares a single in-flight refresh across concurrent 401s, so a page
issuing several parallel requests against an expired token triggers one refresh
rather than a stampede.
