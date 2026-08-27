/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Next writes assistant instruction files into the project root on dev start.
  // This is a plain application repo, so opt out and keep the tree clean.
  agentRules: false,
};

export default nextConfig;
