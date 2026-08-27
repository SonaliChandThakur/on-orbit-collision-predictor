# Risk-evolution model

## What it predicts, and what it does not

The model **does not compute collision probability**. Foster's integral already
does that exactly under the short-encounter assumptions; a learned approximation
of an exact calculation would be strictly worse.

It predicts how the probability will **evolve**. Given a CDM issued days before
closest approach, what will the risk look like in the final CDM, once the sensor
network has tightened the covariance and the miss vector has settled?

That is the part of conjunction assessment that is genuinely empirical.
Convergence behaviour depends on sensor tasking, orbital regime, and object type
in ways that are not analytic. The framing mirrors the ESA Collision Avoidance
Challenge.

Two heads share one feature matrix:

| Head | Target | Model |
|---|---|---|
| Regressor | `log₁₀(Pc)` in the final CDM | `HistGradientBoostingRegressor`, L1 loss |
| Classifier | `P(Pc_final ≥ 1e-4)` | `HistGradientBoostingClassifier` + isotonic calibration |

L1 loss on the regressor because log-Pc has heavy tails and squared error would
let a handful of extreme events dominate the fit. Isotonic calibration on the
classifier because the downstream decision is a *threshold* on the score, so
calibration matters more than ranking — which is why the Brier score is reported
alongside AUC.

## Features

25 features, in [`engine/ml/features.py`](../backend/engine/ml/features.py).

| Group | Features |
|---|---|
| Geometry | `log10_miss_distance_m`, `log10_relative_speed_m_s`, `mahalanobis_distance`, `relative_inclination_deg` |
| Uncertainty | `log10_sigma_major_m`, `log10_sigma_minor_m`, `log10_sigma_aspect_ratio`, `log10_sigma_radial_m`, `log10_sigma_intrack_m`, `log10_sigma_crosstrack_m` |
| Probability | `log10_pc_analytic`, `log10_pc_max`, `pc_dilution_margin` |
| Timing | `log10_time_to_tca_days` |
| Objects | `log10_hard_body_radius_m`, `sat1_maneuverable`, `sat2_maneuverable`, one-hot secondary object type (4) |
| Regime | one-hot LEO / MEO / GEO / HEO (4) |

`pc_dilution_margin` — the gap between max-Pc and current Pc in orders of
magnitude — is the feature that encodes "this low probability is driven by large
uncertainty, not by a large miss."

Probabilities are floored at 1e-12 before taking a logarithm. That is several
orders of magnitude below any actionable threshold, so nothing operational is
lost, and it keeps the design matrix finite.

## Training data

Real CDM archives are export-controlled, so the training set is **simulated**
([`engine/ml/simulator.py`](../backend/engine/ml/simulator.py)). The simulation is
not arbitrary noise. It reproduces the three effects that drive risk evolution in
practice:

**Covariance shrinkage.** Uncertainty is large days out and tightens as tracks
accumulate. Growth is modelled per-axis as `σ(t) = σ_final · (t/t_final)^α`, with
in-track growing fastest (α ≈ 0.95–1.35) because along-track error integrates
drag-model and epoch errors over the propagation span. Radial and cross-track
grow more slowly (α ≈ 0.5–0.85).

**Miss-vector wander.** The reported secondary position is the truth plus an
error drawn from the combined covariance itself, scaled by a "realism" factor
sampled in [0.55, 1.35]. Values below 1 mean the published covariance is
optimistic — a real and consequential failure mode, and the reason the dilution
features matter.

**Regime-dependent geometry.** LEO conjunctions get isotropic orbit-plane
orientation, giving relative speeds up to ~15 km/s. GEO objects are all
near-equatorial, so their planes are sampled tightly (σ ≈ 4°) around the
primary's, giving the slow drift encounters characteristic of that belt.

Each event produces 4–9 CDMs log-spaced from ~7 days out to ~2.4 hours before
TCA. The label is the probability carried by the **final** CDM. That final CDM is
excluded from the training rows — including it would let the model score well by
echoing an input it will never have at prediction time.

## Evaluation

Held out **by event**, never by row. Several CDMs share one event label, so a
row-wise split would leak: the model would be scored on events it had already
partly seen. `GroupShuffleSplit` on the event index enforces this.

### Results

6,000 simulated events → 33,047 rows (26,432 train / 6,615 test).

**Regression — `log₁₀(Pc)` in the final CDM**

| Metric | Model | Persistence baseline |
|---|---|---|
| MAE | **1.396** | 1.969 |
| RMSE | **2.598** | — |
| R² | **0.505** | 0.487 |

**Classification — crosses the 1e-4 alert threshold**

| Metric | Value |
|---|---|
| Positive rate | 0.236 |
| ROC AUC | **0.899** |
| Average precision | 0.668 |
| Brier score | 0.110 |

### The baseline is the point

Every report includes a **persistence baseline**: assume the final probability
equals the one in the CDM you already hold. It is what an operator does by
default, and any model that cannot beat it is not worth deploying.

The model reduces MAE by 0.573 log₁₀ units — a 29% improvement. That number is
printed by `manage.py train_model` and surfaced on the `/model` page, next to the
model's own score rather than tucked away.

Note that the baseline's R² (0.487) is already close to the model's (0.505),
while the MAE gap is large. That is informative: persistence gets the bulk of the
variance right because most events are stable, and the model's value is
concentrated in the events that *move* — which are the ones that matter.

### Feature importance

Permutation importance on the held-out set:

| Feature | Importance |
|---|---|
| `mahalanobis_distance` | 1.490 |
| `log10_pc_analytic` | 0.427 |
| `pc_dilution_margin` | 0.227 |
| `log10_miss_distance_m` | 0.225 |
| `log10_time_to_tca_days` | 0.133 |

Mahalanobis distance dominates, which is the physically correct answer — it is
the dimensionless quantity that actually sets the probability. That the model
rediscovers this from simulated data is a sanity check on the whole pipeline.

## Reproducing

```bash
npm run train                                          # 8,000 events, ~90 s
node scripts/run-backend.mjs manage.py train_model --events 6000 --seed 20241118
```

Artifacts land in `backend/engine/ml/artifacts/` and are git-ignored — they are
regenerated, not committed. Training prints the full report and writes it to
`model_metadata.json`, which is what the `/model` page reads.

The feature list is stored in the metadata. If artifacts are loaded whose
`feature_names` do not match the current code, `RiskModel` refuses them and logs
an error rather than serving predictions from a mismatched matrix.

## Limitations

- **Metrics are internally valid only.** They measure performance on simulated
  data. They are not a claim about real catalogue performance, and the simulator
  encodes assumptions (log-normal covariance growth, Gaussian miss-vector error)
  that real tracking may violate.
- **No real-data calibration.** Without access to a CDM archive, there is no way
  to check that the simulator's convergence behaviour matches reality.
- **Single primary object type.** The simulator always makes the primary a
  payload, since that is the operator's own satellite. Debris-on-debris
  conjunctions are not modelled.
- **The classifier's threshold is fixed at 1e-4.** An operator with a different
  risk appetite would need a retrained head, not just a different cutoff, since
  calibration is fitted to that target.
