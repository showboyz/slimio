const drop = $("drop");
const controls = $("controls");
const goBtn = $("go");
const result = $("result");
const list = $("list");
const dlzip = $("dlzip");
const prog = SlimIO.bindProgress("prog");

// ID photo presets: crop to this shape from the center, then scale to these pixels
const PRESETS = { "id-3x4": [354, 472], passport: [413, 531], "us-visa": [600, 600], "bank-photo": [200, 230],
     "kr-qnet": [300, 400], "kr-gosi": [137, 177], "kr-history": [120, 160], "upsc-photo": [450, 600],
     "kr-jobkorea": [103, 132], "kr-saramin": [100, 140], "kr-korcham": [400, 500], "kr-kpc": [225, 300],
     "kr-toeic": [300, 400], "kr-teps": [126, 165], "cn-visa": [354, 472], "kr-kuksiwon": [413, 531],
     "uk-eta": [600, 750], "pk-passport": [413, 531], "oci-photo": [600, 600],
     "kr-license": [413, 531], "kr-passport": [413, 531], "kr-resident": [413, 531], "in-evisa": [600, 600],
     "kr-arc": [413, 531], "vn-evisa": [472, 709], "cn-hsk": [115, 150], "cn-hsk-center": [177, 236],
     "kr-jlpt-yeongnam": [360, 480] };
// Korean exam sites: picking the size also picks a KB limit that passes their upload check
// (Q-Net: JPG ≤200KB; civil service: notices say under 100KB or 350KB; history exam: none stated;
// KCCI 컴활·워드: the upload page refuses over 50×1024 bytes; KPC ITQ: ≤500KB, 115–235 × 150–315 px;
// TOEIC: YBM's upload window takes a JPG up to 6MB and saves its own 300×400 crop, so 500KB is just
// "best quality"; TEPS: 126×165 px, ≤50KB JPG; Chinese visa (MFA photo rules, used by the visa
// centres' online form): JPEG 354×472 to 420×560 px and 40–120KB — 354×472 is the size the head
// rules are measured on, and the KB range goes into the custom fields since the list doesn't have it;
// KUKSIWON (health licensing exams: nurses, care workers, ...): JPG, at least 276×354 px (3.5×4.5cm at
// 200 dpi), no KB limit, and the photo goes on the licence, so 3.5×4.5 at 300 dpi and best quality;
// UK ETA (gov.uk photo guidance for online applications): JPG, at least 600×750 px, 50KB to 6MB — "no limit"
// and the KB targets below 50KB come out too small at that size, so 50–500KB;
// Pakistan online passport (onlinemrp.dgip.gov.pk photo requirements): 35×45 mm, JPG/PNG up to 20KB, no
// pixel size given, so 35×45 mm at 300 dpi like other passports;
// India OCI (ociservices.gov.in FAQ): square JPEG, 200×200 to 900×900 px, max 200KB;
// UPSC (upsconline.nic.in photo & signature instructions, Feb 2026): colour JPG of 20–200KB named "photo",
// face covering at least 3/4 of the photo, no pixel size. The old 20–300KB and "name and date on the
// photo" rules belong to the previous portal.
// Driver's licence (Police / KoROAD photo rules for the online licence office) and passport (MOFA, Gov24
// re-issue): JPG ≤500KB, 413×531 recommended, only 395–431 × 507–550 px accepted;
// resident ID card (Gov24 form examples): JPG only, 1MB and 900×1200 at most (re-issue example: 3MB),
// so 500KB fits both; India e-Visa (indianvisaonline.gov.in upload page): square JPG, at least
// 350×350 px, 10KB to 1MB counted as 1,000,000 bytes, so 600×600 under 500KB keeps clear of the edge.
// Vietnam e-Visa (evisa.gov.vn upload note and its upload check): 4×6 cm JPG, refused over 2×1024×1024 bytes
// ("Image size exceeds 2mb") and under 10×1024 ("The image quality is too low"), so 4×6 at 300 dpi, 10–1000KB;
// HSK: the HSK Korea office (hsk.or.kr FAQ) takes 115×150 px JPG of 50–500KB, the HSK test centre
// (hsk-korea.co.kr) 3×4 cm = 177×236 px JPG of 50KB–1MB (1024KB), so 50–1000KB.
// JLPT in Korea: the Busan committee (bsjlpt.or.kr 사진규정, Yeongnam test sites) takes jpg/gif/png/bmp of
// 30–200KB at 360×480 px; the Seoul/Jeju site (jlpt.or.kr) only says JPG, passport ratio, ≤1MB = kr-passport.
const PRESET_TARGET = { "kr-qnet": "200KB", "kr-gosi": "100KB", "kr-history": "100KB", "upsc-photo": "20-200KB",
     "kr-korcham": "50KB", "kr-kpc": "200KB",
     "kr-toeic": "500KB", "kr-teps": "50KB", "cn-visa": "40-120KB", "kr-kuksiwon": "500KB",
     "uk-eta": "50-500KB", "pk-passport": "20KB", "oci-photo": "200KB",
     "kr-license": "500KB", "kr-passport": "500KB", "kr-resident": "500KB", "in-evisa": "500KB",
     "vn-evisa": "10-1000KB", "cn-hsk": "50-500KB", "kr-arc": "0-95KB", "cn-hsk-center": "50-1000KB",
     "kr-jlpt-yeongnam": "30-200KB" };
