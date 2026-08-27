function Pc = foster_pc(P2d, missVector, hardBodyRadius, nodes)
%FOSTER_PC Collision probability by Foster's 2D method.
%
%   PC = FOSTER_PC(P2D, MISSVECTOR, HARDBODYRADIUS) integrates the projected
%   Gaussian over the combined hard-body disc.
%
%   PC = FOSTER_PC(..., NODES) sets the quadrature resolution (default 96).
%
%   Inputs
%     P2D             2x2 encounter-plane covariance, metres squared.
%     MISSVECTOR      2x1 miss vector in the same basis, metres.
%     HARDBODYRADIUS  Combined hard-body radius (sum of both objects), metres.
%
%   Collision probability is
%
%       Pc = 1/(2*pi*sqrt(det(P))) * INT INT exp(-0.5 (u-m)' inv(P) (u-m)) du
%
%   over the disc of radius R centred on the primary. The integral is evaluated
%   in the covariance's principal-axis frame, where the exponent separates:
%   Gauss-Legendre in the radial direction and a uniform midpoint rule in the
%   angular direction, which converges spectrally for a periodic integrand.
%
%   Reference: Foster, J.L. and Estes, H.S., "A Parametric Analysis of Orbital
%   Debris Collision Probability and Maneuver Rate for Space Vehicles",
%   NASA JSC-25898, 1992.
%
%   See also ENCOUNTER_PLANE, MONTE_CARLO_PC.

    if nargin < 4
        nodes = 96;
    end

    if hardBodyRadius <= 0
        Pc = 0;
        return;
    end

    % Principal-axis frame: the covariance becomes diagonal, so no matrix solve
    % is needed inside the quadrature loop.
    [V, D] = eig(0.5 * (P2d + P2d'));
    lambda = max(diag(D), 1e-6);
    m      = V' * missVector(:);

    [radialNodes, radialWeights] = gauss_legendre(nodes);
    radii         = 0.5 * hardBodyRadius * (radialNodes + 1);
    radialWeights = 0.5 * hardBodyRadius * radialWeights;

    angles        = 2 * pi * ((0:nodes - 1)' + 0.5) / nodes;
    angularWeight = 2 * pi / nodes;

    x = radii * cos(angles)' - m(1);
    y = radii * sin(angles)' - m(2);

    exponent  = -0.5 * (x.^2 / lambda(1) + y.^2 / lambda(2));
    % The polar Jacobian is r; fold it into the radial direction.
    integrand = exp(exponent) .* radii;

    integral = radialWeights' * integrand * (angularWeight * ones(nodes, 1));

    Pc = integral / (2 * pi * sqrt(lambda(1) * lambda(2)));
    Pc = min(max(Pc, 0), 1);
end


function [nodes, weights] = gauss_legendre(n)
%GAUSS_LEGENDRE Nodes and weights on [-1, 1] via the Golub-Welsch algorithm.
%
%   Building the symmetric tridiagonal Jacobi matrix and taking its
%   eigendecomposition is numerically stabler than Newton-iterating the
%   Legendre roots directly.

    k    = (1:n - 1)';
    beta = k ./ sqrt(4 * k.^2 - 1);
    J    = diag(beta, 1) + diag(beta, -1);

    [V, D] = eig(J);
    [nodes, order] = sort(diag(D));
    weights = 2 * (V(1, order).^2)';
end
