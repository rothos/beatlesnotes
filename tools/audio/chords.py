"""Check a chart's chords against the record, beat by beat, over every place the passage is played.

    CACHE=.. FIGURES=.. python chords.py 96.2 [--at 10.1,33.5] [--half]
    CACHE=.. FIGURES=.. python chords.py --scan suspects.json          (every chart, worst first)

A chord's score is how well its notes fit what sounds (1 = perfect, 0 = nothing in common). The bass is the strongest
low note. Trust: roots and bass, when they repeat. Don't trust: 7ths, or major against minor when they are close.
"""
import argparse
import json

import librosa
import numpy as np

from passage import ALIGN, CACHE, FIGS, NAMES, SR, Passage, at_arg, bb

IV = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10), "dim": (0, 3, 6), "hdim7": (0, 3, 6, 10), "aug": (0, 4, 8), "sus4": (0, 5, 7)}


def tmpl(pc, iv):
    v = np.zeros(12)
    for i in iv:
        v[(pc + i) % 12] += 1
    v[pc % 12] += .3
    v -= v.mean()
    return v / np.linalg.norm(v)


# (no maj7: neighbouring semitones smear into each other, so it would win everywhere)
VOC = {NAMES[r] + q: tmpl(r, iv) for r in range(12) for q, iv in IV.items()}


class Ear:
    last = None   # the scan goes song by song: keep the last one's analysis

    def __init__(self, P):
        if Ear.last and Ear.last["P"].file == P.file:
            self.__dict__.update(Ear.last)
            return
        Ear.last = self.__dict__
        self.P = P
        self.split = (CACHE / "split" / f"{P.file}.rest.flac").exists() and (CACHE / "split" / f"{P.file}.bass.flac").exists()
        f = 2 ** (P.cents / 1200)
        if self.split:
            r, b = P.sound("rest"), P.sound("bass")
            self.C = np.abs(librosa.cqt(r + b, sr=SR, hop_length=512, fmin=32.703 * f, n_bins=72, tuning=0))
            self.B = np.abs(librosa.cqt(b, sr=SR, hop_length=512, fmin=32.703 * f, n_bins=36, tuning=0))
        else:   # the whole mix, voices and all
            self.C = np.roll(P.d["cqt"].astype(float), P.song.get("tr", 0), 0)
            self.B = self.C[:36]
        self.M = self.C.max()

    def at(self, t0, t1):
        a = int((t0 + .04) * SR / 512); b = max(a + 1, int(t1 * SR / 512))
        p = np.log1p(50 * self.C[:, a:b] / self.M)
        if not p.shape[1]:
            return np.zeros(12), 0
        ch = p.reshape(6, 12, -1).sum(0).mean(1); ch = ch - ch.mean()
        lo = self.B[:, a:b].mean(1); lo = lo + .5 * np.append(lo[12:], np.zeros(12))
        return ch / (np.linalg.norm(ch) + 1e-9), int(lo.argmax()) % 12


def chart_at(fig, x):
    cur = None
    for e in fig["events"]:
        if e.get("kind") == "chord" and e["beat"] <= x + 1e-6:
            cur = e["chord"]
    return cur


def table(P, half=False):
    ear, step, rows = Ear(P), .5 if half else 1, []
    for x in np.arange(0, P.n, step):
        c = chart_at(P.fig, x)
        if not c:
            continue
        got = [ear.at(np.interp(x, np.arange(len(g)), g), np.interp(x + step, np.arange(len(g)), g)) for g in P.places]
        t = tmpl(c["pc"], c["iv"])
        mean = np.mean([h for h, _ in got], 0)
        sc = {k: float(mean @ v) for k, v in VOC.items()}
        rows.append({"beat": float(x), "chord": c["text"], "pc": c["pc"], "iv": c["iv"], "cbass": c["bass"], "own": float(mean @ t), "best": sorted(sc.items(), key=lambda z: -z[1])[:3],
                     "each": [max(VOC, key=lambda k: h @ VOC[k]) for h, _ in got], "each_own": [float(h @ t) for h, _ in got], "vecs": [h for h, _ in got], "bass": [b for _, b in got]})
    return rows, ear.split


