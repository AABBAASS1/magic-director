// Renders the demo provider's clips and first frames into backend/app/providers/demo_clips/.
// Only needed when the scene changes; the results are committed.
//   THREE_DIR=<path to node_modules/three> LABEL_FONT=<a .woff2> node scripts/demo-clips/render.mjs [t]
// Needs playwright, and ffmpeg (FFMPEG=<path> if it is not on the PATH). With a number t from
// 0 to 1 it only writes one still per shot to /tmp/demo-stills, to look at.
import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join, normalize } from "node:path";

const { chromium } = createRequire(import.meta.url)("playwright");
const here = import.meta.dirname;
const out = join(here, "../../backend/app/providers/demo_clips");
const { THREE_DIR, LABEL_FONT, FFMPEG = "ffmpeg" } = process.env;
const FRAMES = 96; // 4 s at 24 fps
const only = process.argv[2];

const server = createServer((request, response) => {
  const path = normalize(new URL(request.url, "http://x").pathname);
  const file =
    path === "/" ? join(here, "scene.html") : path === "/label.woff2" ? LABEL_FONT : join(THREE_DIR, path.replace("/three/", ""));
  try {
    const body = readFileSync(file);
    response.setHeader("content-type", file.endsWith(".js") ? "text/javascript" : file.endsWith(".html") ? "text/html" : "font/woff2");
    response.end(body);
  } catch {
    response.statusCode = 404;
    response.end();
  }
}).listen(0);

const browser = await chromium.launch({
  args: ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});
const page = await browser.newPage({ viewport: { width: 540, height: 960 } });
page.on("pageerror", (error) => console.error(error.message));
await page.goto(`http://localhost:${server.address().port}/`);
await page.waitForFunction("window.ready", null, { timeout: 120_000 });
const draw = async (product, shot, t) =>
  Buffer.from(
    await page.evaluate(
      ([p, s, at]) => {
        window.frame(p, s, at);
        return document.querySelector("canvas").toDataURL("image/jpeg", 0.95).split(",")[1];
      },
      [product, shot, t],
    ),
    "base64",
  );

mkdirSync(out, { recursive: true });
for (const product of ["can", "box"]) {
  for (const shot of ["opening", "middle", "in_use", "closing"]) {
    if (only !== undefined) {
      mkdirSync("/tmp/demo-stills", { recursive: true });
      writeFileSync(`/tmp/demo-stills/${product}-${shot}.jpg`, await draw(product, shot, Number(only)));
      continue;
    }
    const frames = mkdtempSync(join(tmpdir(), "clip-"));
    for (let i = 0; i < FRAMES; i++) {
      writeFileSync(join(frames, `${String(i).padStart(3, "0")}.jpg`), await draw(product, shot, i / (FRAMES - 1)));
    }
    execFileSync(FFMPEG, [
      "-y", "-loglevel", "error", "-framerate", "24", "-i", join(frames, "%03d.jpg"),
      "-c:v", "libx264", "-preset", "slow", "-crf", "21", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
      join(out, `${product}_${shot}.mp4`),
    ]);
    console.log(product, shot);
  }
}
if (only === undefined) {
  for (const product of ["can", "box"]) {
    writeFileSync(join(tmpdir(), `${product}.jpg`), await draw(product, "middle", 0.5));
    execFileSync(FFMPEG, ["-y", "-loglevel", "error", "-i", join(tmpdir(), `${product}.jpg`), join(out, `${product}_first_frame.png`)]);
  }
}
await browser.close();
server.close();
