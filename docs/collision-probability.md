# Collision probability

How the engine turns two state vectors and two covariance matrices into a
probability, and how that number is checked.

Implementation: [`backend/engine/physics.py`](../backend/engine/physics.py).

## 1. Combine the uncertainty

Each object's position covariance arrives in its own RTN frame — radial,
transverse (in-track), normal (cross-track) — which is how CDMs publish it. Each
is rotated into the shared inertial frame and the two are summed:

```
C_combined = R₁ C₁ R₁ᵀ + R₂ C₂ R₂ᵀ
```

where `Rᵢ` has the object's radial, transverse, and normal unit vectors as
columns. The plain sum is licensed by the fact that the two state estimates come
from independent tracking solutions — the errors are uncorrelated.

In-track uncertainty dominates in practice, often by an order of magnitude, since
along-track position error is driven by drag-model and epoch errors that
integrate over the propagation span. This is why the encounter-plane ellipses in
the UI are so elongated.

## 2. Collapse to two dimensions

The encounter is short and the relative motion nearly rectilinear, so the 3D
problem projects **exactly** onto the plane through the primary perpendicular to
the relative velocity — the encounter plane, or B-plane.

The basis is chosen deliberately:

```
η̂ = v_rel / |v_rel|          out of the plane
ξ̂ = (η̂ × r_rel) normalised   in-plane, perpendicular to the miss vector
ζ̂ = ξ̂ × η̂                    in-plane, along the miss vector
```

Because `ξ̂` is perpendicular to `r_rel` by construction, the miss vector projects
entirely onto `ζ̂`. The projected mean is therefore `(0, d)` rather than an
arbitrary point, which keeps the quadrature well conditioned.

A degenerate case exists: if the miss vector is parallel to the relative velocity
(a pure head-on or trailing geometry) the cross product vanishes. The code
detects this and substitutes any vector perpendicular to `η̂`.

## 3. Integrate over the hard-body disc

Collision probability is the projected Gaussian integrated over a disc whose
radius is the combined hard-body radius `R = r₁ + r₂`:

```
        1              ⌠⌠
Pc = ─────────────     ⎮⎮  exp( −½ (u−m)ᵀ P⁻¹ (u−m) ) du
     2π √(det P)       ⌡⌡
                      ‖u‖ ≤ R
```

This is Foster's method (NASA JSC-25898). The integral is evaluated in the
covariance's principal-axis frame, where `P` is diagonal and the exponent
separates. The quadrature is deliberately mismatched between the two directions:

- **Radially** — Gauss–Legendre. The integrand is smooth and non-periodic.
- **Angularly** — a uniform midpoint rule. The integrand is periodic, where the
  trapezoid/midpoint rule converges spectrally and beats Gauss–Legendre.

96 nodes per dimension converges to well under 1% relative error across the full
range of operationally relevant geometries — far tighter than the uncertainty in
the covariance itself. `test_quadrature_is_converged` pins this by checking 48
against 192 nodes.

## 4. Guard the result

Three independent checks sit around the analytic value.

### Monte Carlo cross-check

Samples the same distribution the integral evaluates analytically. Under the
short-encounter assumptions this is **not** a higher-fidelity model — it is an
independent numerical check on the quadrature, plus a confidence interval.
Disagreement beyond the reported standard error means the projected covariance is
ill-conditioned and the event needs a human look.

When no sample lands inside the disc, the result is reported as a bound
(`< 6.0e-05` for 50,000 draws, by a rule-of-three style estimate) rather than as
a probability of zero — the probability is simply below what sampling can
resolve at that sample count.

### Maximum probability (covariance dilution)

Scaling the covariance uniformly by `k` and maximising gives the worst case over
all covariance mis-scalings:

```
Pc(k) = R²/(2 s₁ s₂ k) · exp(−M²/2k)     maximised at k = M²/2

Pc_max = R² / (e · s₁ s₂ · M²)
```

