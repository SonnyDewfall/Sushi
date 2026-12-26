// Renders mock.html to the PNGs beside it, at deviceScaleFactor 2, 1280x800.
//
//   node tool/spikes/io-setup/render.mjs [path/to/sea.jpg]
//
// Run with Node's Playwright. Where `playwright` is not importable from here
// (the container's is global), name its entry point, and its browsers:
//   PLAYWRIGHT_MODULE=/opt/node22/lib/node_modules/playwright/index.mjs \
//   PLAYWRIGHT_BROWSERS_PATH=/opt/pw-browsers node tool/spikes/io-setup/render.mjs
// It fails on any error the page throws. Every request the page makes is
// answered from the repository's tool/ directory, so nothing is served or
// fetched. The Glass skin's sea photo is not on master yet: give its path
// (the desk's skins/sea/sea.jpg, read from its branch) to draw it, or the
// sea is its deep colour, as the desk draws it until the photo arrives.
//
// The committed PNGs were then reduced to 256 colours, to keep them small:
//   python3 -c "import glob; from PIL import Image
//   [Image.open(p).convert('RGB').quantize(256, method=Image.Quantize.FASTOCTREE).save(p, optimize=True) for p in glob.glob('*.png')]"
// (Pillow 13.0.0, in tool/spikes/io-setup/).
import { readFileSync, existsSync } from "node:fs";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const tool = resolve(here, "..", "..");
const sea = process.argv[2];
const { chromium } = await import(process.env.PLAYWRIGHT_MODULE || "playwright");

const TYPES = { ".html": "text/html", ".woff2": "font/woff2", ".jpg": "image/jpeg", ".css": "text/css", ".js": "text/javascript" };
const browser = await chromium.launch();
const page = await browser.newPage({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: 2 });
page.on("pageerror", (e) => { console.error("page error:", e.message); process.exitCode = 1; });
await page.route("http://mock.invalid/**", (route) => {
  const path = decodeURIComponent(new URL(route.request().url()).pathname).replace(/^\//, "");
  let file = join(tool, path);
  if (!existsSync(file) && sea && path.endsWith("skins/sea/sea.jpg")) file = sea;
  if (!existsSync(file)) return route.fulfill({ status: 404, body: "" });
  return route.fulfill({ status: 200, contentType: TYPES[extname(file)] || "application/octet-stream", body: readFileSync(file) });
});

async function fresh() {
  await page.goto("http://mock.invalid/spikes/io-setup/mock.html");
  await page.evaluate(() => document.fonts.ready);
}
async function shot(name) {
  await page.waitForTimeout(150);
  await page.screenshot({ path: join(here, name) });
  console.log(join(here, name));
}
const click = (sel) => page.click(sel);
const pick = (sel, value) => page.selectOption(sel, value);

await fresh();
await shot("io-sonny-glass.png");

await click('[data-optional]');
await shot("io-optional-mic.png");

await fresh();
await pick('[data-amp-mode-pick]', "shared");
await click('[data-input="1"]');
await shot("io-shared-amp.png");

await fresh();
await pick('[data-amp-mode-pick]', "shared");
await pick('[data-shared-amp-role]', "vocal-in");
await click('[data-input="2"]');
await shot("io-shared-amp-input2.png");

await fresh();
await pick('[data-amp-mode-pick]', "shared");
await click('[data-input="2"]');
await shot("io-shared-amp-greyed.png");

await fresh();
await click('[data-input="0"]');
await shot("io-edit-amped-channel.png");

await fresh();
for (let i = 0; i < 4; i++) await click("#add-channel");
await shot("io-refused-inputs.png");

await fresh();
await click("#add-group");
await click('[data-close]');
await click('[data-track-ch="1"]');
await pick('[data-group-pick]', "D");
await click('[data-close]');
await shot("io-refused-outputs.png");

await fresh();
await click('[data-screen="devices"]');
await shot("devices-sonny-id14.png");
await click('[data-device="1"]');
await shot("devices-sonny-rode.png");

await fresh();
await click('[data-input="1"]');
await page.evaluate(() => { const s = document.querySelector("[data-source]"); s.size = 9; s.style.height = "auto"; });
await shot("io-input-dropdown.png");

await fresh();
await click('[data-machine="studio"]');
await shot("io-studio-invented.png");
await click('[data-screen="devices"]');
await shot("devices-studio-invented.png");

await fresh();
await click('[data-skin="rack"]');
await shot("io-sonny-rack.png");

await browser.close();