// Korean IDs that use the passport photo rules (head 3.2–3.6cm of 4.5cm)
const PASSPORT_LIKE = ["passport", "kr-license", "kr-passport", "kr-resident"];
// Face guide drawn on the crop frame, as fractions of the frame: head oval (centre y, radii)
// and, for US visas, the band the eyes must sit in (31–44% from the top = 56–69% from the bottom).
const GUIDES = {
     default: { cy: 0.44, rx: 0.29, ry: 0.33 },
     "us-visa": { cy: 0.38, rx: 0.22, ry: 0.3, eyes: [0.31, 0.44] },   // head ≈ 60% (rule: 50–69%), eyes mid-band
     // 35×45mm passports (Korea, ICAO): top of the skull (not the hair) to chin 32–36mm = 71–80%
     // of the height. Oval = 34mm, from about 4.5mm below the top edge, leaving room for hair.
     passport: { cy: 0.48, rx: 0.36, ry: 0.378 },
     // YBM's upload window runs a face check: face width 52–72% of the photo, centred, eyes not in
     // the top 23%. A head filling the default oval (about 55–65% of the height) was refused as
     // too small; 65–75% passed, 84% was too big. Same oval as passports (head about 75%).
     "kr-toeic": { cy: 0.48, rx: 0.36, ry: 0.378 },
     // Chinese visa, on the 354×472 example: face 205 ± 14 px wide (58%), crown 10–70 px from the
     // top, eye line at least 256 px from the bottom (eyes no lower than 45.8% from the top);
     // paper photo: chin to crown 28–33 mm of 48 (58–69%). So the oval is the face (58% wide, eyes
     // near its middle), not the hair: with full hair, fitting the hair into an oval left the face
     // at 49% of the width.
     "cn-visa": { cy: 0.43, rx: 0.29, ry: 0.31, eyes: [0.30, 0.45] },
     // Pakistan passport: head (chin to crown) 29–34 mm of 45 = 64–76%; the oval is 70%
     "pk-passport": { cy: 0.47, rx: 0.33, ry: 0.35 },
     // OCI: the Ministry's photo sheet puts the head (hair to chin) at 25–35 mm of 51 mm = 49–69% of the
     // height ("80% coverage of face" is not defined anywhere); the oval is 62%, mid-range
     "oci-photo": { cy: 0.46, rx: 0.24, ry: 0.31 },
     // UPSC: "face must cover at least 75% of the area"; its accepted samples are cropped from the top of
     // the hair to just under the chin, ears near the sides. Photos with shoulders are refused.
     "upsc-photo": { cy: 0.47, rx: 0.4, ry: 0.45 },
};
for (const k of PASSPORT_LIKE) GUIDES[k] = GUIDES.passport;
// India e-Visa asks for the whole head, hair to chin, centred on a square: the OCI oval
GUIDES["in-evisa"] = GUIDES["oci-photo"];
// Korean alien registration card (Ministry of Justice photo rules): face 2.5–3.5 cm of the 4.5 cm
// height, both ears showing, eyes 2.2–3.2 cm above the bottom (HiKorea diagram: about 2.6 cm); the oval
// is the 3.0 cm middle, set high enough that a face filling it puts the eyes near 2.6 cm. The card itself
// takes a printed photo; HiKorea's online applications take a JPG photo of 95KB or less (MOJ stay
// manual, Nov 2026), hence the limit.
GUIDES["kr-arc"] = { cy: 0.44, rx: 0.27, ry: 0.333 };
// Upload pages that check the file name: UPSC only takes "photo.jpg".
const FILE_NAME = { "upsc-photo": "photo" };
const EXT = { jpeg: "jpg", webp: "webp", png: "png" };

// "200KB" -> bytes. Decimal (1KB = 1000 bytes) so the file passes whichever
// definition an upload form checks against.
// Also "20-50KB": a range, for forms with a minimum. parseSize gives the maximum.
function parseSize(s) {
     const m = String(s).match(/^(?:\d+-)?(\d+(?:\.\d+)?)\s*(kb|mb)$/i);
     return m ? Math.round(parseFloat(m[1]) * (m[2].toLowerCase() === "mb" ? 1e6 : 1e3)) : 0;
}
// Minimums use 1KB = 1024 bytes (the larger reading), maximums 1000: the file passes either way.
function parseMin(s) {
     const m = String(s).match(/^(\d+)-\d+\s*kb$/i);
     return m ? parseInt(m[1], 10) * 1024 : 0;
}

// Length of the JFIF header (APP0) right after SOI, or 0 if the JPEG doesn't start with one.
function jfifLength(b) {
     return b[2] === 0xff && b[3] === 0xe0 && String.fromCharCode(...b.subarray(6, 11)) === "JFIF\0" ? 2 + ((b[4] << 8) | b[5]) : 0;
}

