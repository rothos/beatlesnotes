"""Check the tunes and bass lines written out in the charts against the separated voice, bass and other parts.

    python check_lines.py figures.json CACHE

For each line: where it fits best, how much better than in wrong keys, the octave it sounds in, and what the
record has at each note that doesn't fit.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

from align import grids

NAMES = "C C# D Eb E F F# G Ab A Bb B".split()
FR = 22050 / 512


def nm(m):
    return NAMES[int(m) % 12] + str(int(m) // 12 - 1)


def salience(st, stem, cents, g):
    """how strongly each semitone (MIDI 24-107) sounds in each slot of the grid g, at the chart's pitch"""
    n = len(g) - 1
    out = np.zeros((n, 84))
    if stem in ("vocals", "bass"):
        hop = int(st["f0_hop"]) if "f0_hop" in st else 512
        f0, p = st[stem + "_f0"], st[stem + "_p"]
        t = np.arange(len(f0)) * hop / 22050
        ok = np.isfinite(f0)
        m = np.round(69 + 12 * np.log2(f0[ok] / 440) - cents / 100).astype(int) - 24
        slot = np.searchsorted(g, t[ok], "right") - 1
        good = (slot >= 0) & (slot < n) & (m >= 0) & (m < 84)
        np.add.at(out, (slot[good], m[good]), 0.2 + p[ok][good])
    else:
        C = np.asarray(st[stem + "_cqt"], float)
        S = C.copy()
        for h, w in ((12, .6), (19, .4), (24, .3)):
            S[:-h] += w * C[h:]
        S = np.roll(S, -int(round(cents / 100)), 0)
        fr = np.clip((g * FR).astype(int), 0, S.shape[1] - 1)
        for i in range(n):
            out[i] = S[:, fr[i]:max(fr[i + 1], fr[i] + 1)].mean(1)
        out = np.maximum(out - np.median(out, 1, keepdims=True), 0)
    return out / (out.max(1, keepdims=True) + 1e-9)


def main(figs, cache):
    figs = json.loads(Path(figs).read_text())
    rec = {(r["essay"], r["part"]): r for r in json.loads((Path(__file__).resolve().parents[2] / "data/recordings.json").read_text())["songs"]}
    rows = []
    for f in figs:
        r = rec.get((f["essay"], f["part"]))
        lines = defaultdict(list)
        evs = [e for e in f["events"] if e.get("track") and e["track"] != "c"]
        for tk in {e["track"] for e in evs}:
            L = sorted([e for e in evs if e["track"] == tk], key=lambda e: e["beat"])
            for a, b in zip(L, L[1:] + [{"beat": f["total"]}]):
                if a["kind"] == "note":
                    ms = a.get("midis") or ([a["midi"]] if a.get("midi") is not None else [a["pitch"] % 12 + 60])
                    lines[tk].append((a["beat"], max(b["beat"] - a["beat"], .25), ms[-1], a.get("midi") is not None or bool(a.get("midis"))))
        if not r or not lines:
            continue
        ps = [p for p in (cache / "stems").glob("*.npz") if p.stem.endswith(r["track"]) and p.stem.startswith(r["album"])]
        if not ps:
            continue
        st, tr = np.load(ps[0]), np.load(cache / ps[0].name)
        sub = 4
        for tk, notes in lines.items():
            if len(notes) < 4:
                continue
            best = None
            for stem in (["bass", "other"] if tk == "b" else ["vocals", "other", "bass"]):
                for base in grids(tr["beats"], 1 / r["count"]):
                    g = np.interp(np.arange(0, len(base) - 1, 1 / sub), np.arange(len(base)), base)
                    S = salience(st, stem, r["cents"], g)
                    ch = S.reshape(len(S), 7, 12).max(1)
                    n = int(f["total"] * sub)
                    if len(S) <= n:
                        continue
                    # each note takes the best quarter-beat slot in its own time, half a beat of grace either side
                    loose = {}
                    def fit(k):
                        tot = np.zeros(len(S) - n)
                        for b, d, m, _ in notes:
                            a0, a1 = int(b * sub) - 1, int((b + min(d, 2)) * sub) + 1
                            tot += np.max([ch[np.clip(np.arange(len(tot)) + j, 0, len(ch) - 1), (m + k) % 12] for j in range(a0, a1)], 0)
                        return tot / len(notes)
                    true = fit(0)
                    null = np.mean([fit(k).max() for k in (1, 2, 3, 6, 8, 10, 11)])
                    i = int(true.argmax())
                    if best is None or true[i] - null > best["ev"]:
                        octs = {}
                        for o in (-24, -12, 0, 12, 24):
                            octs[o] = float(np.mean([S[np.clip(i + int(b * sub), 0, len(S) - 1):i + int((b + min(d, 2)) * sub) + 1, np.clip(m + o - 24, 0, 83)].max(initial=0) for b, d, m, _ in notes]))
                        det = []
                        for b, d, m, _ in notes:
                            seg = S[max(0, i + int(b * sub)):i + max(int((b + d) * sub), int(b * sub) + 1)]
                            top = int(seg.sum(0).argmax()) + 24 if len(seg) else 0
                            det.append((nm(m), nm(top), bool((top - m) % 12 == 0)))
                        best = {"fig": f["id"], "title": f["title"], "track": tk, "stem": stem, "ev": float(true[i] - null), "score": float(true[i]), "at": float(g[i]),
                                "octs": {k: round(v, 2) for k, v in octs.items()}, "hit": float(np.mean([x[2] for x in det])), "notes": det, "known": notes[0][3]}
            if best:
                rows.append(best)
    (cache / "lines.json").write_text(json.dumps(rows))
    for x in sorted(rows, key=lambda x: -x["ev"]):
        o = max(x["octs"], key=x["octs"].get)
        flag = f"OCTAVE {o:+d}" if o and x["octs"][o] > x["octs"][0] + .15 else ""
        print(f"{x['fig']:>6} {x['title'][:22]:22} {x['track']} {x['stem']:6} ev {x['ev']:.2f} score {x['score']:.2f} hit {x['hit']:.0%} n{len(x['notes'])} @{x['at']:.0f}s {flag} {x['octs'] if flag else ''}")


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
