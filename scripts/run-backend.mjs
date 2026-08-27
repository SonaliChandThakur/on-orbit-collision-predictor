#!/usr/bin/env node
/**
 * Launch a Django management command using the project virtual environment.
 *
 * Resolving the interpreter here rather than hard-coding a path in an npm script
 * is what lets a single `npm run dev` work on Windows (`env\\Scripts\\python.exe`)
 * and on macOS/Linux (`env/bin/python`) without a per-platform script.
 *
 *   node scripts/run-backend.mjs                    # runserver on :8000
 *   node scripts/run-backend.mjs manage.py migrate  # any other command
 */

import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const repoRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const backendDir = join(repoRoot, "backend");

const candidates = [
  join(repoRoot, "env", "Scripts", "python.exe"), // Windows
  join(repoRoot, "env", "bin", "python"), // macOS / Linux
  join(repoRoot, ".venv", "Scripts", "python.exe"),
  join(repoRoot, ".venv", "bin", "python"),
];

const interpreter = candidates.find((candidate) => existsSync(candidate));

if (!interpreter) {
  console.error(
    "\nNo virtual environment found at ./env or ./.venv.\n\n" +
      "Create one and install the backend dependencies first:\n\n" +
      "  python -m venv env\n" +
      "  env\\Scripts\\activate          (Windows)\n" +
      "  source env/bin/activate        (macOS / Linux)\n" +
      "  pip install -r backend/requirements/base.txt\n",
  );
  process.exit(1);
}

const args = process.argv.slice(2);
const command = args.length ? args : ["manage.py", "runserver", "8000"];

const child = spawn(interpreter, command, {
  cwd: backendDir,
  stdio: "inherit",
  // Unbuffered output, so Django's logs interleave with Next's under
  // concurrently instead of arriving in blocks.
  env: { ...process.env, PYTHONUNBUFFERED: "1" },
});

child.on("exit", (code, signal) => {
  if (signal) process.kill(process.pid, signal);
  else process.exit(code ?? 0);
});

for (const signal of ["SIGINT", "SIGTERM"]) {
  process.on(signal, () => child.kill(signal));
}
