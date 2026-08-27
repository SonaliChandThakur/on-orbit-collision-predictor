function [Pc, standardError] = monte_carlo_pc(P2d, missVector, hardBodyRadius, samples, seed)
%MONTE_CARLO_PC Monte Carlo estimate of collision probability.
%
%   [PC, STANDARDERROR] = MONTE_CARLO_PC(P2D, MISSVECTOR, HARDBODYRADIUS)
%   draws relative positions from the encounter-plane distribution and counts
%   the fraction that fall inside the hard-body disc.
%
%   [PC, STANDARDERROR] = MONTE_CARLO_PC(..., SAMPLES, SEED) sets the sample
%   count (default 200000) and RNG seed (default 12345).
%
%   Under the short-encounter assumptions this samples exactly the distribution
%   that FOSTER_PC integrates analytically. It is therefore not a
%   higher-fidelity model - it is an *independent numerical check* on the
%   quadrature, plus a confidence interval to report alongside it. Disagreement
%   between the two beyond the stated standard error means the covariance is
%   pathological and the event needs a human look.
%
%   See also ENCOUNTER_PLANE, FOSTER_PC.

    if nargin < 4 || isempty(samples)
        samples = 200000;
    end
    if nargin < 5 || isempty(seed)
        seed = 12345;
    end

    if hardBodyRadius <= 0
        Pc = 0;
        standardError = 0;
        return;
    end

    rng(seed, 'twister');

    % Cholesky of the (repaired) covariance maps standard normals onto the
    % correlated encounter-plane distribution.
    A = 0.5 * (P2d + P2d');
    [V, D] = eig(A);
    A = V * diag(max(diag(D), 1e-6)) * V';
    L = chol(A, 'lower');

    draws = (L * randn(2, samples))' + missVector(:)';
    hits  = sum(sum(draws.^2, 2) <= hardBodyRadius^2);

    Pc = hits / samples;

    if hits == 0
        % Rule-of-three style bound, so a zero count never reports zero error.
        standardError = 3 / samples;
    else
        standardError = sqrt(Pc * (1 - Pc) / samples);
    end
end
