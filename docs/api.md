# API reference

Base URL `http://localhost:8000/api`. Interactive docs at `/api/docs` (Swagger)
and `/api/redoc`; the OpenAPI schema is at `/api/schema`.

All routes require `Authorization: Bearer <access token>` except registration,
login, token refresh, and health.

## Authentication

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/auth/register/` | Create an account. Returns the user and a token pair. |
| `POST` | `/auth/login/` | Exchange email + password for a token pair. |
| `POST` | `/auth/refresh/` | Rotate an access token. |
| `POST` | `/auth/verify/` | Validate a token. |
| `POST` | `/auth/logout/` | Blacklist a refresh token. |
| `GET` `PATCH` | `/auth/me/` | Current user. |
| `POST` | `/auth/change-password/` | Change password; requires the current one. |
| `GET` `PATCH` | `/profile/` | Extended profile and alert preferences. |

Registration always creates an `ANALYST`. `role`, `is_staff`, and `is_superuser`
are not writable on that endpoint — elevating an account is an explicit
administrative action.

Refresh tokens rotate on use and the old one is blacklisted, so a refresh
response carries a new refresh token that must replace the stored one.

```bash
TOKEN=$(curl -s -X POST http://localhost:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"email":"analyst@orbitpredictor.ca","password":"AnalystPass123!"}' \
  | python -c "import sys,json; print(json.load(sys.stdin)['access'])")
```

## Conjunction data messages

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/cdms/` | Paginated list. Filterable and searchable. |
| `POST` | `/cdms/` | Ingest one CDM. |
| `POST` | `/cdms/create/` | Same, at the URL published to providers. |
| `POST` | `/cdms/bulk/` | Ingest an array. Rejects the whole batch if any entry fails. |
| `GET` `PUT` `PATCH` `DELETE` | `/cdms/{id}/` | Retrieve, update, remove. |
| `POST` | `/cdms/{id}/predict/` | Assess this CDM and store the result. |
| `GET` | `/cdms/{id}/visualisation/` | Sampled orbit tracks for the 3D viewer. |
| `GET` | `/cdms/{id}/ccsds/` | Re-render the stored CDM in CCSDS key form. |

### Filters

| Parameter | Effect |
|---|---|
| `search` | Message ID, originator, object names, designators |
| `risk_level` | Latest assessment; accepts `CRITICAL,HIGH` |
| `actionable` | `true` → CRITICAL or HIGH only |
| `assessed` | `false` → CDMs with no assessment yet |
| `upcoming` | `true` → TCA in the future |
| `tca_after`, `tca_before` | ISO-8601 bounds |
| `min_miss_distance_km`, `max_miss_distance_km` | Miss distance window |
| `object_designator` | Matches either object in the pair |
| `sat1_object_type`, `sat2_object_type`, `originator`, `source` | Exact match |
| `ordering` | `tca`, `-latest_pc`, `miss_distance`, `-created_at` |
| `page`, `page_size` | Pagination (max 200) |

### Ingesting

Send the CCSDS payload as-is: uppercase keys, numbers as strings, vendor
extensions included. Unrecognised keys are preserved in `extra_fields` rather
than dropped.

```bash
curl -X POST http://localhost:8000/api/cdms/create/ \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "CCSDS_CDM_VERS": "1.0",
    "CREATION_DATE": "2026-01-05T12:00:00Z",
    "ORIGINATOR": "CSSI/18SDS",
    "TCA": "2026-01-08T04:31:00Z",
    "MISS_DISTANCE": "412.5",
    "SAT1_OBJECT_NAME": "RADARSAT-2", "SAT1_OBJECT_DESIGNATOR": "32382",
    "SAT1_OBJECT_TYPE": "PAYLOAD",    "SAT1_MANEUVERABLE": "YES",
    "SAT1_X": "7000.0", "SAT1_Y": "0.0", "SAT1_Z": "0.0",
    "SAT1_X_DOT": "0.0", "SAT1_Y_DOT": "7.546", "SAT1_Z_DOT": "0.0",
    "SAT1_CR_R": "2500.0", "SAT1_CT_R": "-1200.0", "SAT1_CT_T": "40000.0",
    "SAT1_CN_R": "0.0", "SAT1_CN_T": "0.0", "SAT1_CN_N": "3600.0",
    "SAT2_OBJECT_NAME": "COSMOS 2251 DEB", "SAT2_OBJECT_DESIGNATOR": "34567",
    "SAT2_OBJECT_TYPE": "DEBRIS",     "SAT2_MANEUVERABLE": "NO",
    "SAT2_X": "7000.4125", "SAT2_Y": "0.0", "SAT2_Z": "0.0",
    "SAT2_X_DOT": "0.0", "SAT2_Y_DOT": "0.0", "SAT2_Z_DOT": "7.546",
    "SAT2_CR_R": "10000.0", "SAT2_CT_R": "-5000.0", "SAT2_CT_T": "250000.0",
    "SAT2_CN_R": "0.0", "SAT2_CN_T": "0.0", "SAT2_CN_N": "14400.0",
    "COMMENT_SCREENING_OPTION": "COVARIANCE"
  }'
```

**Units** follow CCSDS throughout: positions in kilometres, velocities in km/s,
covariances in m², miss distance in metres.

**Required:** `TCA`, `MISS_DISTANCE`, and both full state vectors.
`MESSAGE_ID` is generated if omitted. Covariance may be omitted entirely — a
documented pessimistic default is substituted and the assessment proceeds, since
some providers withhold it and a flagged assumption beats a hard failure.

