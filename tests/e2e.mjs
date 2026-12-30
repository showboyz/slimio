// End-to-end check of the whole site, meant to be run before every deploy:
//   * every tool page (English and Korean) is run in Chrome on generated sample files, and the
//     result is checked: a valid PDF with the right page count and its text still extractable,
//     ZIPs with the right number of files, images with the right pixels and KB range;
//   * every page in the sitemap is opened at phone width and checked for script errors, failed
//     requests, horizontal scrolling and broken internal links.
// It starts its own server on port 3099 with the daily limit lifted, so it never touches the
// live site. Needs Google Chrome; Ghostscript (gs) adds the page-count and text checks.
//
//   npm test                  everything
//   npm test -- merge sign    only tests whose name contains "merge" or "sign"
//   npm test -- --pages       only the sitemap page checks
//   npm test -- --mobile      run the tools at phone size (390×844, touch) instead of desktop
//   npm test -- --live        after a deploy: the server-compression tests and the page checks
//                             against https://pdfslimio.com (uses 6 of the day's operations;
//                             analytics are blocked, so nothing is counted as a visit)
import { chromium } from "playwright-core";
import { spawn, spawnSync } from "child_process";
import fs from "fs";
import os from "os";
import path from "path";
import { fileURLToPath } from "url";

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), "..");
const PORT = 3099;
const args0 = process.argv.slice(2);
const LIVE = args0.includes("--live");
const BASE = LIVE ? "https://pdfslimio.com" : `http://localhost:${PORT}`;
const TMP = fs.mkdtempSync(path.join(os.tmpdir(), "slimio-e2e-"));
const args = args0;
const onlyPages = args.includes("--pages");
const MOBILE = args.includes("--mobile");
const filters = args.filter((a) => !a.startsWith("--"));
const HAS_GS = spawnSync("gs", ["--version"]).status === 0;

// ------------------------------------------------------------------ helpers

const KB = (s) => Math.round(s / 100) / 10 + "KB";

function pdfCheck(bytes, { pages, text, rotate } = {}) {
  if (String.fromCharCode(...bytes.subarray(0, 5)) !== "%PDF-") return "not a PDF";
  if (!HAS_GS) return null;
  const f = path.join(TMP, "check.pdf");
  fs.writeFileSync(f, bytes);
  const n = spawnSync("gs", ["-q", "-dNODISPLAY", "-dNOSAFER", "-c", `(${f}) (r) file runpdfbegin pdfpagecount = quit`]);
  const count = parseInt(String(n.stdout).trim(), 10);
  if (!(count > 0)) return "Ghostscript can't read it: " + String(n.stderr).slice(0, 120);
  if (pages && count !== pages) return `${count} pages, expected ${pages}`;
  if (rotate !== undefined) {
    const r = spawnSync("gs", ["-q", "-dNODISPLAY", "-dNOSAFER", "-c", `(${f}) (r) file runpdfbegin 1 pdfgetpage /Rotate knownoget { = } { 0 = } ifelse quit`]);
    if (parseInt(String(r.stdout), 10) !== rotate) return `page 1 is rotated ${String(r.stdout).trim()}°, expected ${rotate}°`;
  }
  if (text) {
    const t = spawnSync("gs", ["-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=txtwrite", "-sOutputFile=-", f]);
    // Chrome 159 (Skia/PDF m159, 2026-12) prints the fixtures with spaces that Ghostscript reads as U+0001,
    // already in the untouched file, so control characters count as spaces here
    const got = String(t.stdout).replace(/[\s\u0000-\u001f]+/g, "");
    for (const w of text) if (!got.includes(w.replace(/\s+/g, ""))) return `text "${w}" not found after processing`;
  }
  return null;
}

// page 1 drawn small, to tell whether something was added to it
function render(bytes) {
  const f = path.join(TMP, "render.pdf");
  fs.writeFileSync(f, bytes);
  return String(spawnSync("gs", ["-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pnggray", "-r40", "-dFirstPage=1", "-dLastPage=1", "-sOutputFile=-", f]).stdout.toString("base64"));
}

