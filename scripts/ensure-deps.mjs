// Makes a fresh clone runnable: checks uv is installed, creates .env from .env.example
// if it is missing, and installs the backend (uv) and frontend (npm) dependencies when
// they are missing or older than their lock files. Runs after `npm install` and before
// `npm run dev`, so neither can start on half-installed dependencies.
import { spawnSync } from "node:child_process";
import { copyFileSync, existsSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const at = (...parts) => join(root, ...parts);

function run(command) {
  const result = spawnSync(command, { cwd: root, stdio: "inherit", shell: true });
  return result.status === 0;
}

if (!run("uv --version")) {
  console.error(
    "\nuv is not installed. Install it from https://docs.astral.sh/uv/getting-started/installation/ " +
      "and run this command again.",
  );
  process.exit(1);
}

if (!existsSync(at(".env"))) {
  copyFileSync(at(".env.example"), at(".env"));
  console.log("Created .env from .env.example (demo mode, nothing is charged).");
}

/** True when the installed folder is missing or older than the lock file it came from. */
function stale(installedMarker, lockFile) {
  if (!existsSync(installedMarker)) return true;
  return existsSync(lockFile) && statSync(lockFile).mtimeMs > statSync(installedMarker).mtimeMs;
}

const backendStale = stale(at("backend", ".venv"), at("backend", "uv.lock"));
const frontendStale = stale(
  at("frontend", "node_modules", ".package-lock.json"),
  at("frontend", "package-lock.json"),
);

if (backendStale && !run("uv sync --project backend")) process.exit(1);
if (frontendStale && !run("npm --prefix frontend install")) process.exit(1);