**Accepted spellings:** `SAT1_XDOT` for `SAT1_X_DOT`, `SAT1_INTL_DESIGNATOR` for
`SAT1_INTERNATIONAL_DESIGNATOR`, `TIME_OF_CLOSEST_APPROACH` for `TCA`, and
similar. Empty strings are treated as absent.

## Predictions

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/predictions/` | Paginated list of stored assessments. |
| `GET` | `/predictions/{id}/` | One assessment. |
| `POST` | `/predictions/run/` | Assess a stored CDM. `save=false` to dry-run. |
| `POST` | `/predictions/adhoc/` | Assess raw state vectors. Nothing is persisted. |

Filters: `risk_level`, `risk_level__in`, `actionable`, `recommended_action`,
`method`, `orbital_regime`, `cdm`, `min_probability`, `max_probability`,
`created_after`, `created_before`, `ordering`, `search`.

```bash
curl -X POST http://localhost:8000/api/predictions/run/ \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"cdm": 42, "monte_carlo_samples": 500000}'
```

### Response

```jsonc
{
  "id": 118,
  "risk_level": "HIGH",
  "probability": 8.93e-4,             // reported: max(analytic, ML forecast)
  "analytic_probability": 3.12e-4,    // Foster 2D integral
  "monte_carlo_probability": 2.70e-4, // independent check
  "monte_carlo_standard_error": 3.67e-5,
  "maximum_probability": 1.85e-5,     // covariance-dilution bound
  "ml_probability": 8.93e-4,          // forecast at TCA
  "ml_high_risk_probability": 0.40,   // P(crosses 1e-4 at TCA)
  "recommended_action": "PLAN_MANEUVER",
  "rationale": ["...", "..."],        // written justification
  "miss_distance_km": 24.317,
  "mahalanobis_distance": 1.08,
  "encounter_plane": { "sigma_major_m": 14081, "...": "..." },
  "method": "ENSEMBLE",
  "model_version": "1.0.0",
  "compute_ms": 184
}
```

`probability` is `max(analytic, ml)`. The analytic value measures the CDM in
hand; the forecast predicts a future one. The model may raise an alarm, never
suppress one.

With no trained model, `method` is `ANALYTIC`, `ml_probability` is `null`, and
`model_version` is `"analytic-only"`.

### Ad-hoc

Assess two state vectors without storing anything. Sigmas are supplied as RTN
variances in m².

```bash
curl -X POST http://localhost:8000/api/predictions/adhoc/ \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{
    "tca": "2026-08-28T00:00:00Z",
    "primary":   {"object_name":"RCM-1","object_type":"PAYLOAD","maneuverable":true,
                  "position_km":[7000,0,0],"velocity_km_s":[0,7.546,0],
                  "cr_r":2500,"ct_t":40000,"cn_n":3600},
    "secondary": {"object_name":"DEBRIS","object_type":"DEBRIS",
                  "position_km":[7000.05,0,0],"velocity_km_s":[0,0,7.546],
                  "cr_r":10000,"ct_t":250000,"cn_n":14400}
  }'
```

Returns the same assessment shape plus `tracks` for the 3D viewer.

## Reports

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` `POST` | `/reports/` | List and create. |
| `GET` `PATCH` `DELETE` | `/reports/{id}/` | Retrieve, edit, remove. |
| `GET` | `/reports/{id}/export/` | Self-contained JSON with every cited CDM. |

Attach assessments with `prediction_ids`. Visibility: your own reports, plus any
marked `is_shared`; administrators see all. Shared reports are readable but only
editable by their owner.

## Dashboard and monitoring

| Method | Endpoint | Access | Purpose |
|---|---|---|---|
| `GET` | `/dashboard/?days=7` | Any user | Totals, risk mix, timeline, next approaches, recent assessments |
| `GET` | `/model/` | Any user | Training report for the deployed model |
| `GET` | `/health/` | Public | Process, database, and model status |
| `GET` | `/admin/metrics/` | Admin | User, CDM, prediction counts; API latency; model state |
| `GET` | `/admin/users/` | Admin | User list with per-user activity counts |
| `PATCH` | `/admin/users/{id}/role/` | Admin | Change role or activation |
| `GET` | `/admin/activity/` | Admin | Audit log |

`/health/` returns 503 when the database is unreachable, 200 otherwise.
Administrators cannot demote or deactivate themselves.

## Roles

| Role | Read | Ingest / assess / edit reports | Admin console |
|---|---|---|---|
| `ADMIN` | ✅ | ✅ | ✅ |
| `ANALYST` | ✅ | ✅ | — |
| `OPERATOR` | ✅ | ✅ | — |
| `VIEWER` | ✅ | — | — |

## Risk ladder

| Level | Pc | Typical response |
|---|---|---|
| `CRITICAL` | ≥ 1e-3 | Maneuver planning initiated |
| `HIGH` | ≥ 1e-4 | Actively tracked, operators notified |
| `MEDIUM` | ≥ 1e-5 | Monitored, additional tracking requested |
| `LOW` | ≥ 1e-7 | Logged |
| `NONE` | < 1e-7 | Negligible |

## Errors

Every error uses one envelope:

```json
{
  "error": {
    "message": "The request could not be processed.",
    "status": 400,
    "errors": { "sat2_x": ["This field is required."] }
  }
}
```

## Rate limits

`auth` endpoints 20/min, prediction endpoints 120/min, per user.
