const http = require("http");
const fs = require("fs");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");
const crypto = require("crypto");

const PORT = process.env.PORT || 3001;
const HOST = process.env.HOST || "0.0.0.0";
const DAILY_LIMIT = parseInt(process.env.DAILY_LIMIT || "20", 10);           // per browser
const IP_DAILY_LIMIT = parseInt(process.env.IP_DAILY_LIMIT || "200", 10);   // safety cap per IP
const STATS_KEY = process.env.STATS_KEY || "";                              // /api/stats is off without it
const PUBLIC_DIR = process.env.PUBLIC_DIR || path.join(__dirname, "..", "public");
const MAX_UPLOAD = 50 * 1024 * 1024; // 256MB machine: cap uploads so one request can't OOM it
const LEVELS = new Set(["screen", "ebook", "printer", "prepress"]);
// Waitlist of the ID photo 'complete pack' demand test (HANDOFF 2-118): e-mails go to
// WAITLIST_DIR/waitlist.jsonl, which must be a Fly volume (the machine's own disk is replaced on
// every deploy). Without WAITLIST_DIR, or if it doesn't exist, nothing is kept and /api/waitlist answers 503.
const WAITLIST_DIR = process.env.WAITLIST_DIR || "";
const WAITLIST_FILE = WAITLIST_DIR && fs.existsSync(WAITLIST_DIR) ? path.join(WAITLIST_DIR, "waitlist.jsonl") : "";
const WAITLIST_USES = new Set(["job", "exam", "id", "etc"]);

// One Ghostscript job at a time: on a 256MB machine a traffic spike with several
// big PDFs in parallel would run out of memory. Extra requests wait in line; once
// the line is full we answer 503 and the page falls back to in-browser compression.
const MAX_GS = 1, MAX_WAITING = 10;
// A compress request must answer before Cloudflare gives up on it (HTTP 524 after 100 s, counted from
// the start of the request, upload and waiting in line included). Every Ghostscript pass gets only
// what is left of this budget; until 2026-11-28 each pass had its own 60 s, so a big PDF going
// through several passes for a 1MB target got cut by Cloudflare (524) or killed at 60 s ("gs exit null").
const REQ_BUDGET_MS = parseInt(process.env.GS_BUDGET_MS || "85000", 10);
let gsRunning = 0;
const gsWaiting = [];
function acquireGs() {
   if (gsRunning < MAX_GS) { gsRunning++; return Promise.resolve(); }
   if (gsWaiting.length >= MAX_WAITING) return null;
   return new Promise((resolve) => gsWaiting.push(resolve));
}
function releaseGs() {
   const next = gsWaiting.shift();
   if (next) next(); else gsRunning--;
}

const MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "application/javascript",
    ".json": "application/json",
    ".xml": "application/xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
    ".wasm": "application/wasm",   // qpdf for Unlock PDF (public/vendor)
};