// Fixed-size photos are saved at 300 dpi, so file properties show 3×4cm / 3.5×4.5cm and a form's
// "200 dpi or more" rule visibly passes (a canvas JPEG says "no unit", which Windows shows as 96 dpi).
// Only the JFIF header's density fields change; the size in bytes stays the same.
async function setJpegDpi(blob, dpi) {
     const b = new Uint8Array(await blob.arrayBuffer());
     if (!jfifLength(b)) return blob;
     b[13] = 1;   // units: dots per inch
     b[14] = b[16] = dpi >> 8;
     b[15] = b[17] = dpi & 0xff;
     return new Blob([b], { type: "image/jpeg" });
}

// A file under a form's minimum can't honestly get bigger as a picture, so we add inert
// padding: JPEG comment segments after the JFIF header. Viewers ignore them; the image is unchanged.
async function padJpeg(blob, min) {
     const bytes = new Uint8Array(await blob.arrayBuffer());
     const need = min - bytes.length + 256;
     if (need <= 256) return blob;
     const segs = [];
     for (let left = need; left > 0;) {
             const n = Math.min(left, 65000);
             const seg = new Uint8Array(4 + n).fill(0x20);
             seg[0] = 0xff; seg[1] = 0xfe; seg[2] = ((n + 2) >> 8) & 0xff; seg[3] = (n + 2) & 0xff;
             segs.push(seg);
             left -= n;
     }
     const at = 2 + jfifLength(bytes);
     return new Blob([bytes.subarray(0, at), ...segs, bytes.subarray(at)], { type: "image/jpeg" });
}

let files = [];
let urls = [];   // object URLs from the last run, revoked after the next one is shown

// ID photo pages (data-live on .tool): one photo is made as soon as it's added and made again
// after every change, so the next step is always the download button. With a separate
// "Compress" button first, people weren't sure which of the two buttons to press.
// Several photos at once still use the button.
const live = !!document.querySelector(".tool[data-live]");
const liveOn = () => live && files.length === 1;
let liveTimer = null, running = false, again = false;
let charged = false;   // this photo already counted against the daily limit
let limited = false;   // the daily limit was hit: don't ask the server again on every change
let gen = 0;           // bumped for every new set of files, so a late result for old ones is dropped
let fresh = false;     // a photo was just added: its first result brings the frame into view
function schedule(delay) {
     if (!liveOn()) return;
     result.classList.add("busy");   // dims the old result and blocks its download (style.css)
     clearTimeout(liveTimer);
     liveTimer = setTimeout(() => {
             liveTimer = null;
             if (running) again = true; else run();
     }, delay === undefined ? 300 : delay);
}

function setFiles(fileList) {
     const picked = [...fileList].filter(SlimIO.isImage);
     if (!picked.length) { SlimIO.showError(SlimIO.t("Please choose image files (JPG, PNG, WebP…).")); return; }
     SlimIO.clearError();
     files = picked;
     gen++;
     charged = false;
     fresh = true;
     const total = files.reduce((s, f) => s + f.size, 0);
     drop.querySelector(".drop-title").textContent = files.length === 1
             ? files[0].name
             : SlimIO.t("{n} images", { n: files.length });
     drop.querySelector(".drop-or").textContent = SlimIO.formatSize(total);
     controls.classList.remove("hidden");
     result.style.display = "none";
     result.classList.remove("busy");
     goBtn.disabled = false;
     goBtn.parentElement.style.display = liveOn() ? "none" : "";   // the .run-row
     SlimIO.refreshStatus();
     previewReady = loadPreview();
     schedule(0);
}

SlimIO.acceptHeic($("images"));   // computers: let the file dialog show HEIC files too (lib.js)
drop.addEventListener("click", () => $("images").click());
$("images").addEventListener("change", () => setFiles($("images").files));
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.classList.add("drag"); });
drop.addEventListener("dragleave", () => drop.classList.remove("drag"));
drop.addEventListener("drop", (e) => {
     e.preventDefault();
     drop.classList.remove("drag");
     if (e.dataTransfer.files.length) setFiles(e.dataTransfer.files);
});

goBtn.addEventListener("click", run);

// Decode with EXIF orientation applied. iPhone HEIC photos go through the decoder in lib.js;
// the drop box says "Opening HEIC photos…" meanwhile.
async function loadImage(file) {
     const img = await SlimIO.openImage(file, drop.querySelector(".drop-or"));
     if (!img) throw new Error(SlimIO.t("This image can't be opened in this browser. Save it as JPG and try again."));
     return img;
}

