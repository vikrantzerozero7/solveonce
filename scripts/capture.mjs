/**
 * High-resolution screenshot helper for docs / slides / demo frames.
 * Drives the locally installed Chrome over the DevTools protocol using
 * Node's built-in WebSocket (Node 22+). No npm dependencies.
 *
 * Usage:
 *   node scripts/capture.mjs <url> <out.png> [width] [height] [waitText] [delayMs] \
 *     [fullPage] [scrollY] [clickText] [afterOut] [waitAfterClick] [delayAfterMs] [scrollAfterY]
 *
 * With clickText, the first screenshot is taken before the click and a second
 * screenshot (afterOut) is taken once waitAfterClick appears (or timeout).
 */
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync, rmSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [, , url, out, w = "1440", h = "900", waitText = "", delayMs = "1200", fullPage = "0", scrollY = "0", clickText = "", afterOut = "", waitAfterClick = "", delayAfterMs = "1200", scrollAfterY = "0"] =
  process.argv;
const width = parseInt(w, 10);
const height = parseInt(h, 10);
const port = 9300 + Math.floor(Math.random() * 400);
const profile = mkdtempSync(join(tmpdir(), "solveonce-chrome-"));

const chromePaths = [
  "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
  "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  "C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe",
];
const chromePath = chromePaths.find((p) => existsSync(p));
if (!chromePath) {
  console.error("Chrome/Edge not found");
  process.exit(1);
}

const chrome = spawn(
  chromePath,
  [
    "--headless=new",
    "--disable-gpu",
    "--hide-scrollbars",
    "--no-first-run",
    "--no-default-browser-check",
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${profile}`,
    `--window-size=${width},${height}`,
    "about:blank",
  ],
  { stdio: "ignore" }
);

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function getTarget() {
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch(`http://127.0.0.1:${port}/json/list`);
      const list = await res.json();
      const page = list.find((t) => t.type === "page");
      if (page && page.webSocketDebuggerUrl) return page.webSocketDebuggerUrl;
    } catch {
      /* not up yet */
    }
    await sleep(200);
  }
  throw new Error("Chrome DevTools endpoint did not start");
}

async function main() {
  const wsUrl = await getTarget();
  const ws = new WebSocket(wsUrl);
  await new Promise((resolve, reject) => {
    ws.addEventListener("open", resolve, { once: true });
    ws.addEventListener("error", reject, { once: true });
  });
  let nextId = 1;
  const pending = new Map();
  ws.addEventListener("message", (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      if (msg.error) reject(new Error(msg.error.message));
      else resolve(msg.result);
    }
  });
  const send = (method, params = {}) =>
    new Promise((resolve, reject) => {
      const id = nextId++;
      pending.set(id, { resolve, reject });
      ws.send(JSON.stringify({ id, method, params }));
    });

  await send("Page.enable");
  await send("Runtime.enable");
  await send("Emulation.setDeviceMetricsOverride", {
    width,
    height,
    deviceScaleFactor: 2,
    mobile: false,
  });
  await send("Page.navigate", { url });

  const evaluate = async (expression) =>
    (await send("Runtime.evaluate", { expression, returnByValue: true })).result?.value;

  const deadline = Date.now() + 25000;
  let ready = false;
  while (Date.now() < deadline) {
    await sleep(350);
    const text = await evaluate("document.body ? document.body.innerText : ''").catch(() => "");
    if (typeof text === "string" && text.trim().length > 40 && (!waitText || text.includes(waitText))) {
      ready = true;
      break;
    }
  }
  if (!ready) console.error("Warning: readiness condition not met, capturing anyway");
  await sleep(parseInt(delayMs, 10));
  const scrollMain = async (y) => {
    await evaluate(
      `(() => { const m = document.querySelector('main[data-testid="stMain"]'); if (m) m.scrollTo(0, ${y}); else window.scrollTo(0, ${y}); return true; })()`
    );
    await sleep(700);
  };
  if (parseInt(scrollY, 10) > 0) await scrollMain(parseInt(scrollY, 10));

  let clip;
  if (fullPage === "1") {
    const metrics = await send("Page.getLayoutMetrics");
    const size = metrics.cssContentSize || metrics.contentSize;
    clip = { x: 0, y: 0, width: size.width, height: size.height, scale: 1 };
    // Grow viewport so lazy content below the fold also renders.
    await send("Emulation.setDeviceMetricsOverride", {
      width,
      height: Math.min(6000, Math.ceil(size.height)),
      deviceScaleFactor: 2,
      mobile: false,
    });
    await sleep(600);
  }

  const shot = await send("Page.captureScreenshot", {
    format: "png",
    captureBeyondViewport: fullPage === "1",
    ...(clip ? { clip } : {}),
  });
  writeFileSync(out, Buffer.from(shot.data, "base64"));
  console.log(`saved ${out}`);

  // Optional: click a button (by visible text) and capture the resulting state.
  if (clickText) {
    const clicked = await evaluate(`(() => {
      const b = [...document.querySelectorAll('button')].find((el) => el.innerText.includes(${JSON.stringify(clickText)}));
      if (!b) return false;
      b.scrollIntoView({ block: 'center' });
      b.click();
      return true;
    })()`);
    if (!clicked) console.error(`Warning: button "${clickText}" not found`);
    else {
      if (waitAfterClick) {
        const dl = Date.now() + 25000;
        let ok = false;
        while (Date.now() < dl) {
          await sleep(350);
          const text = await evaluate("document.body ? document.body.innerText : ''").catch(() => "");
          if (typeof text === "string" && text.includes(waitAfterClick)) { ok = true; break; }
        }
        if (!ok) console.error(`Warning: text "${waitAfterClick}" not seen after click, capturing anyway`);
      }
      await sleep(parseInt(delayAfterMs, 10));
      if (parseInt(scrollAfterY, 10) > 0) await scrollMain(parseInt(scrollAfterY, 10));
      const shot2 = await send("Page.captureScreenshot", { format: "png" });
      const out2 = afterOut || out.replace(/\.png$/i, "_after.png");
      writeFileSync(out2, Buffer.from(shot2.data, "base64"));
      console.log(`saved ${out2}`);
    }
  }
  ws.close();
}

main()
  .catch((err) => {
    console.error(err);
    process.exitCode = 1;
  })
  .finally(async () => {
    await sleep(200);
    try {
      chrome.kill();
    } catch {}
    try {
      rmSync(profile, { recursive: true, force: true });
    } catch {}
  });
