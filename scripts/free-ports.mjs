// Runs before `npm run dev`. If an old Imagine Engine server from this folder still holds
// the backend or frontend port (a terminal closed without Ctrl+C, a crashed run), it is
// stopped so the new one can start. A port held by any OTHER program is never touched:
// we print one line saying what to do and stop.
//
// Uses lsof and ps (macOS and Linux). Where they are missing (Windows) it does nothing.
import { spawnSync } from "node:child_process";
import { existsSync, readFileSync, realpathSync } from "node:fs";
import { dirname, join, sep } from "node:path";
import { fileURLToPath } from "node:url";

/** The ports from .env text, with the same defaults the servers use. */
export function readPorts(envText) {
  const value = (key, fallback) => {
    const match = envText.match(new RegExp(`^\\s*${key}\\s*=\\s*(\\d+)\\s*$`, "m"));
    return match ? Number(match[1]) : fallback;
  };
  return { backend: value("BACKEND_PORT", 8000), frontend: value("FRONTEND_PORT", 5173) };
}

const isInside = (dir, root) => dir === root || dir.startsWith(root.endsWith(sep) ? root : root + sep);

/**
 * What to do about one port, given the processes listening on it.
 * Ours = its working folder is this project (or inside it).
 */
export function decide(port, listeners, root, key = "BACKEND_PORT") {
  if (listeners.length === 0) return { kind: "free" };
  const others = listeners.filter((p) => !p.cwd || !isInside(p.cwd, root));
  if (others.length > 0) {
    const who = others.map((p) => `${p.command || "unknown"} (PID ${p.pid})`).join(", ");
    return {
      kind: "blocked",
      message:
        `Port ${port} is used by another program: ${who}. ` +
        `Close it, or set ${key} in .env to a free port, then run npm run dev again.`,
    };
  }
  return { kind: "stop", pids: listeners.map((p) => p.pid) };
}

function output(command, args) {
  const result = spawnSync(command, args, { encoding: "utf8" });
  return result.status === 0 ? result.stdout : null;
}

function listenersOn(port) {
  const pids = output("lsof", ["-nP", `-iTCP:${port}`, "-sTCP:LISTEN", "-t"]);
  if (!pids) return [];
  return [...new Set(pids.split("\n").filter(Boolean).map(Number))].map((pid) => {
    const cwdLine = (output("lsof", ["-a", "-p", String(pid), "-d", "cwd", "-Fn"]) || "")
      .split("\n")
      .find((line) => line.startsWith("n"));
    let cwd = cwdLine ? cwdLine.slice(1) : "";
    try {
      if (cwd) cwd = realpathSync(cwd);
    } catch {
      /* the folder may be gone; keep the raw path */
    }
    const command = (output("ps", ["-o", "command=", "-p", String(pid)]) || "").trim().slice(0, 80);
    return { pid, cwd, command };
  });
}

const alive = (pid) => {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
};

async function stop(pids) {
  for (const pid of pids) {
    try {
      process.kill(pid, "SIGTERM");
    } catch {
      /* already gone */
    }
  }
  for (let waited = 0; waited < 3000 && pids.some(alive); waited += 100) {
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
  for (const pid of pids.filter(alive)) process.kill(pid, "SIGKILL");
}

async function main() {
  if (spawnSync("lsof", ["-v"]).error) return; // no lsof (e.g. Windows): nothing to check
  const root = realpathSync(join(dirname(fileURLToPath(import.meta.url)), ".."));
  const envPath = join(root, ".env");
  const ports = readPorts(existsSync(envPath) ? readFileSync(envPath, "utf8") : "");
  for (const [port, key] of [[ports.backend, "BACKEND_PORT"], [ports.frontend, "FRONTEND_PORT"]]) {
    const action = decide(port, listenersOn(port), root, key);
    if (action.kind === "blocked") {
      console.error(`\n${action.message}\n`);
      process.exit(1);
    }
    if (action.kind === "stop") {
      await stop(action.pids);
      console.log(`Stopped an old Imagine Engine server on port ${port}.`);
    }
  }
}

if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  await main();
}
