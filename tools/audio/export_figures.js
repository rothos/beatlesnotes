// Write every playable chart as the player hears it (JSON on stdout), for lining up with the records.
//   node tools/audio/export_figures.js > figures.json
const fs = require("fs"), path = require("path");
const ROOT = path.resolve(__dirname, "../..");
const C = require(path.join(ROOT, "site/static/js/charts.js"));
const dir = path.join(ROOT, "content/essays"), charts = path.join(ROOT, "data/charts");
const out = [];
for (const f of fs.readdirSync(dir).filter((x) => x.endsWith(".md")).sort()) {
  const [, fm, ...rest] = fs.readFileSync(path.join(dir, f), "utf8").split(/^\+\+\+$/m);
  const body = rest.join("+++");
  const parts = fm.split("[[parts]]").slice(1).map((p) => {
    const g = (k) => { const m = new RegExp(`^${k} = "(.*)"`, "m").exec(p); return m && m[1].replace(/\\"/g, '"'); };
    return { id: g("id"), title: g("title"), meter: g("meter"), key: g("key") };
  });
  const chunks = body.split(/^::: part (\S+)\s*$/m);
  for (let i = 1; i < chunks.length; i += 2) {
    const part = parts.find((p) => p.id === chunks[i]) || {};
    const m = /^(\d+)\/(\d+)/.exec(part.meter || "");
    let beats = m ? +m[1] : 4;
    if (m && m[2] === "8" && beats % 3 === 0) beats /= 3;
    if (beats < 2 || beats > 7) beats = 4;
    for (const g of chunks[i + 1].matchAll(/^```figure (\S+)[^\n]*\n([\s\S]*?)^```/gm)) {
      const file = path.join(charts, g[1] + ".chart");
      const hand = fs.existsSync(file);
      let model;
      try { model = hand ? C.parseScore(fs.readFileSync(file, "utf8"), beats) : C.parse(g[2]); } catch (e) { continue; }
      if (!model.ok || model.skip) continue;
      const bpb = model.meter ? model.bpb : beats;
      const tl = C.timeline(model, bpb);
      out.push({ essay: f.slice(0, -3), part: part.id, title: part.title, key: part.key, meter: part.meter, id: g[1], hand, bpb, total: tl.total, events: tl.events });
    }
  }
}
process.stdout.write(JSON.stringify(out));
