import nextCoreWebVitals from "eslint-config-next/core-web-vitals";

/**
 * Flat config, which is what ESLint 9 and Next 16 expect. `next lint` was
 * removed in Next 16, so `npm run lint` invokes the ESLint CLI directly.
 */
const config = [
  ...nextCoreWebVitals,
  {
    ignores: [".next/**", "node_modules/**", "out/**", "next-env.d.ts"],
  },
];

export default config;
