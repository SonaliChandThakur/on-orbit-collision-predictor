# MATLAB reference implementation

An independent implementation of the collision-probability mathematics, written
to cross-check the Python engine in [`backend/engine/`](../backend/engine/).

Two implementations agreeing is evidence the maths is right. One implementation
agreeing with itself is not.

## Files

| File | Purpose |
|---|---|
| `encounter_plane.m` | Rotate both RTN covariances into the inertial frame, sum them, and project onto the encounter plane. Returns the 2×2 projected covariance, the miss vector, principal sigmas, and the Mahalanobis distance. |
| `foster_pc.m` | Foster's 2D integral over the hard-body disc. Gauss–Legendre radially (via Golub–Welsch), uniform midpoint angularly. |
| `monte_carlo_pc.m` | Monte Carlo estimate with a standard error, as an independent check on the quadrature. |
| `run_example.m` | Worked example: one conjunction computed three ways, plus a miss-distance sensitivity sweep. |

## Running

From this directory:

```matlab
>> run_example
```

Expected output: the three probability estimates agree, and the Foster–Monte
Carlo difference is reported in units of the Monte Carlo standard error.

```
Collision probability
  Foster 2D integral   : 2.048493e-04
  Monte Carlo          : 2.05xxxxe-04  (+/- 3.2e-07, 1 sigma)
  small-radius formula : 2.046946e-04

  Foster vs Monte Carlo: 0.xx standard errors apart
  -> agreement is within sampling noise.
```

Requires base MATLAB only — no toolboxes.

## Agreement with the Python engine

For the `run_example.m` geometry (200 m miss, 100 m isotropic sigma, 5.5 m
combined hard-body radius):

| Implementation | Pc |
|---|---|
| MATLAB algorithm | 2.048493e-04 |
| Python engine | 2.048493e-04 |
| **Relative difference** | **3.0e-15** |

That is machine precision — the two are computing the same thing.

## How that was verified

MATLAB was not available on the development machine, so the `.m` files have not
been executed. Instead the algorithms — including the Golub–Welsch quadrature
node generation, the encounter-plane basis construction, and the tensor
contraction in the integral — were ported line by line to NumPy and diffed
against the production engine, giving the 3e-15 figure above.

**What this establishes:** the algorithm and its index arithmetic are correct.

**What it does not establish:** that the MATLAB syntax runs clean. If you have
MATLAB, running `run_example.m` closes that last gap; please open an issue if it
does not.
