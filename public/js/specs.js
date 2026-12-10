// Read upload requirements pasted from an application form, e.g.
//   "dimensions of 50mm x 20mm or 140 x 60 pixels. size of the file should be between 30kb to 49kb"
//   "about 6.0 cm (width) x 2.0 cm (height) at a resolution of 300 dpi, 10 kb to 20 kb, jpeg"
// Returns { w, h, minKB, maxKB, format, notes[] } with whatever it found (fields may be missing).
// A shape without pixels ("aspect ratio (height : width) = 1 : 3") gives a 400 px size in that shape.
window.SlimSpecs = (() => {
     const NUM = "(\\d+(?:\\.\\d+)?)";
     const KB = "\\s*(kbytes?|kb|k\\.b\\.|kilobytes?|mb)";
     const PAREN = "(?:\\s*\\([^)]{0,20}\\))?";   // "1024KB(1MB) 이하" (HSK): a note in brackets before 이하
     const toKB = (n, unit) => (/^mb/i.test(unit) ? parseFloat(n) * 1000 : parseFloat(n));
     // Korean notices: "200KB 이하", "가로 3.5㎝", "300 X 400 픽셀"; other times signs (✕ ✖ ⨯ ｘ) count as x:
     // "반명함판(3cm✕4cm)" (2027 국립한밭대 정시 요강)
     const norm = (text) => text.toLowerCase().replace(/\s+/g, " ").replace(/㎝/g, "cm").replace(/㎜/g, "mm")
             .replace(/㎅/g, "kb").replace(/㎆/g, "mb").replace(/픽셀/g, "px").replace(/[✕✖⨯ｘ]/g, "x");

     function sizes(text) {
             const t = norm(text);
             let minKB = null, maxKB = null, m;
             // ranges: "between 10 kb and 20 kb", "10kb to 20kb", "10-20 kb", "10 to 20 kb", "from 20 to 50kb"
             const range = new RegExp(NUM + "(?:" + KB + ")?\\s*(?:-|–|~|to|and)\\s*" + NUM + KB);
             if ((m = t.match(range))) {
                     const unit2 = m[4], a = toKB(m[1], m[2] || unit2), b = toKB(m[3], unit2);
                     if (a < b) { minKB = a; maxKB = b; }
             }
             if (maxKB === null) {
                     const max = new RegExp("(?:not exceed(?:ing)?|not more than|no more than|less than|under|below|upto|up to|maximum(?: of)?|max\\.?|within|<=?)\\s*(?:size )?(?:of )?" + NUM + KB);
                     if ((m = t.match(max)) || (m = t.match(new RegExp(NUM + KB + PAREN + "\\s*(?:이하|미만|이내|까지)")))) maxKB = toKB(m[1], m[2]);
             }
             if (minKB === null) {
                     const min = new RegExp("(?:at least|not less than|minimum(?: of)?|min\\.?|more than|above)\\s*(?:size )?(?:of )?" + NUM + KB);
                     if ((m = t.match(min)) || (m = t.match(new RegExp(NUM + KB + PAREN + "\\s*(?:이상|초과)")))) minKB = toKB(m[1], m[2]);
             }
             if (maxKB === null && minKB === null && (m = t.match(new RegExp("\\b" + NUM + KB)))) maxKB = toKB(m[1], m[2]);   // "make it 20 kb"
             return { minKB, maxKB };
     }

     function dims(text) {
             const t = norm(text).replace(/\((?:width|w|height|h|가로|세로)\)/g, "");
             const notes = [];
             const dpiM = t.match(/(\d{2,4})\s*(?:dpi|ppi|pixels? per inch)/);
             const dpi = dpiM ? parseInt(dpiM[1], 10) : null;
             // every "A x B unit" pair (also "A unit x B unit")
             const pairs = [];
             const re = /(\d+(?:\.\d+)?)\s*(px|pixels?|cm|mm|in(?:ch(?:es)?)?)?\s*[x×*]\s*(\d+(?:\.\d+)?)\s*(px|pixels?|cm|mm|in(?:ch(?:es)?)?)?/g;
             let m;
             while ((m = re.exec(t))) {
                     const unit = (m[4] || m[2] || "").replace(/s$/, "");
                     const before = t.slice(Math.max(0, m.index - 30), m.index), after = t.slice(re.lastIndex, re.lastIndex + 8);
                     // Korean notices put the bound after the size: "해상도 900x1200 이내" (정부24 주민등록증) is a ceiling
                     pairs.push({ a: parseFloat(m[1]), b: parseFloat(m[3]), unit: unit || "px",
                             role: /max/.test(before) ? "max" : /min/.test(before) ? "min" : /^\s*\)?\s*(?:이내|이하|까지|미만)/.test(after) ? "cap" : "" });
             }
             // "width 140px, height 110px" / "width: 140 pixels and height: 110 pixels"
             // A range ("가로 115~235픽셀, 세로 150~315픽셀", KPC/ITQ) gives its largest size: the most detail that passes.
             const side = (word) => t.match(new RegExp("(?:" + word + ")\\s*(?:of|:|=|-)?\\s*(?:\\d+(?:\\.\\d+)?\\s*(?:~|-|–|to)\\s*)?(\\d+(?:\\.\\d+)?)\\s*(px|pixels?|cm|mm)?"));
             // "at least 600 pixels wide and 750 pixels tall" (UK visa/ETA photo guidance)
             const wt = t.match(/(\d+)\s*(?:px|pixels?)\s*wide\s*(?:and|,|by|x)?\s*(\d+)\s*(?:px|pixels?)\s*(?:tall|high)/);
             if (wt) pairs.push({ a: parseFloat(wt[1]), b: parseFloat(wt[2]), unit: "px", role: "" });
             const w1 = side("width|가로"), h1 = side("height|세로");
             if (w1 && h1) pairs.push({ a: parseFloat(w1[1]), b: parseFloat(h1[1]), unit: (w1[2] || h1[2] || "px").replace(/s$/, ""), role: "" });

             const toPx = (v, unit, at = dpi || 200) => {
                     if (unit === "px" || unit === "pixel") return Math.round(v);
                     const inches = unit === "cm" ? v / 2.54 : unit === "mm" ? v / 25.4 : v;
                     return Math.round(inches * at);
             };
             const px = pairs.filter((p) => p.unit === "px" || p.unit === "pixel");
             const print = pairs.filter((p) => !(p.unit === "px" || p.unit === "pixel"));
             if (px.length && px.every((p) => p.role === "cap") && print.length) {
                     // pixels only as a ceiling plus a print size ("해상도 900X1200 이내 … 3.5cm×4.5cm"): the photo is
                     // the print size, made at 300 dpi like the size presets (or the dpi given), shrunk only to stay
                     // under the ceiling. Before 2026-12-10 the ceiling itself was used: a 3:4 crop for a 3.5×4.5 photo.
                     const c = print[0], cap = px[0], at = dpi || 300;
                     const k = Math.min(1, cap.a / toPx(c.a, c.unit, at), cap.b / toPx(c.b, c.unit, at));
                     const w = toPx(c.a, c.unit, at * k), h = toPx(c.b, c.unit, at * k);
                     if (w >= 16 && h >= 16) return { w, h, dpi, usedDpi: Math.round(at * k), fromUnit: c.unit, notes };
             }
             let pick = null;
             if (px.length) {
                     // a min/max pair ("minimum 250 x 80 and maximum 580 x 180"): use the max, it fits both
                     pick = px.find((p) => p.role === "max") || px[0];
             } else if (pairs.length) {
                     pick = pairs[0];
                     if (!dpi) notes.push("no-dpi");
             }
             if (!pick) return { notes };
             const w = toPx(pick.a, pick.unit), h = toPx(pick.b, pick.unit);
             if (w < 16 || h < 16 || w > 4000 || h > 4000) return { notes };
             // usedDpi: the dpi the print size was turned into pixels at, so the saved file can say the same
             return { w, h, dpi, usedDpi: pick.unit === "px" || pick.unit === "pixel" ? null : dpi || 200, fromUnit: pick.unit, notes };
     }

     // "aspect ratio of signature (height : width) = 1 : r, where r must be between 2.75 and 3.75"
     // (GATE) -> width / height, taking the middle of r's range. Only when the order is spelled out.
     function ratio(text) {
             const t = norm(text);
             const m = t.match(/aspect ratio[^.]{0,40}?\(\s*(height|width)\s*:\s*(height|width)\s*\)\s*(?:=|:|is|of)?\s*(\d+(?:\.\d+)?)\s*:\s*(r\b|\d+(?:\.\d+)?)/);
             if (!m || m[1] === m[2]) return null;
             let b = m[4];
             if (b === "r") {
                     const r = t.match(/\br\b[^.]{0,30}?between\s*(\d+(?:\.\d+)?)\s*(?:and|to|-|–)\s*(\d+(?:\.\d+)?)/);
                     if (!r) return null;
                     b = (parseFloat(r[1]) + parseFloat(r[2])) / 2;
             }
             const a = parseFloat(m[3]); b = parseFloat(b);
             if (!(a > 0 && b > 0)) return null;
             return m[1] === "height" ? b / a : a / b;
     }

     function parse(text) {
             if (!text || !text.trim()) return null;
             const s = sizes(text), d = dims(text);
             const t = text.toLowerCase();
             const format = /\bpng\b/.test(t) && !/\bjpe?g\b/.test(t) ? "png" : /\bjpe?g\b/.test(t) ? "jpeg" : null;
             // only a shape, no pixels: 400 px on the long side in that shape
             const r = d.w ? null : ratio(text);
             if (r && r >= 0.2 && r <= 5) {
                     d.w = Math.round(r >= 1 ? 400 : 400 * r); d.h = Math.round(r >= 1 ? 400 / r : 400);
                     d.fromUnit = "ratio";
             }
             return { ...s, w: d.w || null, h: d.h || null, dpi: d.dpi || null, usedDpi: d.usedDpi || null, fromUnit: d.fromUnit || null, format, notes: d.notes || [] };
     }

     return { parse };
})();