// The custom size boxes. Two small numbers (3 × 4, 3.5 × 4.5) are centimetres, not pixels: people
// typed the print size of their ID photo there. They become pixels at 300 dpi, as in the presets.
function customSize() {
     const w = Number($("cw").value), h = Number($("ch").value);
     if (w > 0 && h > 0 && w < 16 && h < 16) return { w: Math.round((w / 2.54) * 300), h: Math.round((h / 2.54) * 300), cm: [w, h] };
     return { w: Math.round(w), h: Math.round(h) };
}
// Resize choice: a preset key, a max side ("1920"), or [w, h] for a custom pixel size.
// null when the custom size is out of range.
function resizeChoice() {
     const v = $("resize").value;
     if (v !== "custom") return v;
     const { w, h } = customSize();
     return w >= 16 && w <= 4000 && h >= 16 && h <= 4000 ? [w, h] : null;
}
const sizeNote = document.createElement("div");   // under the boxes: how centimetres were read, or what's wrong
sizeNote.className = "hint";
sizeNote.hidden = true;
$("custom").after(sizeNote);
function syncCustom() {
     const on = $("resize").value === "custom", s = customSize();
     $("custom").hidden = !on;
     sizeNote.hidden = !on || !(s.cm || !resizeChoice());
     sizeNote.textContent = s.cm
             ? SlimIO.t("Read as {w} × {h} cm: the photo is made {pw} × {ph} pixels (300 dpi).", { w: s.cm[0], h: s.cm[1], pw: s.w, ph: s.h })
             : SlimIO.t("Enter a width and height between 16 and 4000 pixels.");
}
$("resize").addEventListener("change", syncCustom);
for (const id of ["cw", "ch"]) $(id).addEventListener("input", syncCustom);
// live pages: remake the photo after any change (typed numbers wait a little longer)
for (const id of ["resize", "target", "format"]) $(id).addEventListener("change", () => schedule());
for (const id of ["kmin", "kmax", "cw", "ch"]) $(id).addEventListener("input", () => schedule(600));

// Size tiles (ID photo page): a friendlier front for the Resize select.
const tiles = document.querySelectorAll(".preset[data-resize]");
function syncTiles() {
     tiles.forEach((t) => t.classList.toggle("on", t.dataset.resize === $("resize").value));
}
tiles.forEach((t) => t.addEventListener("click", () => {
     $("resize").value = t.dataset.resize;
     $("resize").dispatchEvent(new Event("change"));
}));
$("resize").addEventListener("change", syncTiles);
$("resize").addEventListener("change", () => {
     const t = PRESET_TARGET[$("resize").value];
     if (!t) return;
     if ([...$("target").options].some((o) => o.value === t)) $("target").value = t;
     else {   // a range the list doesn't have: fill in the custom range
             const [lo, hi] = t.match(/\d+/g);
             $("target").value = "custom"; $("kmin").value = lo; $("kmax").value = hi;
     }
     $("target").dispatchEvent(new Event("change"));
});
$("target").addEventListener("change", () => { $("krange").hidden = $("target").value !== "custom"; });
$("krange").hidden = $("target").value !== "custom";

// Pasted form requirements -> exact pixel size, KB range and format (js/specs.js).
// A print size (cm/mm) the box turned into pixels at some dpi: the saved JPEG says that dpi, so it prints at the size
// the form asked for. 2026-12-10: 3.5×4.5cm became 276×354 px (200 dpi) but the file said 300 dpi = 2.3×3.0cm printed.
let pasted = null;   // { w, h, dpi } while the size boxes still hold what the paste box put there
for (const id of ["cw", "ch"]) $(id).addEventListener("input", () => { pasted = null; });
function applySpecs() {
     const out = $("specsout");
     const r = SlimSpecs.parse($("specs").value);
     if (!r) { out.hidden = true; return; }
     const found = [];
     if (r.w && r.h) {
             $("resize").value = "custom"; $("cw").value = r.w; $("ch").value = r.h;
             pasted = r.usedDpi ? { w: r.w, h: r.h, dpi: r.usedDpi } : null;
             $("resize").dispatchEvent(new Event("change"));
             found.push(`${r.w}×${r.h} px`);
     }
     if (r.minKB || r.maxKB) {
             $("target").value = "custom"; $("krange").hidden = false;
             $("kmin").value = r.minKB || ""; $("kmax").value = r.maxKB || "";
             found.push(r.minKB && r.maxKB ? `${r.minKB}–${r.maxKB} KB` : r.maxKB ? SlimIO.t("under {kb} KB", { kb: r.maxKB }) : SlimIO.t("at least {kb} KB", { kb: r.minKB }));
     }
     if (r.format) { $("format").value = r.format; found.push(r.format === "png" ? "PNG" : "JPG"); }
     if (found.length) schedule();
     out.hidden = false;
     out.className = "specs-out" + (found.length ? "" : " none");
     out.textContent = found.length
             ? "✓ " + SlimIO.t("Set to") + " " + found.join(" · ") + (r.notes.includes("no-dpi") ? " — " + SlimIO.t("cm/mm converted at 200 dpi; check the result") : "")
             : SlimIO.t("Couldn't find sizes in that text — set them below.");
}
let specsTimer = null;
$("specs").addEventListener("input", () => { clearTimeout(specsTimer); specsTimer = setTimeout(applySpecs, 300); });
// Korean ID photo page: the paste box is folded (<details>); a link to #specs opens it
{
     const box = $("specs").closest("details");
     if (box && location.hash === "#specs") { box.open = true; $("specs").focus({ preventScroll: true }); }
}

// A guide with the tool in it (tools/gen_guide_tools.py) starts at its exam's size
{
     const d = document.querySelector(".tool[data-preset]");
     if (d) { $("resize").value = d.dataset.preset; $("resize").dispatchEvent(new Event("change")); }
}
// ?resize=bank-photo&target=50KB preselects options (links from guide pages)
{
     const q = new URLSearchParams(location.search);
     for (const [param, id] of [["resize", "resize"], ["target", "target"]]) {
             const v = q.get(param), sel = $(id);
             if (v && [...sel.options].some((o) => o.value === v)) { sel.value = v; sel.dispatchEvent(new Event("change")); }
     }
}
syncTiles();
syncCustom();   // the browser may restore "custom" on back/refresh