where `M` is the Mahalanobis distance. Operators use this as a dilution check: if
even the worst case stays below the action threshold, the event can be dismissed
without waiting for better tracking. The API computes it by golden-section search
(exact); the training simulator uses the closed form (~10⁴× cheaper).

A large gap between `Pc_max` and `Pc` means the current low probability is driven
by *large uncertainty*, not by a large miss — which is a reason to distrust it,
not to relax.

### PSD repair

Covariances rounded to the precision published in a CDM occasionally arrive
slightly indefinite. Eigenvalues are clipped to a floor rather than letting the
Cholesky factorisation fail. Well-formed inputs pass through untouched.

## The number that actually matters

Miss distance is a poor guide to risk. What sets the probability is the miss
expressed in units of combined uncertainty — the **Mahalanobis distance**:

```
M = √( mᵀ P⁻¹ m )
```

A 24 km miss against a 14 km in-track sigma is barely one sigma and is genuinely
dangerous. A 500 m miss against a 20 m sigma is 25 sigma and is not. The seeded
demo data contains several events of the first kind precisely because they are
the ones that break intuition.

This also explains the model's behaviour: permutation importance ranks
Mahalanobis distance far above every other feature, which is the physically
correct answer rather than an artefact.

## Validation

The physics is checked against things that were true before the code existed.

| Check | Test |
|---|---|
| Small-radius closed form `(R²/2σ²)·exp(−d²/2σ²)`, to within its own O((R/σ)²) truncation error | `test_matches_small_radius_closed_form` |
| Monte Carlo agreement within four sampling standard errors | `test_agrees_with_monte_carlo` |
| Max-Pc search against its closed form | `test_maximum_probability_matches_closed_form` |
| Max-Pc bounds the actual Pc | `test_maximum_probability_bounds_the_actual_probability` |
| RTN rotations preserve trace and determinant | `test_rotation_preserves_trace_and_determinant` |
| Encounter-plane basis orthonormal and ⊥ relative velocity | `test_basis_is_perpendicular_to_relative_velocity` |
| Miss vector projects onto one axis only | `test_miss_vector_projects_onto_second_axis_only` |
| Keplerian elements — a 500 km circular orbit has a 94.6 min period | `test_circular_orbit_elements` |
| Quadrature converged (48 vs 192 nodes, <0.1%) | `test_quadrature_is_converged` |
| Monotonic decrease with miss distance | `test_probability_falls_as_miss_distance_grows` |
| Degenerate inputs rejected or repaired | `test_zero_relative_velocity_is_rejected`, `test_indefinite_covariance_is_repaired`, `test_head_on_geometry_does_not_raise` |

### Independent reimplementation

[`matlab/`](../matlab/) contains the same mathematics written independently.
`run_example.m` computes one conjunction three ways — Foster, Monte Carlo, and
the small-radius closed form — and prints them side by side.

The MATLAB algorithm reproduces the Python engine to **3×10⁻¹⁵ relative
difference**, i.e. machine precision. That was verified by porting the `.m`
routines line by line to NumPy and diffing against the production engine; the
MATLAB syntax itself has not been executed, as MATLAB was not available on the
development machine. See [matlab/README.md](../matlab/README.md).

## Assumptions and limits

- **Short encounter.** Relative motion is treated as rectilinear through the
  conjunction and the covariances as constant. This is standard and holds well
  for the high relative velocities typical of LEO crossings.
- **Slow encounters are not special-cased.** For very low relative velocities —
  GEO drift encounters — the linear-motion assumption weakens. The engine rejects
  an exactly zero relative velocity but does not switch to a non-linear
  formulation.
- **Two-body osculating orbits.** No drag, J2, or third-body perturbation. This
  is appropriate for encounter geometry *at* TCA; it is not a propagator.
- **Gaussian position error.** The covariance is taken at face value. Real
  orbital error distributions have heavier tails, which the max-Pc dilution check
  partially compensates for.
