// Run with: node --test scripts/
import assert from "node:assert/strict";
import { test } from "node:test";
import { decide, readPorts } from "./free-ports.mjs";

const ROOT = "/Users/me/magic-director";

test("an old Imagine Engine server on the port is stopped", () => {
  const action = decide(8000, [{ pid: 77, cwd: `${ROOT}/backend`, command: "python -m app" }], ROOT);
  assert.deepEqual(action, { kind: "stop", pids: [77] });
});

test("the frontend's own vite (cwd = frontend) counts as ours", () => {
  const action = decide(5173, [{ pid: 5, cwd: `${ROOT}/frontend`, command: "node vite" }], ROOT);
  assert.equal(action.kind, "stop");
});

test("another program on the port is never killed; it says what to do", () => {
  const action = decide(8000, [{ pid: 9, cwd: "/Users/me/other-app", command: "python manage.py" }], ROOT);
  assert.equal(action.kind, "blocked");
  assert.match(action.message, /Port 8000 is used by another program/);
  assert.match(action.message, /BACKEND_PORT/);
});

test("a sibling folder whose name starts the same is not ours", () => {
  const action = decide(8000, [{ pid: 9, cwd: `${ROOT}-old/backend`, command: "python -m app" }], ROOT);
  assert.equal(action.kind, "blocked");
});

test("a free port needs nothing", () => {
  assert.deepEqual(decide(5173, [], ROOT), { kind: "free" });
});

test("ports come from .env text with defaults", () => {
  assert.deepEqual(readPorts("BACKEND_PORT=9000\n# FRONTEND_PORT=1\n"), { backend: 9000, frontend: 5173 });
  assert.deepEqual(readPorts(""), { backend: 8000, frontend: 5173 });
});