// Source rectangle for a fixed-size output: the largest box of the right shape, shrunk by
// `crop.z` and centered on (crop.fx, crop.fy) — fractions of the image — or the middle.
function cropRect(w, h, tw, th, crop) {
     const aspect = tw / th;
     let sw = w, sh = h;
     if (w / h > aspect) sw = h * aspect; else sh = w / aspect;
     const z = (crop && crop.z) || 1;
     sw /= z; sh /= z;
     const clamp = (v, lo, hi) => Math.min(Math.max(v, lo), hi);
     const cx = clamp(crop ? crop.fx * w : w / 2, sw / 2, w - sw / 2);
     const cy = clamp(crop ? crop.fy * h : h / 2, sh / 2, h - sh / 2);
     return { sx: cx - sw / 2, sy: cy - sh / 2, sw, sh };
}

function geometry(w, h, resize, crop) {
     const box = Array.isArray(resize) ? resize : PRESETS[resize];
     if (box) {
             const [tw, th] = box;
             return { ...cropRect(w, h, tw, th, crop), dw: tw, dh: th, fixed: true };
     }
     const max = parseInt(resize, 10) || 0;
     const s = max && Math.max(w, h) > max ? max / Math.max(w, h) : 1;
     return { sx: 0, sy: 0, sw: w, sh: h, dw: Math.round(w * s), dh: Math.round(h * s), fixed: false };
}

// True if a JPEG carries an APP1 segment (EXIF/XMP: location, orientation, ...).
function jpegHasApp1(b) {
     for (let i = 2; i + 4 <= b.length && b[i] === 0xff;) {
             const marker = b[i + 1];
             if (marker === 0xe1) return true;
             if (marker === 0xda) return false;   // image data starts; no more metadata
             i += 2 + ((b[i + 2] << 8) | b[i + 3]);
     }
     return false;
}

function draw(img, g, scale, format) {
     const c = document.createElement("canvas");
     c.width = Math.max(1, Math.round(g.dw * scale));
     c.height = Math.max(1, Math.round(g.dh * scale));
     const ctx = c.getContext("2d");
     if (format === "jpeg") { ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height); }   // JPG has no transparency
     ctx.imageSmoothingQuality = "high";
     ctx.drawImage(img, g.sx, g.sy, g.sw, g.sh, 0, 0, c.width, c.height);
     return c;
}

function encode(canvas, format, quality) {
     return new Promise((resolve, reject) =>
             canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("encode failed"))), "image/" + format, quality));
}

// Best-looking image that fits `target` bytes: search JPEG/WebP quality first,
// then scale down 20% at a time. PNG is lossless, so only scaling helps there.
// `decoded`: the photo already decoded for the crop preview (live pages remake it often).
async function compressOne(file, opts, crop, decoded) {
     const img = decoded || await loadImage(file);
     try {
             const r = await shrink(img, opts, crop);
             // Never hand back a bigger file than the user gave us when nothing else had to change.
             // A JPEG with EXIF still gets the re-encoded copy, so location data is always removed.
             const unchanged = file.type === "image/" + opts.format && r.w === img.width && r.h === img.height;
             if (unchanged && r.blob.size >= file.size && (!opts.target || file.size <= opts.target)) {
                     const orig = new Uint8Array(await file.arrayBuffer());
                     if (opts.format !== "jpeg" || !jpegHasApp1(orig)) return { blob: file, w: img.width, h: img.height, fits: true, kept: true };
             }
             return r;
     } finally {
             if (!decoded && img.close) img.close();
     }
}

// US visa photos must not be compressed more than 20:1 (at least 54KB for 600×600), so a
// very smooth photo that fits easily is saved at a higher quality instead. Same for a form's
// minimum KB (Chinese visa: 40KB at 354×472): real detail first, padding only if still short.
async function atLeast(c, opts, b) {
     const floor = Math.max(opts.floor || 0, opts.min || 0);
     for (const q of [0.96, 0.99, 1]) {
             if (!floor || b.size >= floor) break;
             const n = await encode(c, opts.format, q);
             if (n.size > opts.target) break;
             b = n;
     }
     return b;
}

