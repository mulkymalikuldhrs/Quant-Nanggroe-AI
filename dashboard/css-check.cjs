// Compiles globals.css through the real Tailwind v4 PostCSS plugin.
// Cheaper and safer than `next build` on this host (documented as paging-file
// bound). Exit 1 on any unresolvable @import, which is the failure this guards.
const fs = require("node:fs");
const path = require("node:path");
const postcss = require("postcss");
const tw = require("@tailwindcss/postcss");

const entry = path.resolve(__dirname, "src/app/globals.css");

(async () => {
  const css = fs.readFileSync(entry, "utf8");
  try {
    const res = await postcss([tw()]).process(css, { from: entry });
    const out = res.css;
    fs.writeFileSync(path.resolve(__dirname, "globals.compiled.css"), out);

    const checks = {
      ".nav-rail": out.includes(".nav-rail"),
      ".bbg-panel (was dead)": out.includes(".bbg-panel"),
      ".bbg-header (was dead)": out.includes(".bbg-header"),
      ".bbg-cell": out.includes(".bbg-cell"),
      ".bbg-key": out.includes(".bbg-key"),
      "terminal @theme amber": out.includes("--color-bbg-amber:#FFA500") || out.includes("--color-bbg-amber: #FFA500"),
      "no purple accent": !out.includes("#6D28D9"),
      "no orb": !out.includes("orb-1"),
      "no eyebrow": !out.includes(".eyebrow"),
      "no fluid-island": !out.includes("fluid-island"),
    };
    for (const [k, v] of Object.entries(checks)) console.log((v ? "PASS " : "FAIL ") + k);
    const bad = Object.entries(checks).filter(([, v]) => !v).map(([k]) => k);
    console.log("bytes:", out.length);
    if (bad.length) { console.log("FAILED:", bad.join(", ")); process.exit(1); }
    console.log("CSS COMPILED OK");
  } catch (e) {
    console.log("COMPILE ERROR:", e.message);
    process.exit(1);
  }
})();