// page 1 as raw grey pixels (0 = black)
function grayPage(bytes, res) {
  const f = path.join(TMP, "gray.pdf");
  fs.writeFileSync(f, bytes);
  const out = spawnSync("gs", ["-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pgmraw", `-r${res}`, "-dFirstPage=1", "-dLastPage=1", "-sOutputFile=-", f]).stdout;
  const m = out.toString("latin1", 0, 200).match(/^P5\s+(?:#[^\n]*\n\s*)*(\d+)\s+(\d+)\s+255\s/);   // Ghostscript adds a comment line
  return { w: +m[1], h: +m[2], px: out.subarray(m[0].length) };
}

function zipCount(bytes) {
  if (bytes[0] !== 0x50 || bytes[1] !== 0x4b) return -1;
  let n = 0;
  for (let i = 0; i < bytes.length - 3; i++) if (bytes[i] === 0x50 && bytes[i + 1] === 0x4b && bytes[i + 2] === 1 && bytes[i + 3] === 2) n++;
  return n;
}

function imageSize(b) {
  if (b[0] === 0x89 && b[1] === 0x50) return { type: "png", w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
  if (b[0] === 0xff && b[1] === 0xd8) {
    for (let i = 2; i < b.length - 9;) {
      if (b[i] !== 0xff) { i++; continue; }
      const m = b[i + 1], len = b.readUInt16BE(i + 2);
      if (m >= 0xc0 && m <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(m)) return { type: "jpeg", w: b.readUInt16BE(i + 7), h: b.readUInt16BE(i + 5) };
      i += 2 + len;
    }
  }
  if (b.toString("ascii", 0, 4) === "RIFF" && b.toString("ascii", 8, 12) === "WEBP") {
    const c = b.toString("ascii", 12, 16);
    if (c === "VP8X") return { type: "webp", w: 1 + b.readUIntLE(24, 3), h: 1 + b.readUIntLE(27, 3) };
    if (c === "VP8L") { const v = b.readUInt32LE(21); return { type: "webp", w: 1 + (v & 0x3fff), h: 1 + ((v >> 14) & 0x3fff) }; }
    if (c === "VP8 ") return { type: "webp", w: b.readUInt16LE(26) & 0x3fff, h: b.readUInt16LE(28) & 0x3fff };
  }
  return null;
}

// "50KB" / "20-50KB" / "10-20" (signature menu, KB) / "1MB" -> byte limits. Like the tools, the
// minimum counts 1KB as 1,024 bytes and the maximum as 1,000, so a file passes either reading.
function kbRange(s) {
  const m = String(s).match(/^(?:(\d+)-)?(\d+)(KB|MB)?$/i);
  if (!m) return null;
  const unit = (m[3] || "KB").toUpperCase() === "MB" ? 1e6 : 1e3;
  return { min: m[1] ? +m[1] * 1024 : 0, max: +m[2] * unit };
}

function objectLiteral(file, name) {
  const src = fs.readFileSync(path.join(ROOT, "public", file), "utf8");
  const m = src.match(new RegExp(`const ${name} = (\\{[\\s\\S]*?\\n?\\});`));
  return new Function("return " + m[1])();
}

// ------------------------------------------------------------------ sample files

async function makeFixtures(browser) {
  const p = await browser.newPage();
  // a photo-like JPEG: smooth shapes plus sensor-style noise, so it compresses like a real photo
  const jpeg = async (w, h, q) => Buffer.from(await p.evaluate(async ([w, h, q]) => {
    const c = new OffscreenCanvas(w, h), x = c.getContext("2d");
    const g = x.createLinearGradient(0, 0, w, h); g.addColorStop(0, "#d9cbb5"); g.addColorStop(1, "#6d5a48");
    x.fillStyle = g; x.fillRect(0, 0, w, h);
    x.fillStyle = "#e8c4a8"; x.beginPath(); x.ellipse(w / 2, h * 0.4, w * 0.22, h * 0.24, 0, 0, 7); x.fill();
    x.fillStyle = "#2b2b2b"; x.font = `${Math.round(w / 18)}px serif`;
    for (let i = 0; i < 6; i++) x.fillText("SlimIO sample text line " + i, w * 0.08, h * (0.72 + i * 0.045));
    const d = x.getImageData(0, 0, w, h), a = d.data;
    for (let i = 0; i < a.length; i += 4) { const n = (Math.random() - 0.5) * 34; a[i] += n; a[i + 1] += n; a[i + 2] += n; }
    x.putImageData(d, 0, 0);
    const b = await c.convertToBlob({ type: "image/jpeg", quality: q });
    return Array.from(new Uint8Array(await b.arrayBuffer()));
  }, [w, h, q]));
  const photo = await jpeg(3024, 4032, 0.9);
  fs.writeFileSync(path.join(TMP, "photo.jpg"), photo);
  const photo2 = await jpeg(1600, 1200, 0.85);
  fs.writeFileSync(path.join(TMP, "photo2.jpg"), photo2);
  // the same landscape pixels with an EXIF tag saying "turn 90° clockwise", as phones store portrait shots
  const tiff = Buffer.from([0x4d, 0x4d, 0, 0x2a, 0, 0, 0, 8, 0, 1, 0x01, 0x12, 0, 3, 0, 0, 0, 1, 0, 6, 0, 0, 0, 0, 0, 0]);
  const exif = Buffer.concat([Buffer.from("Exif\0\0", "binary"), tiff]);
  fs.writeFileSync(path.join(TMP, "sideways.jpg"), Buffer.concat([photo2.subarray(0, 2),
    Buffer.from([0xff, 0xe1, (exif.length + 2) >> 8, (exif.length + 2) & 255]), exif, photo2.subarray(2)]));
  // a faded till receipt, small on a dark table: "Make faded text clearer" used to turn its print white
  fs.writeFileSync(path.join(TMP, "faded.jpg"), Buffer.from(await p.evaluate(async () => {
    const c = new OffscreenCanvas(3024, 4032), x = c.getContext("2d");
    x.fillStyle = "#6d5440"; x.fillRect(0, 0, 3024, 4032);
    x.fillStyle = "#eeebe4"; x.fillRect(1062, 666, 900, 2700);
    x.fillStyle = "#b5b0a6"; x.font = "56px monospace";
    for (let i = 0; i < 24; i++) x.fillText(`ITEM ${i + 1}   1,234`, 1120, 900 + i * 100);
    const d = x.getImageData(0, 0, 3024, 4032), a = d.data;
    for (let i = 0; i < a.length; i += 4) { const n = (Math.random() - 0.5) * 18; a[i] += n; a[i + 1] += n; a[i + 2] += n; }
    x.putImageData(d, 0, 0);
    const b = await c.convertToBlob({ type: "image/jpeg", quality: 0.88 });
    return Array.from(new Uint8Array(await b.arrayBuffer()));
  })));
  // a receipt lying 6° crooked on a dark table, the way phone photos of receipts usually look
  fs.writeFileSync(path.join(TMP, "tilted.jpg"), Buffer.from(await p.evaluate(async () => {
    const c = new OffscreenCanvas(3024, 4032), x = c.getContext("2d");
    x.fillStyle = "#4a3b2e"; x.fillRect(0, 0, 3024, 4032);
    x.translate(1512, 2016); x.rotate(6 * Math.PI / 180);
    x.fillStyle = "#f2efe8"; x.fillRect(-500, -1500, 1000, 3000);
    x.fillStyle = "#858585"; x.font = "60px monospace";   // grey print, so only the table counts as dark below
    for (let i = 0; i < 26; i++) x.fillText(`ITEM ${i + 1}   1,234`, -430, -1350 + i * 110);
    x.setTransform(1, 0, 0, 1, 0, 0);
    const d = x.getImageData(0, 0, 3024, 4032), a = d.data;
    for (let i = 0; i < a.length; i += 4) { const n = (Math.random() - 0.5) * 18; a[i] += n; a[i + 1] += n; a[i + 2] += n; }
    x.putImageData(d, 0, 0);
    const b = await c.convertToBlob({ type: "image/jpeg", quality: 0.88 });
    return Array.from(new Uint8Array(await b.arrayBuffer()));
  })));
  // an iPhone-style HEIC photo (Chrome can't open these itself); only where macOS sips can make one
  spawnSync("sips", ["-s", "format", "heic", path.join(TMP, "photo2.jpg"), "--out", path.join(TMP, "photo.heic")], { stdio: "ignore" });
  fs.writeFileSync(path.join(TMP, "notes.txt"), "not a picture");
  fs.writeFileSync(path.join(TMP, "photo.pdf"), jpegPdf([photo, await jpeg(2480, 3508, 0.9)]));
  // three different phone-size photos: well over 10MB, but 10MB has room for much more than 150 dpi
  fs.writeFileSync(path.join(TMP, "photos3.pdf"), jpegPdf([photo, await jpeg(3024, 4032, 0.9), await jpeg(3024, 4032, 0.9)]));
  const sig = Buffer.from(await p.evaluate(async () => {
    const c = new OffscreenCanvas(1400, 520), x = c.getContext("2d");
    x.fillStyle = "#f4f2ec"; x.fillRect(0, 0, 1400, 520);
    x.fillStyle = "#151515"; x.font = "italic 190px 'Snell Roundhand', 'Apple Chancery', cursive";
    x.fillText("J. Rivera", 120, 330);
    const b = await c.convertToBlob({ type: "image/png" });
    return Array.from(new Uint8Array(await b.arrayBuffer()));
  }));
  fs.writeFileSync(path.join(TMP, "sig.png"), sig);
  // a red name seal stamped over a printed form, photographed under uneven light
  fs.writeFileSync(path.join(TMP, "stamp.jpg"), Buffer.from(await p.evaluate(async () => {
    const c = new OffscreenCanvas(2000, 1500), x = c.getContext("2d");
    const g = x.createRadialGradient(700, 500, 100, 1000, 750, 1400); g.addColorStop(0, "#f4f1ea"); g.addColorStop(1, "#c4beb1");
    x.fillStyle = g; x.fillRect(0, 0, 2000, 1500);
    x.fillStyle = "#262626"; x.font = "44px sans-serif";
    for (let i = 0; i < 10; i++) x.fillText("신청인 성명 SlimIO sample line " + i + "      (인)", 140, 200 + i * 120);
    x.strokeStyle = x.fillStyle = "rgba(214, 35, 47, 0.85)"; x.lineWidth = 22;
    x.beginPath(); x.arc(1000, 760, 250, 0, 7); x.stroke();
    x.font = "bold 150px sans-serif"; x.textAlign = "center"; x.textBaseline = "middle";
    [["홍", 1080, 680], ["길", 1080, 860], ["동", 920, 680], ["인", 920, 860]].forEach(([t, cx, cy]) => x.fillText(t, cx, cy));
    const d = x.getImageData(0, 0, 2000, 1500), a = d.data;
    for (let i = 0; i < a.length; i += 4) { const n = (Math.random() - 0.5) * 20; a[i] += n; a[i + 1] += n; a[i + 2] += n; }
    x.putImageData(d, 0, 0);
    const b = await c.convertToBlob({ type: "image/jpeg", quality: 0.88 });
    return Array.from(new Uint8Array(await b.arrayBuffer()));
  })));
  // a whole A4 page scanned at 300 dpi (2480×3508) with a 15 mm stamp (about 177 px across) over "(인)"
  fs.writeFileSync(path.join(TMP, "stamp-a4.jpg"), Buffer.from(await p.evaluate(async () => {
    const c = new OffscreenCanvas(2480, 3508), x = c.getContext("2d");
    x.fillStyle = "#f8f6f0"; x.fillRect(0, 0, 2480, 3508);
    x.fillStyle = "#222"; x.font = "60px sans-serif";
    for (let i = 0; i < 20; i++) x.fillText("위 임 장 sample line " + i, 260, 400 + i * 120);
    x.font = "64px sans-serif"; x.fillText("위임인 성명  홍 길 동   (인)", 1000, 3000);
    x.strokeStyle = x.fillStyle = "rgba(214, 35, 47, 0.85)"; x.lineWidth = 12;
    x.beginPath(); x.arc(1880, 2980, 88, 0, 7); x.stroke();
    x.font = "bold 56px sans-serif"; x.textAlign = "center"; x.textBaseline = "middle";
    [["홍", 1910, 2950], ["길", 1910, 3012], ["동", 1850, 2950], ["인", 1850, 3012]].forEach(([t, cx, cy]) => x.fillText(t, cx, cy));
    const d = x.getImageData(0, 0, 2480, 3508), a = d.data;
    for (let i = 0; i < a.length; i += 4) { const n = (Math.random() - 0.5) * 12; a[i] += n; a[i + 1] += n; a[i + 2] += n; }
    x.putImageData(d, 0, 0);
    const b = await c.convertToBlob({ type: "image/jpeg", quality: 0.88 });
    return Array.from(new Uint8Array(await b.arrayBuffer()));
  })));
  // a blue office rubber stamp on blank paper: "Clean red" (the default) finds no red ink here
  fs.writeFileSync(path.join(TMP, "stamp-blue.jpg"), Buffer.from(await p.evaluate(async () => {
    const c = new OffscreenCanvas(1600, 1200), x = c.getContext("2d");
    const g = x.createRadialGradient(600, 400, 80, 800, 600, 1100); g.addColorStop(0, "#f6f4ef"); g.addColorStop(1, "#d2ccc0");
    x.fillStyle = g; x.fillRect(0, 0, 1600, 1200);
    x.strokeStyle = x.fillStyle = "rgba(40, 60, 170, 0.85)"; x.lineWidth = 14;
    x.strokeRect(500, 420, 600, 360);
    x.font = "bold 90px sans-serif"; x.textAlign = "center"; x.textBaseline = "middle";
    x.fillText("주식회사", 800, 540); x.fillText("슬림아이오", 800, 660);
    const d = x.getImageData(0, 0, 1600, 1200), a = d.data;
    for (let i = 0; i < a.length; i += 4) { const n = (Math.random() - 0.5) * 16; a[i] += n; a[i + 1] += n; a[i + 2] += n; }
    x.putImageData(d, 0, 0);
    const b = await c.convertToBlob({ type: "image/jpeg", quality: 0.88 });
    return Array.from(new Uint8Array(await b.arrayBuffer()));
  })));
  spawnSync("sips", ["-s", "format", "heic", path.join(TMP, "sig.png"), "--out", path.join(TMP, "sig.heic")], { stdio: "ignore" });
  // a 3-page text PDF with English and Korean, printed by Chrome like "Save as PDF"
  const para = "New sign-ups grew steadily this quarter. 이번 분기에는 신규 가입자가 꾸준히 늘었고 작성한 문서를 보강했다. ";
  await p.setContent(`<style>body{font:13pt/1.6 sans-serif}section{page-break-after:always}</style>` +
    [1, 2, 3].map((n) => `<section><h1>Test page ${n}</h1><p>${para.repeat(12)}</p></section>`).join(""));
  fs.writeFileSync(path.join(TMP, "text.pdf"), await p.pdf({ format: "A4" }));
  await p.setContent(`<style>body{font:13pt/1.6 sans-serif}</style><h1>Test page 1</h1><p>${para}</p>`);
  fs.writeFileSync(path.join(TMP, "one.pdf"), await p.pdf({ format: "A4" }));
  // issued certificates: one that needs a password to open, one that opens but has editing locked
  // (the password one has photos, so it's over the size targets and really goes to the server)
  if (HAS_GS) for (const [name, lock, src] of [["password.pdf", "-sUserPassword=030301", "photo.pdf"], ["locked.pdf", "-dPermissions=-3904", "text.pdf"],
                                          ["password-text.pdf", "-sUserPassword=030301", "text.pdf"]])
    spawnSync("gs", ["-q", "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite", "-sOwnerPassword=owner", lock, "-dEncryptionR=3", "-dKeyLength=128",
      "-dPassThroughJPEGImages=true", "-sOutputFile=" + path.join(TMP, name), path.join(TMP, src)]);
  await p.close();
}

// one JPEG per page, embedded as-is (like a phone's "photos to PDF")
function jpegPdf(jpegs) {
  const objs = [], pages = [];
  const add = (o) => objs.push(o) && objs.length;
  const cat = add(null), pg = add(null);
  for (const j of jpegs) {
    const { w, h } = imageSize(j), W = 612, H = Math.round((612 * h) / w);
    const im = add(Buffer.concat([Buffer.from(`<< /Type /XObject /Subtype /Image /Width ${w} /Height ${h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${j.length} >>\nstream\n`), j, Buffer.from("\nendstream")]));
    const cs = `q ${W} 0 0 ${H} 0 0 cm /Im0 Do Q`;
    const c = add(Buffer.from(`<< /Length ${cs.length} >>\nstream\n${cs}\nendstream`));
    pages.push(add(Buffer.from(`<< /Type /Page /Parent ${pg} 0 R /MediaBox [0 0 ${W} ${H}] /Resources << /XObject << /Im0 ${im} 0 R >> >> /Contents ${c} 0 R >>`)));
  }
  objs[cat - 1] = Buffer.from(`<< /Type /Catalog /Pages ${pg} 0 R >>`);
  objs[pg - 1] = Buffer.from(`<< /Type /Pages /Kids [${pages.map((p) => p + " 0 R").join(" ")}] /Count ${pages.length} >>`);
  const parts = [Buffer.from("%PDF-1.4\n")], offs = [];
  let len = parts[0].length;
  objs.forEach((o, i) => { const b = Buffer.concat([Buffer.from(`${i + 1} 0 obj\n`), o, Buffer.from("\nendobj\n")]); offs.push(len); parts.push(b); len += b.length; });
  parts.push(Buffer.from(`xref\n0 ${objs.length + 1}\n0000000000 65535 f \n` + offs.map((o) => String(o).padStart(10, "0") + " 00000 n \n").join("") +
    `trailer\n<< /Size ${objs.length + 1} /Root ${cat} 0 R >>\nstartxref\n${len}\n%%EOF\n`));
  return Buffer.concat(parts);
}

// ------------------------------------------------------------------ page plumbing

async function open(browser, url, { mobile = false } = {}) {
  const ctx = await browser.newContext(mobile ? { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true } : { viewport: { width: 1280, height: 900 } });
  await ctx.route(/cloud\.umami\.is|cloudflareinsights|googlesyndication/, (r) => r.abort());
  // pdf.js, pdf-lib and JSZip are served from /vendor; a page still loading them from cdnjs fails here
  await ctx.route(/cdnjs\.cloudflare\.com/, (r) => r.abort());
  await ctx.addInitScript(() => {
    window.__ev = [];
    Object.defineProperty(window, "umami", { value: { track: (n, p) => window.__ev.push([n, p]) } });
  });
  const p = await ctx.newPage();
  const problems = [];
  p.on("pageerror", (e) => problems.push("script error: " + e.message));
  p.on("console", (m) => { if (m.type() === "error" && !/ERR_FAILED|net::/.test(m.text())) problems.push("console: " + m.text().slice(0, 160)); });
  p.on("response", (r) => { if (r.url().startsWith(BASE) && r.status() >= 400) problems.push(`HTTP ${r.status()} ${r.url().slice(BASE.length)}`); });
  await p.goto(BASE + url, { waitUntil: "networkidle" });
  p.problems = problems;
  p.close2 = () => ctx.close();
  return p;
}

// Click #go (or `go`) and wait for the download link or an error message.
async function runTool(p, { go = "#go", done = "#dl", timeout = 120000 } = {}) {
  await p.waitForSelector(go + ":not([disabled])", { timeout: 30000 });
  // On a phone the button is usually tapped at the bottom of the screen; the result must still
  // end up on screen (it used to appear below the fold, and people tapped the button again).
  if (MOBILE) await p.evaluate((go) => { const r = document.querySelector(go).getBoundingClientRect(); scrollBy(0, r.bottom - innerHeight + 10); }, go);
  await p.click(go);
  await p.waitForFunction(([done]) => {
    const err = document.querySelector("#error");
    if (err && err.offsetParent !== null && err.textContent.trim()) return true;
    const d = document.querySelector(done);
    return !!d && d.offsetParent !== null;
  }, [done], { timeout });
  const err = await p.$eval("#error", (e) => (e.offsetParent !== null ? e.textContent.trim() : "")).catch(() => "");
  if (err) throw new Error("tool showed an error: " + err);
  if (MOBILE) {
    await p.waitForTimeout(800);   // smooth scroll
    const off = await p.$eval(done, (d) => { const r = d.getBoundingClientRect(); return r.top < 0 || r.bottom > innerHeight ? `top ${Math.round(r.top)} of ${innerHeight}` : ""; });
    if (off) throw new Error("download button is off screen after the run: " + off);
  }
}

// Photo pages: the ID photo pages (data-live) make the photo as soon as it's added and remake it
// after every change, with no button; the others have a button. Either way, wait for a result
// that matches the current settings.
async function photoResult(p) {
  if (await p.isVisible("#go")) return runTool(p, { done: "#result a[download], #result .warn" });
  await p.waitForFunction(() => {
    const err = document.querySelector("#error");
    if (err && err.offsetParent !== null && err.textContent.trim()) return true;
    const r = document.querySelector("#result");
    return r.offsetParent !== null && !r.classList.contains("busy") && !!r.querySelector("a[download], .warn");
  }, null, { timeout: 60000 });
  const err = await p.$eval("#error", (e) => (e.offsetParent !== null ? e.textContent.trim() : "")).catch(() => "");
  if (err) throw new Error("tool showed an error: " + err);
}

async function download(p, sel = "#dl") {
  const [dl] = await Promise.all([p.waitForEvent("download", { timeout: 60000 }), p.click(sel)]);
  return { bytes: fs.readFileSync(await dl.path()), name: dl.suggestedFilename() };
}

async function select(p, sel, value) {
  await p.selectOption(sel, value);
  await p.dispatchEvent(sel, "change");
}

// ------------------------------------------------------------------ the tool tests

const F = (n) => path.join(TMP, n);
const TEXT = ["Test page 1", "가입자가", "작성한"];   // must survive every PDF tool

function toolTests() {
  const T = [];
  const both = (page, name, fn) => { for (const pre of ["", "/ko"]) T.push({ name: `${pre || "/en"}/${page} ${name}`.replace("/en/", "/"), url: `${pre}/${page}`, fn }); };

  both("", "sharp mode keeps text, shrinks photos", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf")); await runTool(p);
    let r = await download(p); let e = pdfCheck(r.bytes, { pages: 3, text: TEXT }); if (e) return e;
    await p.reload({ waitUntil: "networkidle" });
    await p.setInputFiles("#pdf", F("photo.pdf")); await runTool(p);
    r = await download(p);
    if (r.bytes.length > fs.statSync(F("photo.pdf")).size * 0.3) return "photo PDF only shrank to " + KB(r.bytes.length);
    return pdfCheck(r.bytes, { pages: 2 });
  });
  both("", "server down: falls back to the browser", async (p) => {
    p.expected = /502/;
    await p.route("**/api/compress", (r) => r.fulfill({ status: 502, contentType: "text/html", body: "<html>Bad gateway</html>" }));
    await p.setInputFiles("#pdf", F("photo.pdf")); await runTool(p);
    const fell = await p.evaluate(() => window.__ev.some((e) => e[0] === "error" && e[1].kind === "fallback"));
    if (!fell) return "no fallback recorded";
    await p.evaluate(() => { window.__ev = window.__ev.filter((e) => e[1]?.kind !== "fallback"); });   // expected here
    return pdfCheck((await download(p)).bytes, { pages: 2 });
  });
  both("", "a broken PDF shows a message, not a crash", async (p) => {
    p.expected = /InvalidPDF|Invalid PDF/;
    await p.setInputFiles("#pdf", { name: "broken.pdf", mimeType: "application/pdf", buffer: Buffer.from("%PDF-1.4\nthis is not really a pdf\n%%EOF") });
    await select(p, "#mode", "browser");
    await p.click("#go");
    await p.waitForFunction(() => document.querySelector("#error")?.offsetParent !== null || document.querySelector("#dl")?.offsetParent !== null, null, { timeout: 30000 });
    return (await p.$eval("#error", (e) => e.offsetParent !== null)) ? null : "no error message for a broken file";
  });
  // Lock messages end with a link to Unlock PDF, in the page's language.
  const unlockLink = async (p) => {
    const h = await p.$eval("#error a.unlock-link", (a) => a.getAttribute("href")).catch(() => "");
    const want = (p.url().includes("/ko/") ? "/ko/" : "/") + "unlock-pdf.html";
    return h === want ? null : h ? "the Unlock PDF link goes to " + h : "no link to Unlock PDF";
  };
  // A PDF that needs a password used to come back from the server as a blank page, shown as "−94%".
  const shownError = async (p) => {
    await p.waitForFunction(() => document.querySelector("#error")?.offsetParent !== null || document.querySelector("#dl")?.offsetParent !== null, null, { timeout: 60000 });
    return p.$eval("#error", (e) => (e.offsetParent !== null ? e.textContent.trim() : ""));
  };
  for (const page of ["", "compress-pdf-to-300kb.html"]) both(page, "a PDF that needs a password says so, no blank file", async (p) => {
    if (!HAS_GS) return null;
    p.expected = /422|password/i;
    await p.setInputFiles("#pdf", F("password.pdf")); await p.click("#go");
    const msg = await shownError(p);
    if (!/needs a password|암호가 필요한/.test(msg)) return msg ? "message: " + msg : "a download was offered";
    return unlockLink(p);
  });
  // Editing-locked PDFs gave pdf-lib's English "is encrypted ... ignoreEncryption" and used up a turn.
  for (const [page, setup] of [
    ["merge.html", (p) => p.setInputFiles("#pdfs", [F("locked.pdf"), F("text.pdf")])],
    ["split.html", (p) => p.setInputFiles("#pdf", F("locked.pdf"))],
    ["rotate.html", (p) => p.setInputFiles("#pdf", F("locked.pdf"))],
    ["delete-pages.html", async (p) => { await p.setInputFiles("#pdf", F("locked.pdf")); await p.fill("#pages", "1"); }],
    ["add-page-numbers.html", (p) => p.setInputFiles("#pdf", F("locked.pdf"))],
    ["watermark.html", (p) => p.setInputFiles("#pdf", F("locked.pdf"))],
    ["organize.html", (p) => p.setInputFiles("#pdf", F("locked.pdf"))],
  ]) both(page, "an editing-locked PDF says so and uses no turn", async (p) => {
    if (!HAS_GS) return null;
    p.expected = /is encrypted/;
    let used = 0;
    p.on("request", (r) => { if (r.url().includes("/api/consume")) used++; });
    await setup(p);
    await p.waitForTimeout(800);
    if (!(await p.isVisible("#error")) && await p.isEnabled("#go")) await p.click("#go");
    const msg = await shownError(p);
    if (!/is locked|편집 제한이 걸린/.test(msg)) return msg ? "message: " + msg : "a download was offered";
    return used ? "it used up one of the day's turns" : unlockLink(p);
  });
  // One bad file in a pick used to stop the rest of the pick from being added (and the list wasn't redrawn).
  both("merge.html", "a rejected file doesn't drop the rest of the pick", async (p) => {
    if (!HAS_GS) return null;
    p.expected = /is encrypted/;
    await p.setInputFiles("#pdfs", [F("locked.pdf"), F("text.pdf"), F("photo.pdf")]);
    await p.waitForFunction(() => document.querySelectorAll("#filelist li").length === 2, null, { timeout: 10000 }).catch(() => {});
    const names = await p.$$eval("#filelist li", (l) => l.map((li) => li.textContent));
    if (names.length !== 2) return `${names.length} files in the list, expected text.pdf and photo.pdf`;
    if (!(await p.isVisible("#error"))) return "no message about the locked file";
    await runTool(p).catch(() => {});   // the message about the locked file is still up, so check the result directly
    await p.waitForSelector("#dl", { state: "visible", timeout: 60000 });
    return pdfCheck((await download(p)).bytes, { pages: 5 });
  });
  // People drop photos on PDF tools: they get a link to the tool that takes photos.
  for (const [page, href] of [["", "compress-image.html"], ["compress-pdf-to-300kb.html", "compress-image.html?target=300KB"],
                              ["merge.html", "jpg-to-pdf.html"]])
    both(page, "a photo gets a link to the photo tool", async (p) => {
      await p.setInputFiles(page === "merge.html" ? "#pdfs" : "#pdf", F("photo.jpg"));
      const a = await p.waitForSelector("#error a", { timeout: 5000 }).catch(() => null);
      if (!a) return "no link in the error message";
      const h = await a.getAttribute("href");
      return h.endsWith("/" + href) ? null : "the link goes to " + h;
    });
  both("rotate.html", "a PDF with no proper file type still opens", async (p) => {
    // Playwright fills in an empty type from the name, so test the other case apps send
    await p.setInputFiles("#pdf", { name: "scan.pdf", mimeType: "application/octet-stream", buffer: fs.readFileSync(F("text.pdf")) });
    if (await p.evaluate(() => document.querySelector("#pdf").files[0].type) !== "application/octet-stream") return "test file got a type";
    await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 3 });
  });
  for (const lv of ["balanced", "small", "pages"]) both("", `private mode, ${lv}`, async (p) => {
    await p.setInputFiles("#pdf", F(lv === "pages" ? "text.pdf" : "photo.pdf"));
    await select(p, "#mode", "browser"); await select(p, "#blevel", lv);
    await runTool(p);
    const r = await download(p);
    return pdfCheck(r.bytes, lv === "pages" ? { pages: 3 } : { pages: 2 });
  });
  for (const t of ["50kb", "100kb", "200kb", "300kb", "500kb", "1mb", "2mb"]) both(`compress-pdf-to-${t}.html`, "fits the target", async (p) => {
    await p.setInputFiles("#pdf", F("photo.pdf")); await runTool(p);
    const r = await download(p), lim = kbRange(t.toUpperCase());
    if (r.bytes.length > lim.max) return `result ${KB(r.bytes.length)} is over ${t}`;
    return pdfCheck(r.bytes, { pages: 2 });
  });
  // English only (the IRCC limit): no Korean twin
  T.push({ name: "/compress-pdf-to-4mb.html fits the target", url: "/compress-pdf-to-4mb.html", fn: async (p) => {
    if (await p.$eval("#target", (s) => s.value) !== "4MB") return "the target is not 4MB";
    await p.setInputFiles("#pdf", F("photo.pdf")); await runTool(p);
    const r = await download(p);
    if (r.bytes.length > kbRange("4MB").max) return `result ${KB(r.bytes.length)} is over 4MB`;
    return pdfCheck(r.bytes, { pages: 2 });
  } });
  // Below 1MB the server went straight to 72 dpi, which smudged a scan's small print though
  // 150 dpi fit the limit.
  both("compress-pdf-to-500kb.html", "keeps 150 dpi when 500KB has room", async (p) => {
    let dpi = null;
    p.on("response", async (r) => { if (r.url().includes("/api/compress")) dpi = (await r.json().catch(() => ({}))).dpi || 72; });
    await p.setInputFiles("#pdf", F("photo.pdf")); await runTool(p);
    const r = await download(p);
    if (r.bytes.length > 500e3) return `result ${KB(r.bytes.length)} is over 500KB`;
    if (dpi !== 150) return `server went down to ${dpi} dpi though 500KB had room (result ${KB(r.bytes.length)})`;
    return pdfCheck(r.bytes, { pages: 2 });
  });
  both("compress-pdf-for-email.html", "keeps more than 150 dpi when 10MB has room", async (p) => {
    let dpi = null;
    p.on("response", async (r) => { if (r.url().includes("/api/compress")) dpi = (await r.json().catch(() => ({}))).dpi || 150; });
    const inSize = fs.statSync(F("photos3.pdf")).size;
    if (inSize <= 10e6) return `fixture is only ${KB(inSize)}`;
    await p.setInputFiles("#pdf", F("photos3.pdf")); await runTool(p);
    const r = await download(p);
    if (r.bytes.length > 10e6) return `result ${KB(r.bytes.length)} is over 10MB`;
    if (!(dpi > 150)) return `server went down to ${dpi} dpi though the limit had room (result ${KB(r.bytes.length)})`;
    return pdfCheck(r.bytes, { pages: 3 });
  });
  // One time budget per compress request (Cloudflare answers 524 after 100 s): a pass past it is
  // cut and the smallest finished pass is sent (partial), or a JSON 500 sends the page to browser
  // mode — never a hang. Until 11/28 every pass had its own 60 s ("gs exit null" / 524 in Umami).
  // A second server gets a budget of about 60% of what the full run takes here.
  T.push({ name: "/api/compress answers within its time budget", url: "/", fn: async () => {
    const body = fs.readFileSync(F("photos3.pdf"));
    const post = async (base, b = body, target = 300e3) => {
      const t = Date.now();
      const r = await fetch(base + "/api/compress", { method: "POST", body: b,
        headers: { "X-Level": target >= 1e6 ? "ebook" : "screen", "X-Target": String(target), "X-Device": "budget-test" } });
      return { status: r.status, j: await r.json().catch(() => ({})), ms: Date.now() - t };
    };
    const full = await post(BASE);   // 300KB: 150 → 120 → 100 dpi, then screen
    if (full.status !== 200) return `full run: HTTP ${full.status} ${full.j.error || ""}`;
    const budget = Math.max(2100, Math.round(full.ms * 0.6)), port = PORT + 1, base = `http://127.0.0.1:${port}`;
    let log = "";
    const srv = spawn("node", [path.join(ROOT, "server/server.cjs")], { stdio: ["ignore", "pipe", "ignore"],
      env: { ...process.env, PORT: String(port), HOST: "127.0.0.1", DAILY_LIMIT: "100000", IP_DAILY_LIMIT: "100000", GS_BUDGET_MS: String(budget) } });
    srv.stdout.on("data", (d) => (log += d));
    try {
      for (let i = 0; i < 50; i++) { try { if ((await fetch(base + "/")).ok) break; } catch {} await new Promise((r) => setTimeout(r, 200)); }
      const cut = await post(base);
      if (cut.ms > budget + 3000) return `answered after ${cut.ms} ms with a ${budget} ms budget (full run ${full.ms} ms)`;
      if (cut.status === 200) {
        if (!cut.j.partial) return `not cut: the full run took ${full.ms} ms, this one ${cut.ms} ms with a ${budget} ms budget`;
        if (!/gs-partial/.test(log)) return "partial answer without a gs-partial log line";
        const bytes = Buffer.from(cut.j.pdf, "base64");
        if (!(bytes.length < body.length)) return `partial result ${KB(bytes.length)} is not smaller than the upload`;
        const bad = await pdfCheck(bytes, { pages: 3 }); if (bad) return "partial result: " + bad;
      } else {
        if (cut.status !== 500 || cut.j.error !== "time budget used up") return `cut run: HTTP ${cut.status} ${cut.j.error || ""}`;
        if (!/gs-fail/.test(log)) return "time-out without a gs-fail log line";
      }
      // the Ghostscript slot was given back: a small PDF still goes through on the same server
      const after = await post(base, fs.readFileSync(F("text.pdf")), 5e6);
      if (after.status !== 200) return `after the cut a small PDF got HTTP ${after.status} ${after.j.error || ""}`;
    } finally { srv.kill(); }
  } });
  both("compress-pdf-for-email.html", "fits the target", async (p) => {
    await p.setInputFiles("#pdf", F("photo.pdf")); await runTool(p);
    const r = await download(p);
    if (r.bytes.length > kbRange(await p.$eval("#target", (s) => s.value)).max) return "over the email limit";
    return pdfCheck(r.bytes, { pages: 2 });
  });
  both("merge.html", "2 + 3 pages", async (p) => {
    await p.setInputFiles("#pdfs", [F("photo.pdf"), F("text.pdf")]); await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 5, text: TEXT });
  });
  both("split.html", "each page, and a range", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf")); await runTool(p);
    const n = zipCount((await download(p)).bytes); if (n !== 3) return `ZIP has ${n} files, expected 3`;
    await select(p, "#mode", "range");
    for (const [typed, want] of [["2-3", [2, 3]], ["1, 3", [1, 3]], ["1", [1]]]) {
      await p.fill("#range", typed); await runTool(p);
      const r = await download(p);
      const err = pdfCheck(r.bytes, { pages: want.length, text: want.map((n) => `Test page ${n}`) });
      if (err) return `"${typed}": ${err}`;
      if (typed === "2-3" && r.name !== "text_2-3.pdf") return `range file is named ${r.name}`;
    }
    await p.fill("#range", "9"); await p.click("#go");
    return await p.waitForFunction(() => /\S/.test(document.querySelector("#error")?.textContent || ""), null, { timeout: 5000 }).then(() => null, () => '"9" in a 3-page PDF shows no error');
  });
  both("delete-pages.html", "remove page 2", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf")); await p.fill("#pages", "2"); await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 2, text: ["Test page 1", "Test page 3"] });
  });
  both("delete-pages.html", "the removed page's image leaves the file", async (p) => {
    // removePage() + save() kept a removed page's objects in the file: the size didn't drop and the page could be
    // recovered (found 12/10). photo.pdf is 2 pages, one image each; removing page 2 must leave one image.
    await p.setInputFiles("#pdf", F("photo.pdf")); await p.fill("#pages", "2"); await runTool(p);
    const r = await download(p);
    const imgs = (Buffer.from(r.bytes).toString("latin1").match(/\/Subtype\s*\/Image/g) || []).length;
    if (imgs !== 1) return `${imgs} images left in the file, expected 1`;
    return pdfCheck(r.bytes, { pages: 1 });
  });
  both("rotate.html", "90°", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf")); await select(p, "#angle", "90"); await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 3, rotate: 90 });
  });
  both("organize.html", "save", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf")); await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 3, text: TEXT });
  });
  both("add-page-numbers.html", "numbers", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf")); await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 3, text: TEXT });
  });
  both("watermark.html", "default text", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf"));
    const mark = await p.$eval("#text", (e) => e.value);
    await runTool(p);
    const r = await download(p);
    // Latin text is written as text; other scripts (대외비) are drawn as an image
    if (!/^[\x20-\x7e]+$/.test(mark) && render(r.bytes) === render(fs.readFileSync(F("text.pdf")))) return "no watermark on page 1";
    return pdfCheck(r.bytes, { pages: 3, text: /^[\x20-\x7e]+$/.test(mark) ? [mark, ...TEXT] : TEXT });
  });
  both("watermark.html", "tiled long phrase", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf"));
    await p.fill("#text", "햇살카페 알바 채용 서류 제출용 2026.11.4");
    await select(p, "#style", "tiled"); await runTool(p);
    const r = await download(p);
    if (render(r.bytes) === render(fs.readFileSync(F("text.pdf")))) return "no watermark on page 1";
    // the mark is one image for all pages; a "100KB 이하" copy must still fit (it once added 76KB)
    const grew = r.bytes.length - fs.statSync(F("text.pdf")).size;
    if (grew > 25000) return `the watermark added ${KB(grew)}`;
    return pdfCheck(r.bytes, { pages: 3, text: TEXT });
  });
  // Unlock PDF (qpdf in the browser). A wrong password is refused before a turn is used.
  const unlocked = async (p, { pages = 3, text = TEXT } = {}) => {
    const r = await download(p);
    if (r.bytes.includes("/Encrypt")) return "the download is still encrypted";
    if (!/_unlocked\.pdf$/.test(r.name)) return "file name " + r.name;
    return pdfCheck(r.bytes, { pages, text });
  };
  both("unlock-pdf.html", "open password: wrong one refused for free, right one unlocks", async (p) => {
    if (!HAS_GS) return null;
    let used = 0;
    p.on("request", (r) => { if (r.url().includes("/api/consume")) used++; });
    await p.setInputFiles("#pdf", F("password-text.pdf"));
    await p.waitForSelector("#pw", { state: "visible", timeout: 30000 });
    await p.fill("#pw", "999999"); await p.click("#go");
    const msg = await shownError(p);
    if (!/doesn't open|열리지 않아요/.test(msg)) return msg ? "wrong password, message: " + msg : "wrong password gave a download";
    if (used) return "a wrong password used up a turn";
    await p.fill("#pw", "030301"); await runTool(p);
    if (!/Removed|해제됨/.test(await p.textContent("#pwrow"))) return "result doesn't say the password was removed";
    if (used !== 1) return `${used} turns used`;
    return unlocked(p);
  });
  both("unlock-pdf.html", "print/copy lock: removed without a password", async (p) => {
    if (!HAS_GS) return null;
    await p.setInputFiles("#pdf", F("locked.pdf"));
    await p.waitForFunction(() => !document.querySelector("#go").disabled, null, { timeout: 30000 });
    if (await p.isVisible("#pw")) return "asks for a password";
    if (!/printing|인쇄/.test(await p.textContent("#status"))) return "status: " + (await p.textContent("#status"));
    await runTool(p);
    if (!/Removed|해제됨/.test(await p.textContent("#lockrow"))) return "result doesn't say the lock was removed";
    return unlocked(p);
  });
  both("unlock-pdf.html", "AES-256 password (made with the page's own qpdf)", async (p) => {
    if (!HAS_GS) return null;
    const enc = await p.evaluate(async (src) => {
      await new Promise((ok, no) => { const s = document.createElement("script"); s.src = "/vendor/qpdf-wasm-0.3.0/qpdf.js?v=0.3.0"; s.onload = ok; s.onerror = no; document.head.append(s); });
      const q = await window.Module({ locateFile: () => "/vendor/qpdf-wasm-0.3.0/qpdf.wasm?v=0.3.0" });
      q.FS.writeFile("/in.pdf", new Uint8Array(src));
      q.callMain(["--encrypt", "pass Word", "owner", "256", "--", "/in.pdf", "/out.pdf"]);
      return Array.from(q.FS.readFile("/out.pdf"));
    }, Array.from(fs.readFileSync(F("text.pdf"))));
    await p.setInputFiles("#pdf", { name: "statement.pdf", mimeType: "application/pdf", buffer: Buffer.from(enc) });
    await p.waitForSelector("#pw", { state: "visible", timeout: 30000 });
    await p.fill("#pw", "pass Word"); await runTool(p);
    return unlocked(p);
  });
  both("unlock-pdf.html", "a PDF without a lock says so", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf"));
    await p.waitForFunction(() => /no password and no lock|암호도 제한도 없는/.test(document.querySelector("#status").textContent), null, { timeout: 30000 }).catch(() => {});
    const st = await p.textContent("#status");
    if (!/no password and no lock|암호도 제한도 없는/.test(st)) return "status: " + st;
    return (await p.isEnabled("#go")) ? "the unlock button is on" : null;
  });
  both("pdf-to-jpg.html", "one page gives one PNG, and the button says PNG", async (p) => {
    await p.setInputFiles("#pdf", F("one.pdf"));
    await select(p, "#outtype", "image/png");
    const label = (await p.textContent("#go")).trim();
    if (!/PNG/.test(label)) return `the button says "${label}" with PNG chosen`;
    await runTool(p);
    const r = await download(p), s = imageSize(r.bytes);
    if (!s || s.type !== "png") return `downloaded ${r.name}, not one PNG`;
    return r.name === "one.png" ? null : "saved as " + r.name;
  });
  both("pdf-to-jpg.html", "3 images", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf")); await runTool(p);
    const n = zipCount((await download(p)).bytes);
    return n === 3 ? null : `ZIP has ${n} files, expected 3`;
  });
  both("jpg-to-pdf.html", "2 photos", async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("photo2.jpg")]); await runTool(p);
    if (await p.isVisible("#fitrow")) return "the Limit row shows with no limit chosen";
    return pdfCheck((await download(p)).bytes, { pages: 2 });
  });
  both("jpg-to-pdf.html", "under 200KB", async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("photo2.jpg")]);
    await select(p, "#target", "200KB"); await runTool(p);
    const r = await download(p);
    if (r.bytes.length > 200000) return `${KB(r.bytes.length)} is over 200KB`;
    if (!(await p.textContent("#fit")).includes("✓")) return "the result doesn't say it fits";
    return pdfCheck(r.bytes, { pages: 2 });
  });
  both("jpg-to-pdf.html?target=150KB", "size from the link", async (p) => {
    if ((await p.$eval("#target", (s) => s.value)) !== "custom" || (await p.inputValue("#kmax")) !== "150") return "?target=150KB didn't set a 150KB limit";
    await p.setInputFiles("#images", F("photo.jpg")); await runTool(p);
    const r = await download(p);
    return r.bytes.length > 150000 ? `${KB(r.bytes.length)} is over 150KB` : pdfCheck(r.bytes, { pages: 1 });
  });
  both("receipt-to-pdf.html", "5 receipts, 4 per page → 2 pages", async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("photo2.jpg"), F("photo.jpg"), F("photo2.jpg"), F("photo.jpg")]); await runTool(p);
    if (await p.isVisible("#fitrow")) return "the Limit row shows with no limit chosen";
    return pdfCheck((await download(p)).bytes, { pages: 2 });
  });
  both("receipt-to-pdf.html", "a text file among the photos: photos kept, error shown", async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("notes.txt"), F("photo2.jpg")]);
    const n = await p.$$eval("#filelist li", (l) => l.length);
    if (n !== 2) return `${n} files in the list, expected the 2 photos`;
    if (!(await p.isVisible("#error"))) return "no message about the text file";
    await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 1 });
  });
  both("receipt-to-pdf.html", "faded receipt on a dark table: clearer text makes the print dark", async (p) => {
    await p.setInputFiles("#images", F("faded.jpg"));
    await select(p, "#per", "1"); await p.check("#clear"); await p.uncheck("#number"); await runTool(p);
    const r = await download(p), e = pdfCheck(r.bytes, { pages: 1 });
    if (e || !HAS_GS) return e;
    // the middle of the paper, where the print is: some of it must be dark
    const g = grayPage(r.bytes, 50);
    let dark = 0, all = 0;
    for (let y = Math.round(g.h * 0.3); y < g.h * 0.7; y++) for (let x = Math.round(g.w / 2 - 40); x < g.w / 2 + 40; x++, all++) if (g.px[y * g.w + x] < 100) dark++;
    return dark / all > 0.03 ? null : `the print didn't turn dark (${(100 * dark / all).toFixed(1)}% dark pixels on the paper)`;
  });
  // Share of the page that is dark table: the photo's table is cut away and the crooked receipt
  // turned straight, so (almost) none of it is left; with the option off it is most of the photo
  const tableShare = (bytes) => {
    const g = grayPage(bytes, 30);
    let dark = 0;
    for (const v of g.px) if (v < 95) dark++;
    return dark / g.px.length;
  };
  both("receipt-to-pdf.html", "receipt photo on a dark table: cut out and straightened", async (p) => {
    await p.setInputFiles("#images", F("tilted.jpg"));
    await select(p, "#per", "1"); await p.uncheck("#number");
    if (!(await p.isChecked("#crop"))) return "cutting out the receipt isn't on by default";
    await runTool(p);
    const r = await download(p), e = pdfCheck(r.bytes, { pages: 1 });
    if (e || !HAS_GS) return e;
    const cut = tableShare(r.bytes);
    await p.uncheck("#crop"); await runTool(p);
    const kept = tableShare((await download(p)).bytes);
    if (kept < 0.3) return `the test photo shows too little table (${(100 * kept).toFixed(0)}%) to tell`;
    return cut < 0.03 ? null : `${(100 * cut).toFixed(1)}% of the page is still table (${(100 * kept).toFixed(0)}% without cutting)`;
  });
  both("receipt-to-pdf.html", "cover fields: the store box has room on a phone", async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("photo2.jpg")]); await p.check("#cover");
    const w = await p.$eval(".rc-shop", (e) => e.getBoundingClientRect().width);
    const fs16 = await p.$eval(".rc-shop", (e) => parseFloat(getComputedStyle(e).fontSize));
    if (MOBILE && fs16 < 16) return `the boxes use ${fs16}px text, so iPhones zoom in when tapped`;
    return w >= 140 ? null : `the store box is only ${Math.round(w)}px wide`;
  });
  both("receipt-to-pdf.html", "iPhone HEIC photo", async (p) => {
    if (!fs.existsSync(F("photo.heic"))) return null;   // no sips (not macOS): nothing to test with
    await p.setInputFiles("#images", [F("photo.heic"), F("photo2.jpg")]);
    await select(p, "#per", "1"); await runTool(p);
    const r = await download(p), e = pdfCheck(r.bytes, { pages: 2 });
    if (e || !HAS_GS) return e;
    // the HEIC page must hold the photo, not an empty frame: page 1 drawn as grey must not be near-white
    const gray = Buffer.from(render(r.bytes), "base64");
    return gray.length < 3000 ? `page 1 looks empty (${gray.length} bytes as PNG)` : null;
  });
  // iPhone HEIC photos (Chrome can't open them itself: lib.js fetches the decoder) on the other photo tools
  const heic = (page, name, fn) => both(page, name, async (p) => (fs.existsSync(F("photo.heic")) ? fn(p) : null));
  heic("heic-to-jpg.html", "HEIC photo → JPG, same size", async (p) => {
    await p.setInputFiles("#images", F("photo.heic"));
    await runTool(p, { done: "#result a[download]" });
    const r = await download(p, "#result a[download]"), s = imageSize(r.bytes);
    if (!s || s.type !== "jpeg") return "result is not a JPG";
    if (r.name !== "photo.jpg") return `file is named ${r.name}, expected photo.jpg`;
    return s.w === 1600 && s.h === 1200 ? null : `${s.w}×${s.h}, expected 1600×1200`;
  });
  heic("heic-to-jpg.html", "HEIC + phone photo under 200KB, ZIP of both", async (p) => {
    await p.setInputFiles("#images", [F("photo.heic"), F("photo.jpg")]);
    await select(p, "#target", "200KB");
    await runTool(p, { done: "#dlzip" });
    const warn = await p.$$eval("#result .warn", (a) => a.map((e) => e.textContent).join(" "));
    if (warn) return "result warning: " + warn.trim();
    const n = await p.$$eval("#result li a[download]", (a) => a.length);
    if (n !== 2) return `${n} downloads, expected 2`;
    const r = await download(p, "#dlzip");
    return zipCount(r.bytes) === 2 ? null : `ZIP holds ${zipCount(r.bytes)} files`;
  });
  heic("compress-image.html", "iPhone HEIC photo", async (p) => {
    await p.setInputFiles("#images", F("photo.heic"));
    await photoResult(p);
    const r = await download(p, "#result a[download]"), s = imageSize(r.bytes);
    return s && s.type === "jpeg" && s.w === 1600 ? null : `result is ${s ? `${s.type} ${s.w}×${s.h}` : "not an image"}`;
  });
  heic("compress-id-photo.html", "iPhone HEIC photo", async (p) => {
    await p.setInputFiles("#images", F("photo.heic"));
    await photoResult(p);
    const r = await download(p, "#result a[download]"), s = imageSize(r.bytes), want = PRESETS["id-3x4"];
    return s && s.w === want[0] && s.h === want[1] ? null : `result is ${s ? `${s.w}×${s.h}` : "not an image"}, expected ${want.join("×")}`;
  });
  heic("jpg-to-pdf.html", "iPhone HEIC photo", async (p) => {
    await p.setInputFiles("#images", [F("photo.heic"), F("photo2.jpg")]);
    await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 2 });
  });
  heic("signature-image.html", "iPhone HEIC photo of a signature", async (p) => {
    await p.click('.tab[data-mode="upload"]');
    await p.setInputFiles("#sigfile", F("sig.heic"));
    await runTool(p);
    return imageSize((await download(p)).bytes) ? null : "result is not an image";
  });
  both("receipt-to-pdf.html", "6 phone photos under 1MB, one per page: pages are saved smaller", async (p) => {
    await p.setInputFiles("#images", Array(6).fill(F("photo.jpg")));
    await select(p, "#per", "1"); await select(p, "#target", "1MB"); await runTool(p);
    const r = await download(p);
    if (r.bytes.length > 1000000) return `${KB(r.bytes.length)} is over 1MB`;
    if (!/dpi/.test(await p.textContent("#note"))) return "the note doesn't say how the pages were made smaller: " + (await p.textContent("#note"));
    return pdfCheck(r.bytes, { pages: 6 });
  });
  both("receipt-to-pdf.html", "1 per page + cover + clear text → cover page added", async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("photo2.jpg")]);
    await select(p, "#per", "1"); await p.check("#clear"); await p.check("#cover");
    await p.fill("#c-title", "경비 Receipts"); await p.fill(".rc-amount >> nth=0", "12,000"); await p.fill(".rc-amount >> nth=1", "3,500");
    await runTool(p);
    return pdfCheck((await download(p)).bytes, { pages: 3 });
  });
  both("receipt-to-pdf.html", "under 2MB", async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("photo2.jpg"), F("photo.jpg"), F("photo2.jpg")]);
    await select(p, "#per", "2"); await select(p, "#target", "2MB"); await runTool(p);
    const r = await download(p);
    if (r.bytes.length > 2000000) return `${KB(r.bytes.length)} is over 2MB`;
    if (!(await p.textContent("#fit")).includes("✓")) return "the result doesn't say it fits";
    return pdfCheck(r.bytes, { pages: 2 });
  });
  both("receipt-to-pdf.html?target=1MB", "size from the link", async (p) => {
    if ((await p.$eval("#target", (s) => s.value)) !== "1MB") return "?target=1MB didn't set the 1MB limit";
    return null;
  });
  both("jpg-to-pdf.html", "sideways phone photo stands upright", async (p) => {
    await p.setInputFiles("#images", F("sideways.jpg")); await runTool(p);
    const r = await download(p), e = pdfCheck(r.bytes, { pages: 1 });
    if (e || !HAS_GS) return e;
    const f = path.join(TMP, "check.pdf");
    const box = String(spawnSync("gs", ["-q", "-dNODISPLAY", "-dNOSAFER", "-c", `(${f}) (r) file runpdfbegin 1 pdfgetpage /MediaBox pget pop == quit`]).stdout).match(/[\d.]+/g).map(Number);
    return box[3] - box[1] > box[2] - box[0] ? null : `page is ${box[2] - box[0]}×${box[3] - box[1]}: lying on its side`;
  });
  // Sign PDF takes a photo of a form too: it becomes one A4-sized page (people dropped photos there to stamp them)
  both("sign-pdf.html", "a photo becomes a 1-page PDF and gets the signature", async (p) => {
    await p.setInputFiles("#pdf", F("photo.jpg"));
    await p.waitForFunction(() => document.querySelector("#pagecanvas")?.width > 0, null, { timeout: 30000 }).catch(() => {});
    const err = await p.$eval("#error", (e) => e.textContent.trim());
    if (err) return "error: " + err;
    await p.click('.tab[data-mode="type"]'); await p.fill("#name", "J. Rivera");
    await p.click("#add"); await runTool(p);
    const r = await download(p);
    if (r.name !== "photo_signed.pdf") return "saved as " + r.name;
    const e = pdfCheck(r.bytes, { pages: 1 });
    if (e || !HAS_GS) return e;
    const box = String(spawnSync("gs", ["-q", "-dNODISPLAY", "-dNOSAFER", "-c", `(${path.join(TMP, "check.pdf")}) (r) file runpdfbegin 1 pdfgetpage /MediaBox pget pop == quit`]).stdout).match(/[\d.]+/g).map(Number);
    const long = Math.max(box[2] - box[0], box[3] - box[1]);
    return Math.abs(long - 842) < 2 ? null : `page is ${box[2] - box[0]}×${box[3] - box[1]} pt, expected A4 on its long side`;
  });
  // the Upload tab's "+ Add" with no image yet: the file picker opens (it used to be an error), and the image goes in
  both("sign-pdf.html", "+ Add with no image opens the picker", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf"));
    await p.waitForFunction(() => document.querySelector("#pagecanvas")?.width > 0, null, { timeout: 30000 });
    await p.click('.tab[data-mode="upload"]');
    const [chooser] = await Promise.all([p.waitForEvent("filechooser", { timeout: 5000 }).catch(() => null), p.click("#add")]);
    if (!chooser) return "no file picker";
    const err = await p.$eval("#error", (e) => e.textContent.trim());
    if (err) return "error: " + err;
    await chooser.setFiles(F("sig.png"));
    await p.waitForFunction(() => document.querySelectorAll("#layer .item").length === 1, null, { timeout: 15000 }).catch(() => {});
    return (await p.$$eval("#layer .item", (a) => a.length)) === 1 ? null : "the picked image was not put on the page";
  });
  both("sign-pdf.html", "typed signature", async (p) => {
    await p.setInputFiles("#pdf", F("text.pdf"));
    await p.waitForFunction(() => document.querySelector("#pagecanvas")?.width > 0, null, { timeout: 30000 });
    await p.click('.tab[data-mode="type"]'); await p.fill("#name", "J. Rivera");
    await p.click("#add"); await runTool(p);
    const r = await download(p);
    if (render(r.bytes) === render(fs.readFileSync(F("text.pdf")))) return "page 1 looks the same as before: no signature on it";
    return pdfCheck(r.bytes, { pages: 3, text: TEXT });
  });

  // photos: every resize preset, with the KB target the page picks for it
  const PRESETS = objectLiteral("js/compress-image.js", "PRESETS");
  async function photo(p, { resize, target, format, expect = {} }) {
    await p.setInputFiles("#images", F("photo.jpg"));
    if (format) await select(p, "#format", format);
    if (resize) await select(p, "#resize", resize);
    if (target) await select(p, "#target", target);
    const tgt = await p.$eval("#target", (s) => s.value);
    await photoResult(p);
    const warn = await p.$$eval("#result .warn", (a) => a.map((e) => e.textContent).join(" "));
    if (warn) return "result warning: " + warn.trim();
    const r = await download(p, "#result a[download]");
    const s = imageSize(r.bytes);
    if (!s) return "result is not an image";
    if (format && s.type !== format) return `saved as ${s.type}, expected ${format}`;
    const want = PRESETS[resize || (await p.$eval("#resize", (e) => e.value))];
    if (want && (s.w !== want[0] || s.h !== want[1])) return `${s.w}×${s.h}, expected ${want[0]}×${want[1]}`;
    if (!want && Math.max(s.w, s.h) > 1920) return `${s.w}×${s.h} is over 1920`;
    // fixed sizes are saved at 300 dpi (JFIF header right after SOI: units 1, X and Y density 300)
    const b = r.bytes, dpi = b[3] === 0xe0 && b[13] === 1 ? [(b[14] << 8) | b[15], (b[16] << 8) | b[17]] : null;
    if (want && s.type === "jpeg" && !(dpi && dpi[0] === 300 && dpi[1] === 300)) return `saved at ${dpi ? dpi.join("×") + " dpi" : "no dpi"}, expected 300 dpi`;
    // a preset with a range the list lacks (China visa 40–120KB) fills in the custom fields
    const lim = tgt === "custom" ? await p.evaluate(() => ({ min: +document.querySelector("#kmin").value * 1024, max: +document.querySelector("#kmax").value * 1000 })) : kbRange(tgt);
    if (lim && (r.bytes.length > lim.max || r.bytes.length < lim.min)) return `${KB(r.bytes.length)} is outside ${tgt === "custom" ? `${lim.min}–${lim.max} bytes` : tgt}`;
    if (expect.min && r.bytes.length < expect.min) return `${KB(r.bytes.length)} is under ${KB(expect.min)}`;
    return null;
  }
  both("compress-image.html", "defaults", (p) => photo(p, {}));
  both("compress-image.html", "20–50KB range", (p) => photo(p, { target: "20-50KB" }));
  both("compress-image.html", "WebP 100KB", (p) => photo(p, { target: "100KB", format: "webp" }));
  for (const t of ["20kb", "50kb", "100kb", "200kb"]) both(`compress-image-to-${t}.html`, "fits", (p) => photo(p, {}));
  // the Korean page leaves out the US visa (own page), Indian exam, Pakistani passport and OCI sizes
  const NOT_KO = ["us-visa", "bank-photo", "upsc-photo", "pk-passport", "oci-photo"];
  for (const r of Object.keys(PRESETS)) both("compress-id-photo.html", `preset ${r}`, async (p) => !(NOT_KO.includes(r) && p.url().includes("/ko/")) ? photo(p, { resize: r })
    : (await p.$(`#resize option[value="${r}"]`)) ? `${r} is still in the Korean size list` : null);
  both("us-visa-photo.html", "600×600, 54–240KB", (p) => photo(p, { expect: { min: 54000 } }));
  // people typed the print size (3 × 4 cm) into the pixel boxes: small numbers are centimetres at 300 dpi
  both("compress-id-photo.html", "custom 3 × 4 is read as centimetres", async (p) => {
    await p.evaluate(() => {
      const r = document.querySelector("#resize");
      r.value = "custom"; r.dispatchEvent(new Event("change"));
      for (const [id, v] of [["cw", "3"], ["ch", "4"]]) { const e = document.querySelector("#" + id); e.value = v; e.dispatchEvent(new Event("input")); }
    });
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    const s = imageSize((await download(p, "#result a[download]")).bytes);
    if (!s || s.w !== 354 || s.h !== 472) return `${s ? s.w + "×" + s.h : "not an image"}, expected 354×472`;
    const note = await p.$eval("#custom + .hint", (e) => (e.hidden ? "" : e.textContent));
    return note.includes("354") ? null : "no note saying how the numbers were read";
  });
  both("compress-id-photo.html", "KUKSIWON picks 413×531, 500KB", async (p) => {
    const err = await photo(p, { resize: "kr-kuksiwon" });
    const v = await p.evaluate(() => document.querySelector("#target").value);
    return err || (v === "500KB" ? null : `the size limit is "${v}", expected 500KB`);
  });
  both("compress-id-photo.html", "China visa picks 40–120KB", async (p) => {
    const err = await photo(p, { resize: "cn-visa" });
    const v = await p.evaluate(() => ["#target", "#kmin", "#kmax"].map((q) => document.querySelector(q).value).join(" "));
    return err || (v === "custom 40 120" ? null : `the size limit is "${v}", expected custom 40–120`);
  });
  // UPSC's portal: 20–200KB, and the file must be named photo.jpg
  T.push({ name: "/compress-id-photo.html UPSC picks 20–200KB, saved as photo.jpg", url: "/compress-id-photo.html", fn: async (p) => {
    const err = await photo(p, { resize: "upsc-photo" });
    if (err) return err;
    const v = await p.evaluate(() => ["#target", "#kmin", "#kmax"].map((q) => document.querySelector(q).value).join(" "));
    if (v !== "custom 20 200") return `the size limit is "${v}", expected custom 20–200`;
    const r = await download(p, "#result a[download]");
    return r.name === "photo.jpg" ? null : `saved as ${r.name}, UPSC only takes photo.jpg`;
  } });
  both("compress-id-photo.html", "UK ETA picks 600×750, 50–500KB", async (p) => {
    const err = await photo(p, { resize: "uk-eta" });
    const v = await p.evaluate(() => ["#target", "#kmin", "#kmax"].map((q) => document.querySelector(q).value).join(" "));
    return err || (v === "custom 50 500" ? null : `the size limit is "${v}", expected custom 50–500`);
  });
  both("compress-id-photo.html", "made without a button, follows the zoom", async (p) => {
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    if (await p.isVisible("#go")) return "the Compress button is still shown for one photo";
    // the frame is far down the page (under the exam chips): the first result scrolls to it
    const inView = () => { const t = document.querySelector("#crop").getBoundingClientRect().top; return t >= 0 && t < innerHeight * 0.6; };
    if (!(await p.waitForFunction(inView, null, { timeout: 3000 }).then(() => true, () => false))) return "the crop frame wasn't brought into view after adding a photo";
    const a = await download(p, "#result a[download]");
    await p.$eval("#zoom", (z) => { z.value = 200; z.dispatchEvent(new Event("input")); });
    await photoResult(p);
    const b = await download(p, "#result a[download]"), s = imageSize(b.bytes);
    if (!s || s.w !== PRESETS["id-3x4"][0] || s.h !== PRESETS["id-3x4"][1]) return `zoomed photo is ${s && s.w}×${s && s.h}`;
    return Buffer.compare(a.bytes, b.bytes) ? null : "zooming didn't change the photo";
  });
  both("compress-id-photo.html", "two photos use the button", async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("photo2.jpg")]);
    if (!(await p.isVisible("#go"))) return "no Compress button for two photos";
    await runTool(p, { done: "#dlzip" });
    const n = await p.$$eval("#result li a[download]", (a) => a.length);
    return n === 2 ? null : `${n} downloads, expected 2`;
  });
  // Light/dark A/B test on the Korean ID photo page (HANDOFF 2-96; tools/gen_ko.py AB_THEME_HEAD,
  // public/theme-light.css). ?theme=light previews the light half without saving it.
  T.push({ name: "/ko/compress-id-photo.html light theme: light colours, events carry the variant", url: "/ko/compress-id-photo.html?theme=light", fn: async (p) => {
    const s = await p.evaluate(() => ({ light: document.documentElement.classList.contains("theme-light"), ab: document.documentElement.getAttribute("data-ab"),
      bg: getComputedStyle(document.body).backgroundColor, card: getComputedStyle(document.querySelector(".tool")).backgroundColor, saved: localStorage.getItem("slimio.ab-theme") }));
    if (!s.light || s.ab !== "theme-light") return `not in the light theme (data-ab "${s.ab}")`;
    if (s.bg !== "rgb(245, 247, 250)" || s.card !== "rgb(255, 255, 255)") return `page ${s.bg}, tool box ${s.card}: theme-light.css didn't apply`;
    if (s.saved) return "?theme=light was saved; it should only preview";
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    const ev = await p.evaluate(() => window.__ev);
    const view = ev.find(([n]) => n === "ab-view"), used = ev.find(([n]) => n === "tool-used");
    if (!view || view[1].ab !== "theme-light") return `no "ab-view" event with the variant: ${JSON.stringify(ev).slice(0, 200)}`;
    if (!used || used[1].ab !== "theme-light") return `"tool-used" doesn't carry the variant: ${JSON.stringify(used)}`;
    const dl = await p.$eval("#result li.one a.dl", (a) => [getComputedStyle(a).color, getComputedStyle(a).backgroundColor]);
    return dl[0] === "rgb(255, 255, 255)" && dl[1] === "rgb(10, 135, 90)" ? null : `download button is ${dl.join(" on ")}, expected white on dark green`;
  } });
  T.push({ name: "/ko/compress-id-photo.html A/B: a visitor keeps one theme; ?theme=dark previews dark", url: "/ko/compress-id-photo.html", fn: async (p) => {
    const get = () => p.evaluate(() => [document.documentElement.getAttribute("data-ab"), localStorage.getItem("slimio.ab-theme"),
      document.documentElement.classList.contains("theme-light"), getComputedStyle(document.body).backgroundColor]);
    const a = await get();
    if (!/^theme-(light|dark)$/.test(a[0]) || a[0] !== "theme-" + a[1]) return `variant ${a[0]}, saved ${a[1]}`;
    if (a[2] !== (a[1] === "light") || a[3] !== (a[1] === "light" ? "rgb(245, 247, 250)" : "rgb(11, 13, 18)")) return `${a[1]} half shows background ${a[3]}`;
    await p.reload({ waitUntil: "networkidle" });
    const b = await get();
    if (b[0] !== a[0]) return `the theme changed on reload: ${a[0]} → ${b[0]}`;
    await p.goto(BASE + "/ko/compress-id-photo.html?theme=dark", { waitUntil: "networkidle" });
    const c = await get();
    return c[0] === "theme-dark" && !c[2] && c[3] === "rgb(11, 13, 18)" ? null : `?theme=dark shows ${c[0]}, background ${c[3]}`;
  } });
  // ID photo 'complete pack' demand test (HANDOFF 2-118, 2-120; public/js/id-pack.js): Korean page only, one card
  // right under the first result (its download button) in a session, a before/after AI sample, a waitlist dialog
  // (no payment screen), Umami events with price and preset, the e-mail only on our server (never in an Umami event).
  T.push({ name: "/ko/compress-id-photo.html pack offer: a card under the result, waitlist with e-mail", url: "/ko/compress-id-photo.html", fn: async (p) => {
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    if (!(await p.waitForSelector("#packoffer", { timeout: 5000 }).then(() => true, () => false))) return "no offer card with the result";
    if (!(await p.$("#result + #packoffer"))) return "the card isn't right under the result box";
    // the free download is still there, above the card, and works
    const box = await p.$eval("#result a[download]", (a) => a.getBoundingClientRect().bottom), top = await p.$eval("#packoffer", (e) => e.getBoundingClientRect().top);
    if (!(box <= top)) return "the card isn't below the download button";
    const first = await download(p, "#result a[download]");
    if (!imageSize(first.bytes)) return "the download didn't give a picture";
    const preset = await p.$eval("#resize", (e) => e.value);
    const text = (await p.textContent("#packoffer")).replace(/\s+/g, " ");
    // what changes (background, clothes by choice, light/skin tone) and what doesn't (face, hair); no passport/ID, no guarantee
    for (const want of ["4,900원", "얼굴은 그대로, 배경·의상만 단정하게", "셔츠·정장 상의·원래 옷 중에서 골라요", "얼굴 모양과 헤어스타일은 바꾸지 않아요", "여권·신분증용 제외"])
      if (!text.includes(want)) return `card text has no "${want}": ${text}`;
    if (/보장/.test(text)) return `card text: ${text}`;
    // the before/after sample (Sora, from Muse) loads, and says it is an AI sample
    const picOk = await p.waitForFunction(() => { const i = document.querySelector("#packoffer img"); return i && i.complete && i.naturalWidth > 0; }, null, { timeout: 10000 }).then(() => true, () => false);
    if (!picOk) return "the sample on the card didn't load";
    if (!text.includes("AI 샘플 이미지") || !text.includes("셀카 원본") || !text.includes("완성본")) return "the card's sample isn't labelled (AI sample, before, after)";
    // pack-offer-view: once, when the card is on screen
    await p.$eval("#packoffer", (e) => e.scrollIntoView({ block: "center" }));
    await p.waitForTimeout(600);
    await p.click("#packoffer .pack-go");
    if (!(await p.isVisible("#packdlg"))) return "the waitlist dialog didn't open";
    const dtext = await p.textContent("#packdlg");
    // 12/30 copy (HANDOFF 2-123 ③): product and price first, what changes / what doesn't, free to sign up, how/when/refunds
    // come with the launch notice, '여권·신분증' marked as not in this pack. Still no payment words.
    const dwant = ["출시 준비 중", "증명사진 완성 팩 4,900원", "셔츠·정장 상의·원래 옷 중에서 골라요", "얼굴 모양과 헤어스타일은 그대로", "알림 신청만 받아요(무료)", "환불 기준", "이번 팩 제외"];
    const dflat = dtext.replace(/\s+/g, " ");
    if (dwant.some((w) => !dflat.includes(w)) || /결제|카드 번호|계좌|보장/.test(dtext)) return `dialog text: ${dflat.slice(0, 160)}`;
    // 12/30 (HANDOFF 2-124): the pack-contents picture, whole, with its two labels and the AI-sample mark, all inside the screen
    const pic = await p.waitForFunction(() => { const i = document.querySelector("#packdlg .pack-pic img"); return i && i.complete && i.naturalWidth > 0; }, null, { timeout: 10000 }).then(() => true, () => false);
    if (!pic) return "the pack-contents picture in the dialog didn't load";
    const dl = await p.evaluate(() => {
      const d = document.querySelector("#packdlg").getBoundingClientRect(), i = document.querySelector("#packdlg .pack-pic img").getBoundingClientRect();
      const tags = [...document.querySelectorAll("#packdlg .pack-pic .pack-tag, #packdlg .pack-pic .pack-ai")].map((t) => t.getBoundingClientRect());
      return { texts: [...document.querySelectorAll("#packdlg .pack-pic .pack-tag")].map((t) => t.textContent), ratio: i.width / i.height,
        fits: d.top >= 0 && d.bottom <= innerHeight + 1, inside: tags.every((t) => t.left >= i.left - 1 && t.right <= i.right + 1 && t.bottom <= i.bottom + 1),
        // a short phone screen: the dialog must scroll by touch to its sign-up button (overflow hidden clipped it, 12/30)
        scrolls: ["auto", "scroll"].includes(getComputedStyle(document.querySelector("#packdlg")).overflowY) };
    });
    if (dl.texts.join("|") !== "규격별 파일|인쇄용 배치 파일" || Math.abs(dl.ratio - 840 / 405) > 0.05 || !dl.fits || !dl.inside || !dl.scrolls) return `dialog picture ${JSON.stringify(dl)}`;
    await p.check('#packdlg input[value="exam"]');
    await p.fill('#packdlg input[name="email"]', "pack-test@example.com");
    await Promise.all([p.waitForResponse((r) => r.url().endsWith("/api/waitlist")), p.click('#packdlg button[type="submit"]')]);
    const msg = await p.waitForSelector("#packdlg .pack-msg:not([hidden])").then((e) => e.textContent());
    if (!msg.includes("이메일로")) return `after sign-up the dialog says: ${msg}`;
    const ev = await p.evaluate(() => window.__ev);
    const get = (n) => ev.filter(([k]) => k === n).map(([, v]) => v);
    const [view] = get("pack-offer-view"), [click] = get("pack-offer-click"), wl = get("pack-waitlist");
    if (get("pack-offer-view").length !== 1 || view.price !== 4900 || view.preset !== preset) return `pack-offer-view: ${JSON.stringify(get("pack-offer-view"))}`;
    if (!click || click.price !== 4900 || click.preset !== preset) return `pack-offer-click: ${JSON.stringify(click)}`;
    if (wl.length !== 1 || wl[0].use !== "exam" || wl[0].email !== "yes" || wl[0].price !== 4900) return `pack-waitlist: ${JSON.stringify(wl)}`;
    if (JSON.stringify(ev).includes("pack-test@")) return "the e-mail address went into an Umami event";
    if (!LIVE) {
      const f = path.join(WAITLIST, "waitlist.jsonl");
      const rows = fs.existsSync(f) ? fs.readFileSync(f, "utf8").trim().split("\n").map((l) => JSON.parse(l)) : [];
      const row = rows.find((r) => r.email === "pack-test@example.com");
      if (!row || row.use !== "exam" || row.preset !== preset || !row.t || Object.keys(row).length !== 4) return `server kept: ${JSON.stringify(rows)}`;
    }
    // once a session: close it, download again, reload and make a new result: no second card
    await p.click("#packdlg .pack-close");
    await p.click("#packoffer .pack-x");
    if (await p.$("#packoffer")) return "the card's close button didn't remove it";
    await download(p, "#result a[download]");
    await p.reload({ waitUntil: "networkidle" });
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    await p.waitForTimeout(1200);
    return (await p.$("#packoffer")) ? "the card came back in the same session" : null;
  } });
  T.push({ name: "/ko/compress-id-photo.html pack offer: sign-up without e-mail, ZIP of two photos", url: "/ko/compress-id-photo.html", fn: async (p) => {
    await p.setInputFiles("#images", [F("photo.jpg"), F("photo2.jpg")]);
    await runTool(p, { done: "#dlzip" });
    let posted = 0;
    p.on("request", (r) => { if (r.url().endsWith("/api/waitlist")) posted++; });
    if (!(await p.waitForSelector("#packoffer", { timeout: 5000 }).then(() => true, () => false))) return "no offer card with two photos";
    await download(p, "#dlzip");
    await p.click("#packoffer .pack-go");
    await p.click('#packdlg button[type="submit"]');   // no answer yet: the form asks for one
    if (await p.isVisible("#packdlg .pack-msg")) return "signed up without answering the question";
    await p.check('#packdlg input[value="job"]');
    await p.click('#packdlg button[type="submit"]');
    const msg = await p.waitForSelector("#packdlg .pack-msg:not([hidden])").then((e) => e.textContent());
    const wl = await p.evaluate(() => window.__ev.filter(([n]) => n === "pack-waitlist").map(([, v]) => v));
    if (posted) return "a sign-up without e-mail still called /api/waitlist";
    return wl.length === 1 && wl[0].use === "job" && wl[0].email === "no" && msg.includes("신청됐어요") ? null : `pack-waitlist ${JSON.stringify(wl)}, message "${msg}"`;
  } });
  T.push({ name: "/compress-id-photo.html pack offer: not on the English page", url: "/compress-id-photo.html", fn: async (p) => {
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    await download(p, "#result a[download]");
    await p.mouse.wheel(0, 600);
    await p.waitForTimeout(1200);
    const ev = await p.evaluate(() => window.__ev.filter(([n]) => n.startsWith("pack-")).length);
    return (await p.$("#packoffer")) || ev ? "the Korean offer shows on the English page" : null;
  } });
  // 12/22 (owner: '추천한대로 진행해줘'): the same card on the 14 job/exam photo guides (GUIDES in id-pack.js), never on
  // the passport / ID / visa / driving-licence guides (the card says '여권·신분증용 제외')
  T.push({ name: "/ko/guides/resume-photo-size.html pack offer: the card on a job/exam guide", url: "/ko/guides/resume-photo-size.html", fn: async (p) => {
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    if (!(await p.waitForSelector("#packoffer", { timeout: 5000 }).then(() => true, () => false))) return "no offer card on the guide";
    if (!(await p.$("#result + #packoffer"))) return "the card isn't right under the result box";
    const preset = await p.$eval("#resize", (e) => e.value);
    await p.$eval("#packoffer", (e) => e.scrollIntoView({ block: "center" }));
    await p.waitForTimeout(600);
    const w = await p.evaluate(() => [document.documentElement.scrollWidth, innerWidth]);
    if (w[0] > w[1]) return `the page scrolls sideways with the card (${w[0]} > ${w[1]})`;
    const picOk = await p.waitForFunction(() => { const i = document.querySelector("#packoffer img"); return i && i.complete && i.naturalWidth > 0; }, null, { timeout: 10000 }).then(() => true, () => false);
    if (!picOk) return "the sample on the card didn't load";
    const view = await p.evaluate(() => window.__ev.filter(([n]) => n === "pack-offer-view").map(([, v]) => v));
    if (view.length !== 1 || view[0].preset !== preset || view[0].price !== 4900) return `pack-offer-view: ${JSON.stringify(view)}`;
    await p.click("#packoffer .pack-go");
    return (await p.isVisible("#packdlg")) ? null : "the waitlist dialog didn't open";
  } });
  for (const g of ["passport-photo-size", "driver-license-photo"]) T.push({ name: `/ko/guides/${g}.html pack offer: not on a passport/ID guide`, url: `/ko/guides/${g}.html`, fn: async (p) => {
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    await p.waitForTimeout(1200);
    const ev = await p.evaluate(() => window.__ev.filter(([n]) => n.startsWith("pack-")).length);
    return (await p.$("#packoffer")) || ev ? "the offer shows on a passport/ID guide" : null;
  } });
  // 12/29 (HANDOFF 2-123): the result list's rules were only in the tool pages' own <style>, so on the guides the
  // result was a bulleted list with the preview, the name and the button stacked. They are in style.css now.
  T.push({ name: "/ko/guides/driver-license-photo.html result list: styled like the tool page", url: "/ko/guides/driver-license-photo.html", fn: async (p) => {
    await p.setInputFiles("#images", F("photo.jpg"));
    await photoResult(p);
    const s = await p.evaluate(() => {
      const ul = document.querySelector("#list"), li = ul.querySelector("li"), th = li.querySelector(".thumb"), info = li.querySelector(".info");
      const a = th.getBoundingClientRect(), b = info.getBoundingClientRect();
      return { list: getComputedStyle(ul).listStyleType, display: getComputedStyle(li).display, side: a.right <= b.left + 1 && b.top < a.bottom, w: Math.round(a.width) };
    });
    return s.list === "none" && s.display === "flex" && s.side && s.w <= 80 ? null : `result list ${JSON.stringify(s)}`;
  } });
  // Korean photo guides with the ID photo tool in them (tools/gen_guide_tools.py): the box starts
  // at the guide's first size and makes a photo of that size within its KB limit
  for (const f of fs.readdirSync(path.join(ROOT, "content/guides/ko"))) {
    const meta = JSON.parse(fs.readFileSync(path.join(ROOT, "content/guides/ko", f), "utf8").match(/<!--([\s\S]*?)-->/)[1]);
    if (meta.tool) T.push({ name: `/ko/guides/${f} tool starts at ${meta.tool[0]}`, url: `/ko/guides/${f}`, fn: async (p) => {
      const v = await p.$eval("#resize", (e) => e.value);
      return v === meta.tool[0] ? photo(p, {}) : `the size is ${v}, expected ${meta.tool[0]}`;
    } });
  }

  // signatures: every preset from a photo of a paper signature
  const SIGS = objectLiteral("js/signature-image.js", "PRESETS");
  for (const [k, v] of Object.entries(SIGS)) both("signature-image.html", `preset ${k}`, async (p) => {
    await p.click('.tab[data-mode="upload"]');
    await p.setInputFiles("#sigfile", F("sig.png"));
    await select(p, "#size", k);
    await runTool(p);
    const r = await download(p), s = imageSize(r.bytes);
    if (!s || s.w !== v.box[0] || s.h !== v.box[1]) return `${s && s.w}×${s && s.h}, expected ${v.box.join("×")}`;
    const lim = kbRange(v.target);
    if (r.bytes.length > lim.max || r.bytes.length < lim.min) return `${KB(r.bytes.length)} is outside ${v.target}KB`;
    if (v.file && r.name !== v.file + ".jpg") return `saved as ${r.name}, the form only takes ${v.file}.jpg`;
    return null;
  });

  // the paper-photo tab's button with no photo yet opens the file picker (it used to be an error)
  both("signature-image.html", "the button with no photo yet opens the picker", async (p) => {
    await p.click('.tab[data-mode="upload"]');
    const [chooser] = await Promise.all([p.waitForEvent("filechooser", { timeout: 5000 }).catch(() => null), p.click("#go")]);
    if (!chooser) return "no file picker";
    await chooser.setFiles(F("sig.png"));
    await p.waitForSelector("#dl", { state: "visible", timeout: 30000 }).catch(() => {});
    return (await p.isVisible("#dl")) ? null : "no signature image after picking the photo";
  });

  // stamp image: what's left of a PNG once it's made (opaque pixels that are red / dark, corner alpha)
  async function pngStats(p, bytes) {
    return p.evaluate(async (b64) => {
      const bmp = await createImageBitmap(await (await fetch("data:image/png;base64," + b64)).blob());
      const c = new OffscreenCanvas(bmp.width, bmp.height), x = c.getContext("2d");
      x.drawImage(bmp, 0, 0);
      const d = x.getImageData(0, 0, bmp.width, bmp.height).data;
      let opaque = 0, red = 0, dark = 0, soft = 0;
      for (let i = 0; i < d.length; i += 4) {
        if (d[i + 3] > 0 && d[i + 3] < 255) soft++;   // anti-aliased edge pixels
        if (d[i + 3] < 128) continue;
        opaque++;
        if (d[i] > d[i + 1] + 60 && d[i] > d[i + 2] + 60) red++;
        else if (d[i] < 100 && d[i + 1] < 100 && d[i + 2] < 100) dark++;
      }
      return { w: bmp.width, h: bmp.height, opaque, red, dark, soft, corners: [d[3], d[(bmp.width - 1) * 4 + 3], d[d.length - 1]] };
    }, Buffer.from(bytes).toString("base64"));
  }
  both("stamp-image.html", "a red stamp on a printed form becomes a transparent PNG of the seal only", async (p) => {
    await p.setInputFiles("#stampfile", F("stamp.jpg"));
    await runTool(p);
    const r = await download(p), st = await pngStats(p, r.bytes);
    if (!/\.png$/.test(r.name)) return "saved as " + r.name;
    if (Math.max(st.w, st.h) !== 600) return `${st.w}×${st.h}, expected 600 px on the long side`;
    if (st.w / st.h < 0.85 || st.w / st.h > 1.15) return `${st.w}×${st.h}: not cut to the round seal (printed text kept?)`;
    if (st.corners.some((a) => a !== 0)) return "corners are not transparent: " + st.corners.join(",");
    if (st.red / st.opaque < 0.97 || st.dark > st.opaque * 0.005) return `ink is ${st.red} red, ${st.dark} dark of ${st.opaque}: printed text left in`;
    return null;
  });
  // the page is worked on at 1600 px, so a stamp on a whole A4 scan used to come out about 170 px whatever was asked
  both("stamp-image.html", "a stamp on a whole A4 scan is cut from the full-size scan, not the shrunk page", async (p) => {
    await p.setInputFiles("#stampfile", F("stamp-a4.jpg"));
    await runTool(p);
    const r = await download(p), st = await pngStats(p, r.bytes);
    if (Math.max(st.w, st.h) < 340) return `${st.w}×${st.h}: the stamp is about 177 px in the scan, so 600 px should give at least 340`;
    if (st.w / st.h < 0.85 || st.w / st.h > 1.15) return `${st.w}×${st.h}: not cut to the round stamp`;
    if (st.corners.some((a) => a !== 0)) return "corners are not transparent: " + st.corners.join(",");
    if (st.red / st.opaque < 0.97 || st.dark > st.opaque * 0.005) return `ink is ${st.red} red, ${st.dark} dark of ${st.opaque}: printed text left in`;
    return null;
  });
  // people with blue or black stamps got "no red stamp found" and had to switch the colour themselves (Umami, 11/24)
  both("stamp-image.html", "a blue stamp with Clean red still comes out, in its own colour, and says why", async (p) => {
    await p.setInputFiles("#stampfile", F("stamp-blue.jpg"));
    await runTool(p);
    if (await p.evaluate(() => { const e = document.querySelector("#error"); return e && e.offsetParent && e.textContent.trim(); })) return "error shown instead of a stamp";
    const r = await download(p), st = await pngStats(p, r.bytes);
    if (st.w / st.h < 1.4 || st.w / st.h > 1.95) return `${st.w}×${st.h}: not cut to the 600×360 stamp`;
    if (st.red > st.opaque * 0.01) return `${st.red} of ${st.opaque} pixels painted red`;
    if ((await p.inputValue("#colour")) !== "keep") return "the colour list doesn't show what was used";
    const meta = await p.textContent("#outmeta");
    return /red ink|빨간 인주/.test(meta) ? null : "no note about the switch: " + meta;
  });
  both("stamp-image.html", "a square name seal with 인", async (p) => {
    await p.click('.tab[data-mode="make"]');
    await p.fill("#name", "홍길동"); await p.check("#yin");
    await p.click('.style[data-shape="square"]');
    await p.waitForSelector('.style.on[data-shape="square"]');
    await runTool(p);
    const st = await pngStats(p, (await download(p)).bytes);
    if (st.w !== 600 || st.h !== 600) return `${st.w}×${st.h}, expected 600×600`;
    if (st.red < 30000) return `only ${st.red} red pixels: the seal is missing or empty`;
    return null;
  });
  // the made stamps were drawn at 600 and scaled, so 1000 px was a blown-up 600 (no sharper, 3.5x the bytes; found
  // writing Tistory #28, 11/26). Drawn at the size itself, the soft edge stays about 1 px wide, so the edge pixels grow
  // about as the outline does: ×2.0 from 600 to 1000 (11/26), against ×5.9 for the blown-up 600 then live (v113).
  both("stamp-image.html", "a 1000 px name seal is drawn at 1000, not a blown-up 600", async (p) => {
    await p.click('.tab[data-mode="make"]'); await p.fill("#name", "홍길동");
    const soft = {};
    for (const size of ["600", "1000"]) {
      await p.selectOption("#size", size);
      await runTool(p);
      const st = await pngStats(p, (await download(p)).bytes);
      if (st.w !== +size) return `${st.w}×${st.h} for ${size}`;
      soft[size] = st.soft;
    }
    const k = soft["1000"] / soft["600"];
    return k < 3.5 ? null : `edge pixels ×${k.toFixed(2)} from 600 to 1000 (${soft["600"]} → ${soft["1000"]}): scaled, not drawn at 1000`;
  });
  both("stamp-image.html", "the button with no photo yet opens the picker", async (p) => {
    const [chooser] = await Promise.all([p.waitForEvent("filechooser", { timeout: 5000 }).catch(() => null), p.click("#go")]);
    if (!chooser) return "no file picker";
    await chooser.setFiles(F("stamp.jpg"));
    await p.waitForSelector("#dl", { state: "visible", timeout: 30000 }).catch(() => {});
    return (await p.isVisible("#dl")) ? null : "no stamp image after picking the photo";
  });
  both("stamp-image.html", "Stamp a PDF with it opens Sign PDF with the stamp", async (p) => {
    await p.click('.tab[data-mode="make"]'); await p.fill("#name", "홍길동");
    await runTool(p);
    await Promise.all([p.waitForNavigation({ waitUntil: "networkidle" }), p.click("#topdf")]);
    await p.waitForSelector("#handoff", { state: "visible", timeout: 15000 }).catch(() => {});
    return (await p.isVisible("#handoff")) ? null : "Sign PDF opened without the stamp";
  });
  // company seal (회사 직인): "직인 만들기" searches, and the name seal only takes four letters (11/25)
  both("stamp-image.html", "a square company seal spells (주) out and adds 대표이사인", async (p) => {
    await p.click('.tab[data-mode="company"]');
    await p.fill("#company", "(주) 예시상사");
    await p.waitForFunction(() => /주식회사예시상사대표이사인/.test(document.querySelector("#cinfo").textContent));
    if (!/13/.test(await p.textContent("#cinfo"))) return "letter count missing: " + (await p.textContent("#cinfo"));
    await p.waitForSelector('.style.on[data-shape="square"]');
    await runTool(p);
    const st = await pngStats(p, (await download(p)).bytes);
    if (st.w !== 600 || st.h !== 600) return `${st.w}×${st.h}, expected 600×600`;
    if (st.corners.some((a) => a !== 0)) return "corners are not transparent: " + st.corners.join(",");
    if (st.red < 60000 || st.red / st.opaque < 0.97) return `${st.red} red of ${st.opaque}: the seal is missing or not red`;
    const meta = await p.textContent("#outmeta");
    return /registered company seal|법인인감/.test(meta) ? null : "no note that it isn't a registered seal: " + meta;
  });
  both("stamp-image.html", "stamp-image.html#company opens the company tab; a round seal with 지인", async (p) => {
    const url = p.url().split("#")[0];
    await p.goto("about:blank");
    await p.goto(url + "#company", { waitUntil: "networkidle" });
    if (!(await p.isVisible("#company"))) return "the company tab didn't open from #company";
    await p.fill("#company", "예시상사");
    await select(p, "#suffix", "지인");
    await p.waitForSelector('#cshapes .style[data-shape="round"]');
    await p.click('#cshapes .style[data-shape="round"]');
    await p.waitForSelector('#cshapes .style.on[data-shape="round"]');
    await runTool(p);
    const bytes = (await download(p)).bytes, st = await pngStats(p, bytes);
    if (st.w !== 600 || st.h !== 600) return `${st.w}×${st.h}, expected 600×600`;
    if (st.corners.some((a) => a !== 0)) return "corners are not transparent: " + st.corners.join(",");
    if (st.red < 50000) return `only ${st.red} red pixels: the seal is missing or empty`;
    // the ending sits in the middle of the inner circle (v112 drew it half a letter right and down, over the line)
    const box = await p.evaluate(async (b64) => {
      const bmp = await createImageBitmap(await (await fetch("data:image/png;base64," + b64)).blob());
      const c = new OffscreenCanvas(bmp.width, bmp.height), x = c.getContext("2d");
      x.drawImage(bmp, 0, 0);
      const d = x.getImageData(0, 0, bmp.width, bmp.height).data, W = bmp.width, r = W * 0.24;
      let x0 = W, x1 = 0, y0 = W, y1 = 0;
      for (let y = 0; y < W; y++) for (let i = 0; i < W; i++) {
        if (d[(y * W + i) * 4 + 3] < 128 || Math.hypot(i - W / 2, y - W / 2) > r) continue;
        x0 = Math.min(x0, i); x1 = Math.max(x1, i); y0 = Math.min(y0, y); y1 = Math.max(y1, y);
      }
      return { dx: (x0 + x1) / 2 - W / 2, dy: (y0 + y1) / 2 - W / 2 };
    }, Buffer.from(bytes).toString("base64"));
    return Math.abs(box.dx) > 18 || Math.abs(box.dy) > 18 ? `the ending is off the middle by ${Math.round(box.dx)}, ${Math.round(box.dy)} px` : null;
  });
  // [ㄱ-힝] runs from U+3131 to U+D79D, so it takes in Hanja (U+4E00–9FFF) too: keep it that way
  both("stamp-image.html", "a Hanja company name goes in columns with the ending, like a Korean one", async (p) => {
    await p.click('.tab[data-mode="company"]');
    await p.fill("#company", "例示商事");
    await p.waitForFunction(() => /例示商事대표이사인/.test(document.querySelector("#cinfo").textContent)).catch(() => {});
    if (!(await p.isVisible("#suffix"))) return "the ending list is hidden for a Hanja name";
    const info = await p.textContent("#cinfo");
    return /例示商事대표이사인/.test(info) ? null : "expected 例示商事대표이사인 on the seal, got: " + info;
  });
  both("stamp-image.html", "the company seal asks for a name instead of making the example", async (p) => {
    await p.click('.tab[data-mode="company"]');
    await p.click("#go");
    await p.waitForSelector("#error", { state: "visible", timeout: 10000 }).catch(() => {});
    const err = (await p.textContent("#error")) || "";
    if (await p.isVisible("#dl")) return "made a seal with no company name";
    return /company name|회사 이름/.test(err) ? null : "expected an error asking for the company name, got: " + err;
  });

  // NEIS byte counter (Korean only): the 2026 기재요령 rule is 한글 3, 영문·숫자 1, Enter 1 byte;
  // symbols go by UTF-8 (space 1, · 2, “ 3)
  const NEIS = "/ko/neis-byte-counter.html";
  const neisText = (p) => p.$eval("#bytes", (e) => e.textContent);
  T.push({ name: `${NEIS} counts 한글 3, 영문·숫자 1, Enter 1`, url: NEIS, fn: async (p) => {
    if (await p.$eval("#max", (e) => e.textContent) !== "1,500") return "the first area is not 1,500 bytes (과목별 세특 500자)";
    await p.fill("#text", "가a1 \n·“");
    const b = await neisText(p);
    if (b !== "12") return `"가a1 ⏎·“" counted as ${b} bytes, expected 12 (3+1+1+1+1+2+3)`;
    if (await p.$eval("#nospace", (e) => e.textContent) !== "5") return "공백 제외 count is not 5";
    return (await p.isVisible("#overflow")) ? "overflow box shown under the limit" : null;
  } });
  T.push({ name: `${NEIS} 행특 300자: one character over shows the cut`, url: NEIS, fn: async (p) => {
    await p.selectOption("#area", { label: "행동특성 및 종합의견 — 300자 (900Byte)" });
    await p.fill("#text", "가".repeat(299) + "나다");
    if (await neisText(p) !== "903") return "301 한글 counted as " + (await neisText(p));
    if (!(await p.isVisible("#overflow"))) return "no overflow box at 903 / 900";
    if (await p.$eval("#overtext mark", (e) => e.textContent) !== "다") return "the highlighted part is not the last character";
    const left = await p.textContent("#left");
    return /3Byte 넘었어요.*1자/.test(left) ? null : "over message: " + left;
  } });
  // '학년 단위' only where the 2026 tables put a *: not on 세특 (고 과목별, 중 both) or 중 자유학기/출결
  T.push({ name: `${NEIS} per-year note only on starred areas`, url: NEIS, fn: async (p) => {
    const note = () => p.$eval("#note", (e) => e.textContent);
    const want = [["high", "과목별 세부능력", false], ["high", "개인별 세부능력", true], ["high", "행동특성", true],
      ["high", "출결상황", false], ["middle", "개인별 세부능력", false], ["middle", "자유학기 진로탐색", false],
      ["middle", "동아리활동", true], ["elem", "출결상황", true]];
    for (const [lv, start, yes] of want) {
      await p.selectOption("#level", lv);
      const label = await p.$$eval("#area option", (a, s) => (a.find((o) => o.textContent.startsWith(s)) || {}).textContent, start);
      if (!label) return `no ${start} for ${lv}`;
      await p.selectOption("#area", { label });
      if ((await note()).includes("학년 단위") !== yes) return `${lv} ${start}: per-year note ${yes ? "missing" : "shown"}`;
    }
    return null;
  } });
  T.push({ name: `${NEIS} 중학교 자유학기 and a typed byte limit`, url: NEIS, fn: async (p) => {
    await p.selectOption("#level", "middle");
    const opts = await p.$$eval("#area option", (a) => a.map((o) => o.textContent));
    if (!opts.some((o) => o.startsWith("자유학기 진로탐색활동 — 1,000자"))) return "no 자유학기 진로탐색활동 for 중학교";
    await p.selectOption("#area", "custom");
    await p.fill("#custom", "10");
    await p.fill("#text", "abcdefghijk");
    if (await p.$eval("#max", (e) => e.textContent) !== "10") return "typed limit not used";
    const left = await p.textContent("#left");
    return /1Byte 넘었어요/.test(left) ? null : "over message: " + left;
  } });

  // pasted form rules (sentences people really paste into Google): the box sets size and KB range
  // before any photo is added, and the file that comes out meets them
  const PASTED = [
    ["compress-id-photo.html", "width 140px,height 110px. image should not exceed 50kb. (jpg format)", { w: 140, h: 110, max: 50 }],
    ["compress-image-to-50kb.html", "Photo 200 x 230 pixels, file size 20 KB to 50 KB, JPG", { w: 200, h: 230, min: 20, max: 50 }],
    ["signature-image.html", "the signature must be in blue or black only. upload jpeg/jpg file with aspect ratio of signature (height : width) = 1 : r, where r must be between 2.75 and 3.75. signature must occupy 70-80% of the image. the file size should be between 3 kb and 300 kb",
      { ratio: [2.75, 3.75], min: 3, max: 300 }],
    ["compress-id-photo.html", "사진 크기는 400 x 500 픽셀로 변경되며 1 : 1.25 비율로 맞춰주셔야 사진이 정상적으로 보입니다. 파일은 50kbyte를 초과할 수 없습니다.", { w: 400, h: 500, max: 50 }],
    ["compress-id-photo.html", "크기: 가로 115~235픽셀, 세로 150~315픽셀 형식: PNG 파일 권장(JPG, GIF, PNG 파일 가능) 용량: 500KB 이하", { w: 235, h: 315, max: 500 }],
    // HSK test centre: the maximum has a note in brackets; a 177×236 photo has to be padded up to 50KB
    ["compress-id-photo.html", "사이즈 : 3X4 cm(177X236픽셀), 파일의 크기는 50KB 이상 1024KB(1MB) 이하, jpg, jpeg", { w: 177, h: 236, min: 50, max: 1024 }],
    ["compress-id-photo.html", "JPG, at least 600 pixels wide and 750 pixels tall, at least 50KB and no more than 6MB", { w: 600, h: 750, min: 50, max: 6000 }],
    // a times sign other than x/× (2027 국립한밭대 정시 요강 writes "3cm✕4cm"): cm at 200dpi
    ["compress-id-photo.html", "사진: 반명함판(3cm✕4cm), 정면 상반신, 100KB 이하 JPG", { w: 236, h: 315, max: 100 }],
  ];
  for (const [page, text, want] of PASTED) both(page, `pasted rules "${text.slice(0, 24)}…"`, async (p) => {
    const fold = await p.$("details.specs:not([open]) > summary");   // Korean ID photo page: folded into one line
    if (fold) await fold.click();
    if (!(await p.isVisible("#specs"))) return "the paste box is hidden before a file is added";
    await p.fill("#specs", text);
    await p.waitForSelector("#specsout:not([hidden])");
    const sig = page.startsWith("signature");
    if (sig) { await p.click('.tab[data-mode="upload"]'); await p.setInputFiles("#sigfile", F("sig.png")); await runTool(p); }
    else { await p.setInputFiles("#images", F("photo.jpg")); await photoResult(p); }
    const warn = sig ? "" : await p.$$eval("#result .warn", (a) => a.map((e) => e.textContent).join(" "));
    if (warn) return "result warning: " + warn.trim();
    const r = await download(p, sig ? "#dl" : "#result a[download]"), s = imageSize(r.bytes);
    if (!s) return "result is not an image";
    if (want.w && (s.w !== want.w || s.h !== want.h)) return `${s.w}×${s.h}, expected ${want.w}×${want.h}`;
    if (want.ratio && (s.w / s.h < want.ratio[0] || s.w / s.h > want.ratio[1])) return `${s.w}×${s.h}: width/height outside ${want.ratio.join("–")}`;
    if (r.bytes.length > want.max * 1000 || r.bytes.length < (want.min || 0) * 1024) return `${KB(r.bytes.length)} is outside ${want.min || 0}–${want.max}KB`;
    return null;
  });
  // the saved JPEG says the dpi the pasted print size was turned into pixels at, so it prints at that size (before
  // 12/10 a 3×4cm paste made 236×315 px but the file said 300 dpi = 2.0×2.7cm on paper); a pixel ceiling with a print
  // size (정부24 주민등록증 "해상도 900X1200 이내 … 3.5cm×4.5cm") makes the print size at 300 dpi, not a 900×1200 3:4 crop
  for (const [text, w, h, d] of [["사진: 반명함판(3cm✕4cm), 정면 상반신, 100KB 이하 JPG", 236, 315, 200],
    ["JPG형식 사진만 가능하며 용량은 1M이하(해상도 900X1200 이내) 입니다. 6개월 이내 촬영한 상반신 사진(가로3cm×세로4cm 또는 3.5cm×4.5cm)", 413, 531, 300]])
    both("compress-id-photo.html", `pasted print size ${w}×${h} saved at ${d} dpi`, async (p) => {
      const fold = await p.$("details.specs:not([open]) > summary");
      if (fold) await fold.click();
      await p.fill("#specs", text);
      await p.waitForSelector("#specsout:not([hidden])");
      await p.setInputFiles("#images", F("photo.jpg"));
      await photoResult(p);
      const b = (await download(p, "#result a[download]")).bytes, s = imageSize(b);
      if (!s || s.w !== w || s.h !== h) return `${s ? s.w + "×" + s.h : "not an image"}, expected ${w}×${h}`;
      const dpi = b[3] === 0xe0 && b[13] === 1 ? [(b[14] << 8) | b[15], (b[16] << 8) | b[17]] : null;
      return dpi && dpi[0] === d && dpi[1] === d ? null : `saved at ${dpi ? dpi.join("×") : "no"} dpi, expected ${d}`;
    });
  const live =["/ sharp mode", "/ko/ sharp mode", "/compress-pdf-to-1mb.html", "/compress-pdf-to-500kb.html keeps"];
  return T.filter((t) => (!filters.length || filters.some((f) => t.name.includes(f))) && (!LIVE || live.some((l) => t.name.startsWith(l))));
}