async function shrink(img, opts, crop) {
     const g = geometry(img.width, img.height, opts.resize, crop);
     const lossy = opts.format !== "png";
     if (!opts.target) {
             const c = draw(img, g, 1, opts.format);
             return { blob: await encode(c, opts.format, lossy ? 0.82 : undefined), w: c.width, h: c.height, fits: true };
     }
     let smallest = null;
     for (let scale = 1, step = 0; step < 10; step++, scale *= 0.8) {
             const c = draw(img, g, scale, opts.format);
             const out = (blob) => ({ blob, w: c.width, h: c.height });
             if (!lossy) {
                     const b = await encode(c, opts.format);
                     if (b.size <= opts.target) return { ...out(b), fits: true };
                     if (!smallest || b.size < smallest.blob.size) smallest = out(b);
             } else {
                     let hi = 0.92, lo = 0.3;
                     const top = await encode(c, opts.format, hi);
                     if (top.size <= opts.target) return { ...out(await atLeast(c, opts, top)), fits: true };
                     let fit = await encode(c, opts.format, lo);
                     if (fit.size <= opts.target) {
                             for (let i = 0; i < 6; i++) {
                                     const mid = (lo + hi) / 2;
                                     const b = await encode(c, opts.format, mid);
                                     if (b.size <= opts.target) { fit = b; lo = mid; } else hi = mid;
                             }
                             return { ...out(fit), fits: true };
                     }
                     if (!smallest || fit.size < smallest.blob.size) smallest = out(fit);
             }
             if (g.fixed) break;   // ID photos and custom sizes must keep their pixel size
     }
     return { ...smallest, fits: false };
}

// ---- crop preview: shown for ID / passport / custom sizes, set on the first photo ----
const cropBox = $("crop");
const cv = $("cropcv");
const zoom = $("zoom");
let preview = null;           // decoded first photo
let previewOf = null;         // the file it was decoded from
let previewReady = Promise.resolve();
let crop = { fx: 0.5, fy: 0.5, z: 1 };
let view = null;              // how the photo is laid out on the canvas: { s, ox, oy }

async function loadPreview() {
     if (preview && preview.close && !running) preview.close();   // a live run may still be drawing it
     preview = previewOf = null;
     crop = { fx: 0.5, fy: 0.5, z: 1 };
     zoom.value = 100;
     const f = files[0];
     try {
             const img = await loadImage(f);
             if (files[0] !== f) { if (img.close) img.close(); return; }   // another photo was picked meanwhile
             preview = img;
             previewOf = f;
     } catch (e) { /* HEIC etc: the run shows the error */ }
     syncCrop();
}

function outputBox() {
     const r = resizeChoice();
     return Array.isArray(r) ? r : PRESETS[r] || null;
}

function cropState() {
     return cropBox.hidden ? null : { ...crop };
}

function syncCrop() {
     const box = outputBox();
     cropBox.hidden = !(preview && box);
     if (cropBox.hidden) return;
     $("crophint").textContent = files.length > 1
             ? SlimIO.t("Drag the frame to set the crop on the first photo. The others are cropped from the center.")
             : $("resize").value === "us-visa"
             ? SlimIO.t("Drag the frame and zoom: head inside the oval, eyes between the two dotted lines.")
             : $("resize").value === "cn-visa"
             ? SlimIO.t("Drag the frame and zoom until your face fills the oval's width and your eyes sit between the two dotted lines.")
             : $("resize").value === "kr-kuksiwon"   // the photo must come from a studio: a scan or the studio's file
             ? SlimIO.t("Scanned a printed photo? Zoom and drag until the frame sits just inside the photo's edges. Otherwise keep your face inside the guide.")
             : $("resize").value === "upsc-photo"
             ? SlimIO.t("Zoom in until your head fills the frame: hair at the top, chin near the bottom, both ears showing. UPSC refuses photos with shoulders. It is saved as photo.jpg.")
             : PASSPORT_LIKE.includes($("resize").value)
             ? SlimIO.t("Drag the frame and zoom until your head, from the top of the skull (not the hair) to the chin, fills the oval.")
             : SlimIO.t("Drag the frame so your face sits inside the guide.");
     if (liveOn()) $("crophint").textContent += " " + SlimIO.t("The photo below follows the frame.");
     drawCrop();
}

function drawCrop() {
     const box = outputBox();
     if (!preview || !box) return;
     const dpr = window.devicePixelRatio || 1;
     const W = cv.clientWidth || 520;
     const H = Math.min(420, Math.round(W * preview.height / preview.width));
     cv.style.height = H + "px";
     cv.width = Math.round(W * dpr);
     cv.height = Math.round(H * dpr);
     const ctx = cv.getContext("2d");
     ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
     const s = Math.min(W / preview.width, H / preview.height);
     view = { s, ox: (W - preview.width * s) / 2, oy: (H - preview.height * s) / 2 };
     ctx.clearRect(0, 0, W, H);
     ctx.drawImage(preview, view.ox, view.oy, preview.width * s, preview.height * s);

     const r = cropRect(preview.width, preview.height, box[0], box[1], crop);
     const x = view.ox + r.sx * s, y = view.oy + r.sy * s, w = r.sw * s, h = r.sh * s;
     // dim everything outside the frame
     ctx.fillStyle = "rgba(8, 10, 14, 0.62)";
     ctx.beginPath();
     ctx.rect(0, 0, W, H);
     ctx.rect(x, y, w, h);
     ctx.fill("evenodd");
     // frame + face guide (head roughly 70% of the photo height, eyes a little above the middle)
     ctx.strokeStyle = "#46e0a0";
     ctx.lineWidth = 2;
     ctx.strokeRect(x + 1, y + 1, w - 2, h - 2);
     ctx.setLineDash([5, 5]);
     ctx.strokeStyle = "rgba(255, 255, 255, 0.75)";
     ctx.lineWidth = 1.5;
     const gd = GUIDES[$("resize").value] || GUIDES.default;
     ctx.beginPath();
     ctx.ellipse(x + w / 2, y + h * gd.cy, w * gd.rx, h * gd.ry, 0, 0, Math.PI * 2);
     ctx.stroke();
     if (gd.eyes) {
             ctx.strokeStyle = "rgba(70, 224, 160, 0.8)";
             ctx.setLineDash([3, 6]);
             for (const f of gd.eyes) {
                     ctx.beginPath();
                     ctx.moveTo(x + w * 0.12, y + h * f);
                     ctx.lineTo(x + w * 0.88, y + h * f);
                     ctx.stroke();
             }
     }
     ctx.setLineDash([]);
}

