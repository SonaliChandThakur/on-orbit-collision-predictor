/**
 * Covariance-ellipse geometry for the encounter-plane plot.
 *
 * Pure maths with no React, so it can be reasoned about - and if needed
 * tested - independently of the component that draws with it.
 */

export interface Ellipse {
  semiMajor: number;
  semiMinor: number;
  angleDeg: number;
}

/**
 * Closed-form eigendecomposition of a symmetric 2x2 covariance.
 *
 * The eigenvectors give the ellipse orientation and the square roots of the
 * eigenvalues give its semi-axes, so this is all that separates a covariance
 * matrix from a drawable uncertainty ellipse.
 */
export function covarianceEllipse(covariance: [[number, number], [number, number]], sigmas: number): Ellipse {
  const [[a, b], [, d]] = covariance;
  const halfTrace = (a + d) / 2;
  const determinant = a * d - b * b;
  const discriminant = Math.sqrt(Math.max(halfTrace * halfTrace - determinant, 0));

  const major = Math.max(halfTrace + discriminant, 0);
  const minor = Math.max(halfTrace - discriminant, 0);

  return {
    semiMajor: sigmas * Math.sqrt(major),
    semiMinor: sigmas * Math.sqrt(minor),
    // atan2(2b, a - d) / 2 is the standard principal-axis angle for a symmetric
    // 2x2; it stays correct when a === d, where a naive atan would divide by zero.
    angleDeg: (Math.atan2(2 * b, a - d) / 2) * (180 / Math.PI),
  };
}