// ------------------------------------------------------------------ the page checks

async function pageChecks(browser) {
  const xml = await (await fetch(BASE + "/sitemap.xml")).text();
  const urls = [...xml.matchAll(/<loc>https:\/\/pdfslimio\.com([^<]*)<\/loc>/g)].map((m) => m[1]);
  const links = new Set(), fails = [];
  for (const u of urls) {
    const p = await open(browser, u, { mobile: true });
    // clientWidth, not innerWidth: a phone zooms out to fit a too-wide page, and innerWidth grows with it
    const over = await p.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
    if (over > 1) p.problems.push(`scrolls sideways by ${over}px at phone width`);
    // phones: the upload box says "tap" (no drag and drop there) and starts on the first screen
    // (an iPhone shows about 660px of a page under Safari's bars)
    const drop = await p.evaluate(() => { const d = document.querySelector(".drop"); return d && { top: d.getBoundingClientRect().top + scrollY, title: d.querySelector(".drop-title").textContent }; });
    if (drop && /drop|click|끌어다|클릭/i.test(drop.title)) p.problems.push(`upload box says "${drop.title}" on a phone`);
    if (drop && drop.top > 600) p.problems.push(`upload box starts at ${Math.round(drop.top)}px, below the first phone screen`);
    // guides: the tool button (or the photo tool itself) sits on the first phone screen, and a bar
    // with the button shows while reading but not over the end box (search visitors used to leave
    // before reaching any button)
    if (/\/guides\/.+\.html$/.test(u)) {
      const g = await p.evaluate(async () => {
        const top = document.querySelector(".cta-top, .guide-tool"), bar = document.querySelector(".cta-sticky"), end = document.querySelector(".cta-box");
        if (!top || !bar || !end) return "no tool or tool button under the intro";
        const y = top.getBoundingClientRect().top + scrollY;
        if (y > 600) return `tool button starts at ${Math.round(y)}px, below the first phone screen`;
        const wait = () => new Promise((r) => setTimeout(r, 300));
        scrollTo(0, y + 1200); await wait();
        if (!bar.classList.contains("on")) return "the button bar does not show while reading";
        end.scrollIntoView({ block: "center" }); await wait();
        if (bar.classList.contains("on")) return "the button bar still shows over the end box";
        scrollTo(0, 0); await wait();
        // the list at the end offers guides in the same language (picked by topic in gen_guides.py)
        const rel = [...document.querySelectorAll(".related a.guide-card")].map((a) => a.getAttribute("href"));
        const dir = location.pathname.replace(/[^/]*$/, "");
        if (rel.length < 3 || rel.some((h) => !h.startsWith(dir))) return `related guides: ${rel.join(", ") || "none"}`;
      });
      if (g) p.problems.push(g);
    }
    const ev = await p.evaluate(() => window.__ev.filter((e) => e[0] === "error").map((e) => e[1].kind + ": " + e[1].msg));
    p.problems.push(...ev.map((e) => "error event " + e));
    for (const h of await p.$$eval("a[href^='/'], img[src^='/'], link[href^='/'], script[src^='/']", (a) => a.map((e) => e.getAttribute("href") || e.getAttribute("src"))))
      links.add(h.split("#")[0]);
    if (p.problems.length) fails.push([u, p.problems]);
    await p.close2();
  }
  for (const l of links) {
    if (!l) continue;
    // gen_ko/gen_guides write ?v=0 and bump_versions puts the content hash in; a leftover 0 means a
    // year-long cached copy that never updates (ko.js went live like that on 6 November)
    if (/[?&]v=0$/.test(l)) fails.push([l, ["asset still has the ?v=0 placeholder: run tools/bump_versions.py"]]);
    const r = await fetch(BASE + l, { redirect: "follow" });
    if (r.status >= 400) fails.push([l, [`link returns HTTP ${r.status}`]]);
  }
  return { count: urls.length, links: links.size, fails };
}

