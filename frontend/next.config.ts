import type { NextConfig } from "next";

// cacheComponents is off on purpose: it keeps pages alive in the background when you
// navigate, so a second interview would reopen the previous one's page and report.
const nextConfig: NextConfig = {};

export default nextConfig;