// Drag anywhere on the photo: the frame follows the pointer.
let drag = null;
cv.addEventListener("pointerdown", (e) => {
     if (!view) return;
     cv.setPointerCapture(e.pointerId);
     cv.classList.add("dragging");
     drag = { x: e.offsetX, y: e.offsetY, fx: crop.fx, fy: crop.fy };
     const r = cropRect(preview.width, preview.height, ...outputBox(), crop);
     const px = (e.offsetX - view.ox) / view.s, py = (e.offsetY - view.oy) / view.s;
     if (px < r.sx || px > r.sx + r.sw || py < r.sy || py > r.sy + r.sh) {   // outside the frame: jump there
             crop.fx = px / preview.width;
             crop.fy = py / preview.height;
             settle();
             drag = { x: e.offsetX, y: e.offsetY, fx: crop.fx, fy: crop.fy };
             drawCrop();
     }
});
cv.addEventListener("pointermove", (e) => {
     if (!drag) return;
     crop.fx = drag.fx + (e.offsetX - drag.x) / view.s / preview.width;
     crop.fy = drag.fy + (e.offsetY - drag.y) / view.s / preview.height;
     settle();
     drawCrop();
});
const endDrag = () => { if (drag) schedule(); drag = null; cv.classList.remove("dragging"); };
cv.addEventListener("pointerup", endDrag);
cv.addEventListener("pointercancel", endDrag);

// Keep the stored center where the frame actually is (the frame can't leave the photo).
function settle() {
     const r = cropRect(preview.width, preview.height, ...outputBox(), crop);
     crop.fx = (r.sx + r.sw / 2) / preview.width;
     crop.fy = (r.sy + r.sh / 2) / preview.height;
}

zoom.addEventListener("input", () => { crop.z = zoom.value / 100; settle(); drawCrop(); schedule(); });
$("cropreset").addEventListener("click", () => { crop = { fx: 0.5, fy: 0.5, z: 1 }; zoom.value = 100; drawCrop(); schedule(); });
$("resize").addEventListener("change", syncCrop);
$("cw").addEventListener("input", syncCrop);
$("ch").addEventListener("input", syncCrop);
window.addEventListener("resize", () => { if (!cropBox.hidden) drawCrop(); });

async function run() {
     if (!files.length) return;
     if (!liveOn()) return make(false);
     running = true;
     try {
             await previewReady;
             await make(true);
     } finally {
             running = false;
             if (again && liveOn()) { again = false; run(); }
             else if (!liveTimer) result.classList.remove("busy");
     }
}

// auto: a live remake. No button or progress bar, and the result stays where it is.
async function make(auto) {
     SlimIO.clearError();
     const my = gen;
     const resize = resizeChoice();
     if (!resize) {
             // while typing (live remake) the note under the boxes says it; the error box is for the button
             if (auto) result.style.display = "none";
             else SlimIO.showError(SlimIO.t("Enter a width and height between 16 and 4000 pixels."));
             return;
     }
     if (!auto) {
             goBtn.disabled = true;
             goBtn.textContent = SlimIO.t("Compressing…");
             prog.show();
             result.style.display = "none";
     }
     const old = urls;
     urls = [];
     const label = $("target").value;
     const custom = label === "custom";
     const opts = custom
             ? { target: Number($("kmax").value) > 0 ? Number($("kmax").value) * 1000 : 0,
                 min: Number($("kmin").value) > 0 ? Number($("kmin").value) * 1024 : 0, resize, format: $("format").value }
             : { target: parseSize(label), min: parseMin(label), resize, format: $("format").value };
     if (resize === "us-visa" && opts.format === "jpeg") opts.floor = 600 * 600 * 3 / 20;
     try {
             if (!auto || !charged) {   // a live photo counts once, however often it's remade
                     const check = limited ? { ok: false } : await SlimIO.consume();
                     if (check && !check.ok) {
                             SlimIO.showError(SlimIO.t("Daily limit reached. Come back tomorrow."));
                             if (auto) { limited = true; result.style.display = "none"; }
                             return;
                     }
                     charged = true;
             }

             const done = [];
             for (let i = 0; i < files.length; i++) {
                     const file = files[i];
                     try {
                             const decoded = auto && previewOf === file ? preview : null;
                             const r = await compressOne(file, opts, i === 0 ? cropState() : null, decoded);   // the frame is set on the first photo
                             if (opts.format === "jpeg" && !r.kept && (Array.isArray(resize) || PRESETS[resize])) {
                                     const fromPaste = pasted && Array.isArray(resize) && resize[0] === pasted.w && resize[1] === pasted.h;
                                     r.dpi = fromPaste ? pasted.dpi : 300;
                                     r.blob = await setJpegDpi(r.blob, r.dpi);
                             }
                             if (opts.min && opts.format === "jpeg" && r.blob.size < opts.min) {
                                     r.blob = await padJpeg(r.blob, opts.min);
                                     r.padded = true;
                             }
                             const base = FILE_NAME[resize] || file.name.replace(/\.[^.]+$/, "") + "_slimio";
                             done.push({ file, ...r, name: base + "." + EXT[opts.format] });
                     } catch (e) {
                             done.push({ file, error: e.message });
                     }
                     prog.set(((i + 1) / files.length) * 100);
             }
             if (my !== gen) return;   // other photos were picked while this ran
             showResult(done, label === "custom" ? ($("kmax").value ? $("kmax").value + "KB" : "") : label, auto);
     } catch (e) {
             SlimIO.showError(SlimIO.t("Compression failed: {msg}", { msg: e.message }));
     } finally {
             if (!auto) {
                     goBtn.disabled = false;
                     goBtn.textContent = SlimIO.t("Compress images");
                     prog.hide();
             }
             old.forEach((u) => URL.revokeObjectURL(u));
     }
}