// ------------------------------------------------------------------ main

// A server left over from an earlier run would answer instead of ours (ours can't bind the port),
// so the tests would quietly check whatever code that one was started with.
if (!LIVE && await fetch(BASE + "/").then(() => true, () => false)) {
  console.error(`Port ${PORT} is already in use (a test server from an earlier run?). Stop it and run again.`);
  fs.rmSync(TMP, { recursive: true, force: true });
  process.exit(2);
}
const WAITLIST = path.join(TMP, "waitlist");   // the ID photo pack waitlist (server WAITLIST_DIR), kept in the temp folder
fs.mkdirSync(WAITLIST);
const server = LIVE ? null : spawn("node", [path.join(ROOT, "server/server.cjs")], {
  env: { ...process.env, PORT: String(PORT), HOST: "127.0.0.1", DAILY_LIMIT: "100000", IP_DAILY_LIMIT: "100000", WAITLIST_DIR: WAITLIST },
  stdio: "ignore",
});
let code = 0;
try {
  for (let i = 0; i < 50; i++) { try { if ((await fetch(BASE + "/")).ok) break; } catch {} await new Promise((r) => setTimeout(r, 200)); }
  if (!HAS_GS) console.log("! Ghostscript not found: page counts and text are not checked");
  const browser = await chromium.launch({ channel: "chrome" });
  const failed = [];
  if (!onlyPages) {
    await makeFixtures(browser);
    for (const t of toolTests()) {
      const started = Date.now();
      const p = await open(browser, t.url, { mobile: MOBILE });
      let err;
      try { err = await t.fn(p); } catch (e) { err = e.message.split("\n")[0]; }
      const ev = await p.evaluate(() => window.__ev.filter((e) => e[0] === "error" && e[1].kind !== "shown").map((e) => e[1].kind + ": " + e[1].msg)).catch(() => []);
      const probs = [...p.problems, ...ev].filter((m) => !(p.expected && p.expected.test(m)));
      if (!err && probs.length) err = probs.join("; ");
      console.log(`${err ? "✗" : "✓"} ${t.name} (${((Date.now() - started) / 1000).toFixed(1)}s)${err ? "\n    " + err : ""}`);
      if (err) failed.push(t.name);
      await p.close2();
    }
  }
  if (onlyPages || !filters.length) {
    const r = await pageChecks(browser);
    for (const [u, probs] of r.fails) console.log(`✗ ${u}\n    ${probs.join("\n    ")}`);
    console.log(`${r.fails.length ? "✗" : "✓"} ${r.count} sitemap pages, ${r.links} internal links checked`);
    if (r.fails.length) failed.push("pages");
  }
  await browser.close();
  console.log(failed.length ? `\n${failed.length} failed` : "\nall passed");
  code = failed.length ? 1 : 0;
} catch (e) {
  console.error(e); code = 2;
} finally {
  if (server) server.kill();
  fs.rmSync(TMP, { recursive: true, force: true });
}
process.exit(code);
