%RUN_EXAMPLE Worked conjunction assessment and cross-validation.
%
%   Run this from the matlab/ directory:
%
%       >> run_example
%
%   It computes collision probability three ways for the same geometry - the
%   Foster integral, a Monte Carlo estimate, and the small-radius closed form -
%   and prints them side by side. The three agreeing is the evidence that the
%   implementation is right; the Python engine in api/ml/physics.py reproduces
%   these same numbers to within quadrature tolerance.

clear; clc;

fprintf('On-Orbit Collision Predictor - MATLAB reference implementation\n');
fprintf('==============================================================\n\n');

% ---------------------------------------------------------------------------
% Geometry: a 90-degree crossing conjunction in low Earth orbit.
%
% The miss vector is placed along the radial direction, perpendicular to both
% velocity vectors and therefore to the relative velocity. That is what makes
% this state a genuine time of closest approach: any component along the
% relative velocity would mean the objects are still closing.
% ---------------------------------------------------------------------------

missDistanceM = 200;

r1 = [7000; 0; 0];                      % km
v1 = [0; 7.546; 0];                     % km/s
r2 = r1 + [missDistanceM / 1000; 0; 0]; % km
v2 = [0; 0; 7.546];                     % km/s

sigmaM = 100;                                   % 1-sigma, metres
C1 = diag([sigmaM^2, sigmaM^2, sigmaM^2]) / 2;  % m^2, split between the objects
C2 = C1;

radius1 = 5.0;    % primary bounding radius, metres
radius2 = 0.5;    % debris bounding radius, metres
R = radius1 + radius2;

% ---------------------------------------------------------------------------
% Encounter-plane projection
% ---------------------------------------------------------------------------

[P2d, missVector, sigmas, mahalanobis] = encounter_plane(r1, v1, C1, r2, v2, C2);

fprintf('Encounter geometry\n');
fprintf('  miss distance        : %.1f m\n', norm(missVector));
fprintf('  relative speed       : %.1f m/s\n', norm(v2 - v1) * 1000);
fprintf('  sigma major / minor  : %.1f / %.1f m\n', sigmas(1), sigmas(2));
fprintf('  Mahalanobis distance : %.3f sigma\n', mahalanobis);
fprintf('  combined HBR         : %.1f m\n\n', R);

% ---------------------------------------------------------------------------
% Three independent estimates
% ---------------------------------------------------------------------------

pcFoster = foster_pc(P2d, missVector, R);
[pcMonteCarlo, standardError] = monte_carlo_pc(P2d, missVector, R, 2000000);

% Small-radius closed form: for R << sigma the integral collapses to the
% density at the disc centre times the disc area.
d = norm(missVector);
pcClosedForm = (R^2 / (2 * sigmaM^2)) * exp(-d^2 / (2 * sigmaM^2));

fprintf('Collision probability\n');
fprintf('  Foster 2D integral   : %.6e\n', pcFoster);
fprintf('  Monte Carlo          : %.6e  (+/- %.1e, 1 sigma)\n', pcMonteCarlo, standardError);
fprintf('  small-radius formula : %.6e\n\n', pcClosedForm);

deviation = abs(pcFoster - pcMonteCarlo) / standardError;
fprintf('  Foster vs Monte Carlo: %.2f standard errors apart\n', deviation);

if deviation < 4
    fprintf('  -> agreement is within sampling noise.\n\n');
else
    fprintf('  -> DISAGREEMENT: check the covariance conditioning.\n\n');
end

% ---------------------------------------------------------------------------
% Sensitivity: how the probability responds to the miss distance
% ---------------------------------------------------------------------------

fprintf('Sensitivity to miss distance (sigma held at %.0f m)\n', sigmaM);
fprintf('  %8s  %14s  %10s\n', 'miss (m)', 'Pc', 'risk');

for missSweep = [50, 100, 200, 400, 800]
    r2sweep = r1 + [missSweep / 1000; 0; 0];
    [Psweep, missSweepVector] = encounter_plane(r1, v1, C1, r2sweep, v2, C2);
    pc = foster_pc(Psweep, missSweepVector, R);

    if pc >= 1e-3
        level = 'CRITICAL';
    elseif pc >= 1e-4
        level = 'HIGH';
    elseif pc >= 1e-5
        level = 'MEDIUM';
    elseif pc >= 1e-7
        level = 'LOW';
    else
        level = 'NONE';
    end

    fprintf('  %8.0f  %14.6e  %10s\n', missSweep, pc, level);
end

fprintf('\nDone.\n');
