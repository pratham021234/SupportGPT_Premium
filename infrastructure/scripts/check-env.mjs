#!/usr/bin/env node
/**
 * Cross-platform prerequisite and environment configuration check for SupportGPT.
 */

import fs from "node:fs";
import path from "node:path";
import { execSync } from "node:child_process";

const rootDir = process.cwd();
const envExamplePath = path.join(rootDir, ".env.example");
const envPath = path.join(rootDir, ".env");

function runCommand(command) {
  try {
    return execSync(command, { stdio: ["ignore", "pipe", "ignore"] })
      .toString()
      .trim();
  } catch {
    return null;
  }
}

console.log("SupportGPT Environment Verification\n===================================");
console.log(`Node.js:        ${process.version}`);
console.log(`pnpm:           ${runCommand("pnpm -v") ?? "NOT FOUND"}`);
console.log(`Docker:         ${runCommand("docker --version") ?? "NOT FOUND"}`);
console.log(`Docker Compose: ${runCommand("docker compose version") ?? "NOT FOUND"}`);
console.log(`uv:             ${runCommand("uv --version") ?? "NOT FOUND"}`);
console.log(
  `Python (py311): ${runCommand("py -3.11 --version") ?? runCommand("python3 --version") ?? "NOT FOUND"}`,
);

if (!fs.existsSync(envExamplePath)) {
  console.error("\n[ERROR] Missing .env.example at repository root.");
  process.exit(1);
}

if (!fs.existsSync(envPath)) {
  console.warn(
    "\n[WARN] .env file does not exist yet. Copy .env.example to .env before running services.",
  );
} else {
  const envContent = fs.readFileSync(envPath, "utf8");
  const requiredKeys = [
    "ENVIRONMENT",
    "SECRET_KEY",
    "DATABASE_URL",
    "REDIS_URL",
    "QDRANT_URL",
    "NEXT_PUBLIC_API_BASE_URL",
  ];
  const missing = requiredKeys.filter((key) => !new RegExp(`^${key}=`, "m").test(envContent));
  if (missing.length > 0) {
    console.error(`\n[ERROR] .env is missing required keys: ${missing.join(", ")}`);
    process.exit(1);
  }
  console.log("\n[OK] .env present with baseline keys.");
}