function showResult(done, label, auto) {
     list.replaceChildren();
     let before = 0, after = 0;
     const ok = done.filter((d) => d.blob);
     for (const d of done) {
             const li = document.createElement("li");
             const info = document.createElement("div");
             info.className = "info";
             const name = document.createElement("div");
             name.className = "name";
             name.textContent = d.blob ? d.name : d.file.name;
             const meta = document.createElement("div");
             meta.className = "meta";
             if (d.blob) {
                     before += d.file.size;
                     after += d.blob.size;
                     const url = URL.createObjectURL(d.blob);
                     urls.push(url);
                     const thumb = document.createElement("img");
                     thumb.className = "thumb";
                     thumb.src = url;
                     thumb.alt = "";
                     li.appendChild(thumb);
                     meta.textContent = `${SlimIO.formatSize(d.file.size)} → ${SlimIO.formatSize(d.blob.size)} · ${d.w}×${d.h}${d.dpi ? " · " + d.dpi + "dpi" : ""}`;
                     if (d.kept) meta.append(" · " + SlimIO.t("already optimized, kept as is"));
                     if (d.padded) meta.append(" · " + SlimIO.t("padded to the minimum size; the image is unchanged"));
                     if (label && !d.fits) {
                             const warn = document.createElement("span");
                             warn.className = "warn";
                             warn.textContent = " · " + SlimIO.t("✗ over {size}", { size: label });
                             meta.appendChild(warn);
                     }
                     const a = document.createElement("a");
                     a.href = url;
                     a.download = d.name;
                     a.addEventListener("click", () => SlimIO.trackDownload());
                     a.textContent = SlimIO.t("↓ Download");
                     if (done.length === 1) { li.classList.add("one"); a.className = "dl"; }   // one photo: a full-width button
                     info.append(name, meta);
                     li.append(info, a);
             } else {
                     const warn = document.createElement("span");
                     warn.className = "warn";
                     warn.textContent = d.error;
                     meta.appendChild(warn);
                     info.append(name, meta);
                     li.appendChild(info);
             }
             list.appendChild(li);
     }
     // never round a real file down to "−100%"
     const pct = before ? Math.min(Math.round((1 - after / before) * 100), after > 0 ? 99 : 100) : 0;
     const change = pct > 0 ? `−${pct}%` : pct < 0 ? `+${-pct}%` : "0%";
     $("total").textContent = ok.length
             ? SlimIO.t("Total: {before} → {after} ({change})", { before: SlimIO.formatSize(before), after: SlimIO.formatSize(after), change })
             : "";
     dlzip.style.display = ok.length > 1 ? "inline-block" : "none";
     dlzip.onclick = async (e) => {
             e.preventDefault();
             const zip = new JSZip();
             const used = new Set();
             for (const d of ok) {
                     let n = d.name, k = 1;
                     while (used.has(n)) n = d.name.replace(/(\.[^.]+)$/, `_${k++}$1`);   // same file names in a batch
                     used.add(n);
                     zip.file(n, d.blob);
             }
             const blob = await zip.generateAsync({ type: "blob" });
             SlimIO.download(new Uint8Array(await blob.arrayBuffer()), "slimio_images.zip", "application/zip");
     };
     result.style.display = "block";
     SlimIO.reveal(result, auto ? { scroll: false } : undefined);   // a live remake must not pull the page away from the frame
     if (auto && fresh) { fresh = false; bringFrame(); }
}

// Right after a photo is added, the frame and the result can be a long way down the page
// (under the exam chips and the paste box). Scroll to the frame once, not on later remakes.
function bringFrame() {
     const el = cropBox.hidden ? result : cropBox;
     const r = el.getBoundingClientRect();
     if (r.top < innerHeight * 0.6 && r.top >= 0) return;
     const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
     el.scrollIntoView({ block: "start", behavior: still ? "auto" : "smooth" });
}

SlimIO.refreshStatus();