// Daily free uses, counted per browser (a random ID the page keeps in localStorage and sends
// as X-Device), with a much higher cap per IP. Mobile carriers put many people behind one IP
// (CGNAT), so a per-IP limit alone would block strangers who never used the site.
// Requests without a device ID (old cached pages) fall back to the old per-IP limit.
// Everything lives in memory and is cleared daily. Logs carry only a salted IP hash whose
// salt changes every day, so they can't be traced back to an address or across days.
function today() { return new Date().toISOString().slice(0, 10); }
function clientIp(req) {
   return req.headers["cf-connecting-ip"] ||   // set by Cloudflare; a visitor can't spoof it through Cloudflare
       req.headers["fly-client-ip"] ||
       (req.headers["x-forwarded-for"] || "").split(",")[0].trim() ||
       req.socket.remoteAddress || "unknown";
}
function deviceId(req) {
   const d = req.headers["x-device"];
   return typeof d === "string" && /^[a-z0-9]{16,40}$/i.test(d) ? d : null;
}
let day = today();
let salt = crypto.randomBytes(16).toString("hex");
let byKey = new Map();    // "d:<device>" or "i:<ip>" -> uses
let byIp = new Map();     // ip -> uses
let ipDevices = new Map(); // ip -> Set of devices seen
let stats = { uses: 0, limitedByDevice: 0, limitedByIp: 0 };
let waitlistByIp = new Map();   // ip -> waitlist sign-ups today (at most 5)
function rollDay() {
   if (day === today()) return;
   console.log("usage-summary", JSON.stringify({ day, ...snapshot() }));
   day = today();
   salt = crypto.randomBytes(16).toString("hex");
   byKey = new Map(); byIp = new Map(); ipDevices = new Map(); waitlistByIp = new Map();
   stats = { uses: 0, limitedByDevice: 0, limitedByIp: 0 };
}
function who(req) {
   rollDay();
   const ip = clientIp(req), dev = deviceId(req);
   if (dev) {
      if (!ipDevices.has(ip)) ipDevices.set(ip, new Set());
      ipDevices.get(ip).add(dev);
   }
   return { ip, dev, key: dev ? "d:" + dev : "i:" + ip };
}
function remaining(u) {
   const own = DAILY_LIMIT - (byKey.get(u.key) || 0);
   const shared = IP_DAILY_LIMIT - (byIp.get(u.ip) || 0);
   return Math.max(0, Math.min(own, shared));
}
function consume(u) {
   byKey.set(u.key, (byKey.get(u.key) || 0) + 1);
   byIp.set(u.ip, (byIp.get(u.ip) || 0) + 1);
   stats.uses++;
}
function limitHit(u) {
   const byIpCap = (byIp.get(u.ip) || 0) >= IP_DAILY_LIMIT;
   if (byIpCap) stats.limitedByIp++; else stats.limitedByDevice++;
   const ipHash = crypto.createHash("sha256").update(salt + u.ip).digest("hex").slice(0, 8);
   console.log("limit-hit", byIpCap ? "ip-cap" : u.dev ? "device" : "ip-legacy", "ip#" + ipHash,
      "devicesOnIp=" + (ipDevices.get(u.ip)?.size || 0), "ipUses=" + (byIp.get(u.ip) || 0));
}
function snapshot() {
   let shared = 0, maxDev = 0, maxIpUses = 0;
   for (const s of ipDevices.values()) { if (s.size > 1) shared++; maxDev = Math.max(maxDev, s.size); }
   for (const n of byIp.values()) maxIpUses = Math.max(maxIpUses, n);
   const devices = [...byKey.keys()].filter((k) => k.startsWith("d:")).length;
   return { ...stats, devicesThatUsed: devices, ipsThatUsed: byIp.size, ipsWithSeveralDevices: shared,
            maxDevicesOnOneIp: maxDev, maxUsesFromOneIp: maxIpUses, limit: DAILY_LIMIT, ipLimit: IP_DAILY_LIMIT };
}

function gs(args, input, output, deadline) {
   return new Promise((resolve, reject) => {
       const left = deadline - Date.now();
       if (left < 2000) return reject(Object.assign(new Error("time budget used up"), { code: "budget" }));
       const gsArgs = [
          "-dNOPAUSE", "-dBATCH", "-sDEVICE=pdfwrite",
          "-dPDFSETTINGS=/" + args.level,
          "-sOutputFile=" + output,
       ];
       if (args.jpg !== undefined) {
          gsArgs.push("-dDownsampleColorImages=true");
          gsArgs.push("-dColorImageResolution=" + (args.jpg || 150));
          gsArgs.push("-dAutoRotatePages=/None");
       }
       if (args.res !== undefined) {
          // every photo/scan above res dpi is brought down to exactly res (threshold 1.0, not ebook's 1.5)
          for (const k of ["Color", "Gray"]) {
             gsArgs.push(`-dDownsample${k}Images=true`, `-d${k}ImageResolution=${args.res}`, `-d${k}ImageDownsampleThreshold=1.0`);
          }
       }
       gsArgs.push(input);   // last: gs applies -d options only to files that come after them
       try {
          const proc = spawn("gs", gsArgs, { stdio: ["ignore", "pipe", "pipe"] });
          let timedOut = false;
          const timer = setTimeout(() => { timedOut = true; proc.kill("SIGKILL"); }, left);
          proc.on("close", () => clearTimeout(timer));
          let err = "", said = "";
          proc.stderr.on("data", (d) => (err += d));
          proc.stdout.on("data", (d) => { if (said.length < 4096) said += d; });
          // A PDF that needs a password to open still exits 0, with a blank one-page file.
          proc.on("close", (code, signal) => /requires a password/i.test(said + err)
             ? reject(Object.assign(new Error("password"), { code: "password" }))
             : code === 0 ? resolve()
             : timedOut ? reject(Object.assign(new Error("time budget used up"), { code: "budget" }))
             : reject(new Error(err || "gs exit " + code + (signal ? " " + signal : ""))));   // signal without our timer: likely out of memory
          proc.on("error", reject);
       } catch (e) { reject(e); }
   });
}

