function [P2d, missVector, sigmas, mahalanobis] = encounter_plane(r1, v1, C1, r2, v2, C2)
%ENCOUNTER_PLANE Project a conjunction onto the 2D encounter (B-)plane.
%
%   [P2D, MISSVECTOR, SIGMAS, MAHALANOBIS] = ENCOUNTER_PLANE(R1, V1, C1, R2, V2, C2)
%
%   Inputs
%     R1, R2  3x1 inertial position vectors, kilometres.
%     V1, V2  3x1 inertial velocity vectors, kilometres per second.
%     C1, C2  3x3 RTN position covariance matrices, metres squared.
%
%   Outputs
%     P2D          2x2 combined covariance projected onto the encounter plane, m^2.
%     MISSVECTOR   2x1 relative position in the encounter-plane basis, metres.
%     SIGMAS       [sigmaMajor sigmaMinor], metres.
%     MAHALANOBIS  Miss distance in units of combined sigma (dimensionless).
%
%   The encounter plane is perpendicular to the relative velocity. Under the
%   short-encounter assumption - a fast, near-rectilinear flyby during which the
%   covariances do not appreciably change - the 3D collision problem collapses
%   onto this plane exactly.
%
%   This is the reference implementation the Python engine in
%   api/ml/physics.py was validated against.
%
%   See also FOSTER_PC, MONTE_CARLO_PC.

    KM_TO_M = 1000;

    r1 = r1(:) * KM_TO_M;  v1 = v1(:) * KM_TO_M;
    r2 = r2(:) * KM_TO_M;  v2 = v2(:) * KM_TO_M;

    rRel = r2 - r1;
    vRel = v2 - v1;

    if norm(vRel) < 1e-9
        error('encounter_plane:zeroRelativeVelocity', ...
              'Relative velocity is ~zero; the short-encounter model does not apply.');
    end

    % Rotate each RTN covariance into the shared inertial frame before summing.
    % The two state estimates are independent, which is what licenses the sum.
    Ccombined = rtn_to_eci(C1, r1, v1) + rtn_to_eci(C2, r2, v2);
    Ccombined = nearest_psd(Ccombined);

    % Encounter-plane basis. xi is perpendicular to both the relative velocity
    % and the miss vector, so the miss projects entirely onto zeta and the
    % projected mean is (0, d) - which keeps the quadrature well conditioned.
    eta = vRel / norm(vRel);
    xi  = cross(eta, rRel);

    if norm(xi) < 1e-9
        % Head-on geometry: the miss vector is parallel to the relative
        % velocity, so any vector perpendicular to eta will serve.
        fallback = [1; 0; 0];
        if abs(eta(1)) > 0.9
            fallback = [0; 1; 0];
        end
        xi = cross(eta, fallback);
    end

    xi   = xi / norm(xi);
    zeta = cross(xi, eta);
    zeta = zeta / norm(zeta);

    basis = [xi'; zeta'];          % 2x3

    P2d        = nearest_psd(basis * Ccombined * basis');
    missVector = basis * rRel;

    eigenvalues = sort(eig(P2d));
    sigmas      = [sqrt(max(eigenvalues(2), 1e-6)), sqrt(max(eigenvalues(1), 1e-6))];

    mahalanobis = sqrt(max(missVector' * (P2d \ missVector), 0));
end


function Ceci = rtn_to_eci(Crtn, r, v)
%RTN_TO_ECI Rotate an RTN-frame covariance into the inertial frame.

    radial = r / norm(r);
    h      = cross(r, v);
    normal = h / norm(h);
    transverse = cross(normal, radial);

    R = [radial, transverse, normal];   % columns are the RTN axes
    Ceci = R * Crtn * R';
end


function M = nearest_psd(A, floorValue)
%NEAREST_PSD Clip eigenvalues so a rounded covariance stays positive definite.

    if nargin < 2
        floorValue = 1e-6;
    end

    A = 0.5 * (A + A');
    [V, D] = eig(A);
    M = V * diag(max(diag(D), floorValue)) * V';
end
