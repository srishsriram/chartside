import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // A self-contained server.js for the container image.
  output: "standalone",
  // Trace files from this folder only (a lockfile higher up would otherwise be taken
  // as the workspace root, and server.js would land in a nested folder).
  outputFileTracingRoot: import.meta.dirname,
  turbopack: { root: import.meta.dirname },
  // Compression buffers responses, which would hold back the streamed answers.
  compress: false,
};

export default nextConfig;