async function handle(req, res) {
   res.setHeader("Access-Control-Allow-Origin", "*");
   res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
   res.setHeader("Access-Control-Allow-Headers", "Content-Type, X-Device, X-Level, X-Jpg, X-Target");
   if (req.method === "OPTIONS") { res.writeHead(204); return res.end(); }

     if (req.url === "/api/stats" && req.method === "GET") {
        if (!STATS_KEY || req.headers["x-stats-key"] !== STATS_KEY) return sendJson(res, 404, { error: "not found" });
        rollDay();
        return sendJson(res, 200, { day, ...snapshot() });
     }

   const u = req.url.startsWith("/api/") ? who(req) : null;

     if (req.url === "/api/check" && req.method === "GET") {
        const left = remaining(u);
        return sendJson(res, 200, { ok: left > 0, remaining: left, limit: DAILY_LIMIT });
     }

     if (req.url === "/api/consume" && req.method === "POST") {
        const allowed = remaining(u) > 0;   // decide before counting, so the last use is allowed
        if (allowed) consume(u); else limitHit(u);
        return sendJson(res, 200, { ok: allowed, remaining: remaining(u), limit: DAILY_LIMIT });
     }

     // ID photo pack waitlist (public/js/id-pack.js): only when the visitor typed an e-mail. Kept: time,
     // e-mail, the answer to the one question, the tool preset. Not kept: IP, device, anything else.
     if (req.url === "/api/waitlist" && req.method === "POST") {
        if (!WAITLIST_FILE) return sendJson(res, 503, { ok: false, error: "waitlist is off" });
        if ((waitlistByIp.get(u.ip) || 0) >= 5) return sendJson(res, 429, { ok: false, error: "too many" });
        let body;
        try { body = JSON.parse(await readSmall(req, 2048)); } catch (e) { return sendJson(res, 400, { ok: false, error: "bad request" }); }
        if (!body || typeof body !== "object") return sendJson(res, 400, { ok: false, error: "bad request" });
        if (body.website) return sendJson(res, 200, { ok: true });   // the hidden field is filled: a bot; keep nothing
        const email = String(body.email || "").trim();
        if (email.length > 254 || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return sendJson(res, 400, { ok: false, error: "bad email" });
        const use = WAITLIST_USES.has(body.use) ? body.use : "";
        const preset = String(body.preset || "").replace(/[^\w-]/g, "").slice(0, 40);
        try {
           fs.appendFileSync(WAITLIST_FILE, JSON.stringify({ t: new Date().toISOString(), email, use, preset }) + "\n");
        } catch (e) {
           console.error("waitlist write failed:", e.code || e.message);
           return sendJson(res, 503, { ok: false, error: "storage" });
        }
        waitlistByIp.set(u.ip, (waitlistByIp.get(u.ip) || 0) + 1);
        return sendJson(res, 200, { ok: true });
     }

   if (req.url === "/api/compress" && req.method === "POST") {
       if (remaining(u) <= 0) {
          limitHit(u);
          return sendJson(res, 429, { error: "daily limit reached", limit: DAILY_LIMIT });
       }
       if (parseInt(req.headers["content-length"] || "0", 10) > MAX_UPLOAD) {
          return sendJson(res, 413, { error: "file too large (max 50 MB)" });
       }
       const level = LEVELS.has(req.headers["x-level"]) ? req.headers["x-level"] : "ebook";
       const jpg = req.headers["x-jpg"] ? parseInt(req.headers["x-jpg"], 10) : undefined;
       const target = parseInt(req.headers["x-target"] || "0", 10) || 0;   // bytes the page needs to get under

       const t0 = Date.now(), deadline = t0 + REQ_BUDGET_MS;
       const slot = acquireGs();   // before reading the body, so waiting requests hold no memory
       if (!slot) return sendJson(res, 503, { error: "server busy — try Browser mode", remaining: remaining(u), limit: DAILY_LIMIT });
       await slot;
       const tmpIn = path.join(os.tmpdir(), `trout_${Date.now()}_${Math.random().toString(36).slice(2)}.pdf`);
       const tmpOut = tmpIn + "_out.pdf", tmpBest = tmpIn + "_best.pdf";
       try {
          // Straight to disk: holding a 40MB upload in memory (twice, with the concat) next to
          // Ghostscript got node OOM-killed on the 256MB machine, restarting it mid-request.
          const ws = fs.createWriteStream(tmpIn);
          let size = 0;
          try {
             for await (const c of req) {
                size += c.length;
                if (size > MAX_UPLOAD) return sendJson(res, 413, { error: "file too large (max 50 MB)" });
                if (!ws.write(c)) await new Promise((r) => ws.once("drain", r));
             }
          } finally {
             await new Promise((r) => ws.end(r));
          }
          if (size < 200) return sendJson(res, 400, { error: "empty file" });
          // Every finished pass that came out smaller than the upload is kept (the smallest one), so a
          // pass cut off by the time budget still leaves an answer; the target page checks whether it fits.
          let best = 0, passes = 0;
          const pass = async (a) => {
             await gs(a, tmpIn, tmpOut, deadline);
             passes++;
             const n = fs.statSync(tmpOut).size;
             if (n < size && (!best || n < best)) { fs.copyFileSync(tmpOut, tmpBest); best = n; }
             return n;
          };
          const answer = (outBuf, extra) => {
             consume(u);   // only a finished compression counts
             sendJson(res, 200, {
                ok: true,
                inBytes: size,
                outBytes: outBuf.length,
                savedPct: ((1 - outBuf.length / size) * 100).toFixed(1),
                ...extra,
                remaining: remaining(u),
                limit: DAILY_LIMIT,
                pdf: outBuf.toString("base64"),
             });
          };

          try {
             // With a size target of 1MB or more, ebook's fixed 150dpi throws away detail the
             // limit has room for (a 38MB phone-photo PDF came out 1.9MB for a 10MB limit).
             // Start at 300dpi and step down only while it's too big; file size grows roughly
             // with dpi², so one estimate usually lands it. Below 150dpi -> plain ebook, then the
             // steps below.
             let dpi = null, done = false;
             // 150, 120, 100dpi. Below 150 sizes don't follow dpi²: 150 and 100 divide the usual 300dpi
             // scan evenly and gs then averages pixels, which packs far tighter (a 6MB two-page scan:
             // 100dpi 114KB, 110dpi 185KB, 130dpi 241KB). 120 only where 150's size says it can fit
             // (it kept 70% of it on a 3.6MB scan), so a 1MB limit isn't left at 500KB's 100dpi.
             const steps = async () => {
                let n150;
                for (const res of [150, 120, 100]) {
                   if (res === 120 && n150 * 0.7 > target) continue;
                   const n = await pass({ level: "ebook", res });
                   if (n <= target) return res;
                   if (res === 150 && (n150 = n) > 2.5 * target) break;   // 100dpi keeps at least ~40% of 150's size
                }
                return null;   // the last try stays in tmpOut
             };
             if (target >= 1e6 && level === "ebook" && jpg === undefined) {
                let res = 300;
                for (let i = 0; i < 2 && res > 150; i++) {
                   const n = await pass({ level, res });
                   if (n <= target) { dpi = res; done = true; break; }
                   res = Math.floor((res * Math.sqrt(target / n) * 0.95) / 10) * 10;
                }
                // ebook leaves 150–225dpi pictures as they are: a 3.6MB 200dpi scan stayed 3.8MB, so
                // 1MB turned its pages into images (751KB, 108dpi) though 120dpi made 788KB.
                if (!done) {
                   const n = await pass({ level });
                   done = true;
                   if (n > target) dpi = await steps();
                }
             } else if (target > 0 && level === "screen" && jpg === undefined) {
                // Below 1MB the page asks for screen, whose 72dpi smudged that 6MB scan's small print
                // (93KB for a 500KB limit) though 150dpi (211KB) fit it. Screen only when the steps
                // don't fit; not above 150, where the steps for 1MB and up end.
                dpi = await steps();
                done = dpi !== null;
             }
             if (!done) await pass({ level, jpg });
             answer(fs.readFileSync(tmpOut), dpi ? { dpi } : {});
           } catch (e) {
             // 422, not 5xx: the page would fall back to browser mode, which can't open it either
             if (e.code === "password") return sendJson(res, 422, { error: "password", code: "password", remaining: remaining(u), limit: DAILY_LIMIT });
             // No IP or file name in these lines: size, target, passes and time are enough to see why.
             const info = { inBytes: size, target, level, passes, ms: Date.now() - t0 };
             if (e.code === "budget" && best) {
                console.log("gs-partial", JSON.stringify({ ...info, outBytes: best }));
                return answer(fs.readFileSync(tmpBest), { partial: true });
             }
             console.log("gs-fail", JSON.stringify({ ...info, error: String(e.message).slice(-160) }));
             sendJson(res, 500, { error: e.message, inBytes: size, outBytes: 0, remaining: remaining(u), limit: DAILY_LIMIT });
           }
       } finally {
          fs.unlink(tmpIn, () => {});
          fs.unlink(tmpOut, () => {});
          fs.unlink(tmpBest, () => {});
          releaseGs();
       }
       return;
     }

      // static file serving fallback: / -> index.html
     let urlPath;
     try {
         urlPath = decodeURIComponent(req.url.split("?")[0]);
     } catch (e) {
         sendJson(res, 400, { error: "bad request" }); // malformed %-escape; must not crash the process
         return;
     }
     const query = req.url.includes("?") ? req.url.slice(req.url.indexOf("?")) : "";
     const reqPath = urlPath;
     if (urlPath.endsWith("/index.html")) return redirect(res, urlPath.slice(0, -"index.html".length) + query);   // one URL per page
     if (urlPath.endsWith("/")) urlPath += "index.html";   // / and /ko/
     const filePath = path.join(PUBLIC_DIR, path.normalize(urlPath).replace(/^(\.\.[/\\])+/, ""));

     if (!filePath.startsWith(PUBLIC_DIR)) {
         sendJson(res, 403, { error: "forbidden" });
         return;
     }

     fs.readFile(filePath, (err, data) => {
         if (err) {
             // /merge -> /merge.html, /ko -> /ko/ (people type URLs without the extension or slash)
             const bare = reqPath.replace(/\/$/, "");
             if (bare && !path.extname(bare)) {
                 const asFile = path.join(PUBLIC_DIR, path.normalize(bare + ".html"));
                 const asDir = path.join(PUBLIC_DIR, path.normalize(bare), "index.html");
                 if (asFile.startsWith(PUBLIC_DIR) && fs.existsSync(asFile)) return redirect(res, bare + ".html" + query);
                 if (asDir.startsWith(PUBLIC_DIR) && !reqPath.endsWith("/") && fs.existsSync(asDir)) return redirect(res, bare + "/" + query);
             }
             fs.readFile(path.join(PUBLIC_DIR, "404.html"), (e2, page) => {
                 if (e2) return sendJson(res, 404, { error: "not found" });
                 res.writeHead(404, { "Content-Type": MIME[".html"] });
                 res.end(page);
             });
             return;
         }
         const ext = path.extname(filePath);
         const headers = { "Content-Type": MIME[ext] || "application/octet-stream" };
         if (/[?&]v=/.test(query)) headers["Cache-Control"] = "public, max-age=31536000, immutable";   // content-hashed
         else if ([".png", ".jpg", ".svg", ".webp", ".ico"].includes(ext)) headers["Cache-Control"] = "public, max-age=86400";
         res.writeHead(200, headers);
         res.end(data);
     });
}

const server = http.createServer((req, res) => {
   handle(req, res).catch((e) => {
       console.error("request failed:", req.method, req.url, e);
       if (!res.headersSent) sendJson(res, 500, { error: "server error" });
       else res.destroy();
   });
});

function redirect(res, location) {
   res.writeHead(301, { Location: location });
   res.end();
}

// A small request body (JSON from a form), at most max bytes.
function readSmall(req, max) {
   return new Promise((resolve, reject) => {
      let s = "";
      req.setEncoding("utf8");
      req.on("data", (d) => { s += d; if (s.length > max) { reject(new Error("too big")); req.destroy(); } });
      req.on("end", () => resolve(s));
      req.on("error", reject);
   });
}

function sendJson(res, code, body) {
   const data = Buffer.from(JSON.stringify(body));
   res.writeHead(code, { "Content-Type": "application/json" });
   res.end(data);
}

server.listen(PORT, HOST, () => {
    console.log(`Ghostscript compression server on http://${HOST}:${PORT}`);
    console.log(`daily limit: ${DAILY_LIMIT}`);
});