def show(P, rows, split):
    print(P.head())
    print("   heard in: " + ("band only, voices removed" if split else "the whole mix, voices included (not split yet)"))
    print("   bar.beat  chart (fit)      | best fits, averaged                      | bass each time   | best fit each time")
    for r in rows:
        print(f"   {bb(r['beat'], P.bpb):8}  {r['chord']:9} ({r['own']:+.2f}) | " + "  ".join(f"{k} {v:.2f}" for k, v in r["best"]).ljust(40) + " | " + " ".join(NAMES[b] for b in r["bass"]).ljust(16) + " | " + " ".join(r["each"]))


def suspects(P, rows):
    """runs of beats, inside one charted chord, where another root fits clearly better every time round"""
    out, i = [], 0
    while i < len(rows):
        best = None
        for j in range(i + 1, min(len(rows), i + 8) + 1):
            seg = rows[i:j]
            if any(r["chord"] != seg[0]["chord"] for r in seg):
                break
            own = np.mean([r["each_own"] for r in seg], 0)
            tones = {(seg[0]["pc"] + k) % 12 for k in seg[0]["iv"]}
            for k, v in VOC.items():
                q = k.lstrip("ABCDEFG").lstrip("#b"); root = NAMES.index(k[:len(k) - len(q)])
                if root == seg[0]["pc"] or q in ("dim", "hdim7", "aug", "sus4"):
                    continue
                alt = np.mean([[h @ v for h in r["vecs"]] for r in seg], 0)
                gap = alt - own
                bassfit = np.mean([[b == root for b in r["bass"]] for r in seg])
                new = len({(root + z) % 12 for z in IV[q]} - tones)
                beat_gap = np.mean([[h @ v for h in r["vecs"]] for r in seg], 1) - np.mean([r["each_own"] for r in seg], 1)
                if gap.min() > .03 and gap.mean() > .12 and beat_gap.min() > .08 and new:
                    score = float(gap.mean()) * (.5 + bassfit) * len(seg) ** .5 * (1 + .25 * (len(gap) - 1))
                    if not best or score > best["score"]:
                        best = {"score": round(float(score), 3), "from": bb(seg[0]["beat"], P.bpb), "beats": len(seg), "chart": seg[0]["chord"], "heard": k, "gap": round(float(gap.mean()), 2),
                                "bass_agrees": round(float(bassfit), 2), "times": len(gap), "end": j}
        if best:
            i = best.pop("end"); out.append(best)
        else:
            i += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fig", nargs="?"); ap.add_argument("--at"); ap.add_argument("--ratio"); ap.add_argument("--track"); ap.add_argument("--half", action="store_true"); ap.add_argument("--scan"); ap.add_argument("--only")
    a = ap.parse_args()
    if not a.scan:
        P = Passage(a.fig, at_arg(a.at), a.ratio, a.track)
        rows, split = table(P, a.half)
        show(P, rows, split)
        for s in suspects(P, rows):
            print("   SUSPECT", s)
        return
    ids = a.only.split(",") if a.only else sorted({r["id"] for s in ALIGN for r in s["rows"]}, key=lambda i: [int(x) for x in i.split(".")])
    res = []
    for fid in ids:
        try:
            P = Passage(fid)
            rows, split = table(P)
            sus = suspects(P, rows)
            res.append({"id": fid, "title": P.fig["title"], "essay": P.fig["essay"], "ev": P.ev, "places": [round(float(g[0]), 2) for g in P.places], "split": split,
                        "fit": round(float(np.mean([r["own"] for r in rows])), 2), "suspects": sus, "top": max([s["score"] for s in sus] or [0])})
            print(fid, P.fig["title"], P.ev, res[-1]["fit"], sus[:3], flush=True)
        except (SystemExit, Exception) as e:
            res.append({"id": fid, "error": str(e)[:200]}); print(fid, "error", str(e)[:120], flush=True)
    json.dump(sorted(res, key=lambda r: -r.get("top", 0)), open(a.scan, "w"), indent=1)


if __name__ == "__main__":
    main()
