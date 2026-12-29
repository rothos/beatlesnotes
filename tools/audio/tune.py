"""Time one line of a chart (a sung tune, a bass line, a riff) against the record, note by note.

    CACHE=.. FIGURES=.. python tune.py 79.2 --row Tune [--stem voice|bass|rest] [--at 36.3,115.4] [--window 1.5]
                                       [--notes "B3 C#4 E3 ..."] [--slices 16-20]

Fits the note sequence to each place the passage is played, then sets the onsets against sixteenths and triplets.
Times are bar.beat counted from 1, with the band's own lag behind the beat tracker already taken off.
"""
import argparse
import re

import librosa
import numpy as np

from passage import NAMES, SR, Passage, at_arg, bb

Q = 24      # steps per chart beat
HOP = 128
LOW = 28    # E1


def midi(s):
    m = re.match(r"([A-G])(#|b)?(-?\d)$", s)
    return 12 * (int(m[3]) + 1) + {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}[m[1]] + {"#": 1, "b": -1, None: 0}[m[2]]


def nm(m):
    return NAMES[m % 12] + str(m // 12 - 1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("fig"); ap.add_argument("--row"); ap.add_argument("--stem"); ap.add_argument("--at"); ap.add_argument("--ratio"); ap.add_argument("--track")
    ap.add_argument("--window", type=float, default=1.5); ap.add_argument("--notes"); ap.add_argument("--slices"); ap.add_argument("--starts")
    a = ap.parse_args()
    P = Passage(a.fig, at_arg(a.at), a.ratio, a.track)
    print(P.head())
    evs = [e for e in P.fig["events"] if e.get("kind") in ("note", "rest") and e.get("role") in ("voice", "bass")]
    tracks = sorted({e["track"] for e in evs})
    src = open(__import__("pathlib").Path(__file__).resolve().parents[2] / f"data/charts/{a.fig}.chart").read()
    labels = []   # v0, v1 ... from the top, b the bass
    first = src.split("\nsystem", 2)[1] if "\nsystem" in src else src
    for r, l in re.findall(r'^(voice|bass)(?:\s+"([^"]*)")?', first, re.M):
        labels.append((("b" if r == "bass" else "v" + str(sum(x[0][0] == "v" for x in labels))), l or r))
    lab = dict(labels)
    tr = next((t for t in tracks if a.row and (lab.get(t, "").lower() == a.row.lower() or t == a.row)), None) or (tracks[0] if len(tracks) == 1 else None)
    if tr is None:
        raise SystemExit("which --row? " + ", ".join(f"{t} = {lab.get(t, '?')}" for t in tracks))
    line = [(e["beat"], max(e["midis"]) if e.get("midis") else e.get("midi") if e.get("midi") is not None else None if e["kind"] == "rest" else 60 + e["pitch"]) for e in evs if e["track"] == tr]
    line = [x for i, x in enumerate(line) if not (x[1] is None and (i + 1 == len(line) or line[i + 1][0] == x[0]))]
    if a.notes:
        ns = [None if s == "r" else midi(s) for s in a.notes.split()]
        st = [float(x) for x in a.starts.split(",")] if a.starts else None   # chart beats counted from 0
        if len(ns) != len(line) and not st:
            raise SystemExit(f"the chart has {len(line)} events; give --starts too (chart beats from 0)")
        line = [((st[i] if st else line[i][0]), n) for i, n in enumerate(ns)]
    stem = a.stem or ("bass" if tr == "b" else "voice")
    lag, fold = P.lag()
    print(f"   {stem} stem, row {lab.get(tr, tr)}; band attacks fall {lag:+.3f} beat after the tracked beat (taken off below)")
    k = np.arange(-8, 40) / 48
    off = [(n, fold[np.abs(k - x - lag).argmin()]) for n, x in (("0.25", .25), ("0.33", 1 / 3), ("0.5", .5), ("0.67", 2 / 3), ("0.75", .75 if .75 + lag < 39 / 48 else 39 / 48 - lag))]
    print("   band attack strength inside the beat (straight: 0.5 stands out; swung: 0.67 does): " + "  ".join(f"{n}:{v:.2f}" for n, v in off))
    y = P.sound(stem)
    ms = [m for _, m in line if m is not None]
    lo = max(24, min(ms) - 14)
    hi = max(ms) + 14
    C = np.abs(librosa.cqt(y, sr=SR, hop_length=HOP, fmin=librosa.midi_to_hz(lo + P.cents / 100), n_bins=3 * (hi - lo) + 40, bins_per_octave=36, filter_scale=.6, tuning=0))
    on = librosa.onset.onset_strength(y=y, sr=SR, hop_length=64, lag=6)
    pk = librosa.util.peak_pick(on, pre_max=12, post_max=12, pre_avg=60, post_avg=60, delta=on.std() * .7, wait=20) * 64 / SR
    rms = librosa.feature.rms(y=y, frame_length=1024, hop_length=HOP)[0]
    loud = np.percentile(rms, 90) + 1e-9

    def sal(col, m):
        f = lambda q: col[max(0, q - 1):q + 2].max() if 0 <= q < len(col) else 0.
        p = 3 * (m - lo)
        return f(p) + .5 * f(p + 36)

    cand = list(range(lo + 1, hi + 1))
    total = P.fig["total"]
    allon, octs = [], np.zeros((len(line), 3))
    for gi, g in enumerate(P.places):
        n = int(total * Q)
        x = (np.arange(n) + .5) / Q + lag
        t = np.interp(x, np.arange(len(g)), g)
        fr = np.clip((t * SR / HOP).astype(int), 0, C.shape[1] - 1)
        A = np.array([[sal(C[:, f], m) for m in cand] for f in fr])
        L = np.log(A / (A.mean(1, keepdims=True) + 1e-6) + .05)
        quiet = -6 * np.minimum(1, rms[np.minimum(fr, len(rms) - 1)] / loud) + 1.2
        E = np.array([quiet if m is None else L[:, cand.index(m)] for _, m in line]).T
        for j, (s, _) in enumerate(line):   # a note may start only within the window around its charted place
            E[:max(0, int((s - a.window) * Q)), j] -= 50
            if j + 1 < len(line):
                E[int((line[j + 1][0] + a.window) * Q):, j] -= 50
        hit = np.zeros(n)   # an attack in the voice makes a new note likelier: all that tells apart two notes of one pitch
        for v in pk:
            if g[0] < v < g[-1]:
                i = int((np.interp(v, g, np.arange(len(g))) - lag) * Q)
                if 0 <= i < n:
                    hit[i] = min(3., 1 + on[int(v * SR / 64)] / (on.std() * 3 + 1e-9))
        same = np.array([False] + [line[j][1] == line[j - 1][1] for j in range(1, len(line))])
        gain = hit[:, None] * np.where(same, 2., .6)[None]
        gain = gain - np.where(same, np.abs(np.arange(n)[:, None] / Q - np.array([s for s, _ in line])[None]) * 1.5, 0)
        D = np.full(E.shape, -1e9); B = np.zeros(E.shape, int); D[0, 0] = E[0, 0]
        for i in range(1, n):
            stay, move = D[i - 1], np.concatenate([[-1e9], D[i - 1, :-1]]) + gain[i]
            B[i] = move > stay
            D[i] = np.maximum(stay, move) + E[i]
        j, o = len(line) - 1, [0.] * len(line)
        for i in range(n - 1, 0, -1):
            if B[i, j]:
                o[j] = i / Q; j -= 1
        allon.append(o)
        for j, (_, m) in enumerate(line):
            if m is None:
                continue
            i0, i1 = int(o[j] * Q), int((o[j + 1] if j + 1 < len(line) else total) * Q)
            seg = C[:, fr[i0:max(i0 + 1, i1)]].mean(1)
            octs[j] += [sal(seg, m + d) if lo <= m + d < hi else 0 for d in (-12, 0, 12)]
        att = [np.interp(v, g, np.arange(len(g))) - lag for v in pk if g[0] - .2 < v < g[-1]]
        print(f"   #{gi + 1} fit {D[-1, len(line) - 1] / n:.2f}; attacks heard: " + " ".join(bb(v, P.bpb) for v in att))
    allon = np.array(allon)
    print("\n   note   charted  | heard, each time" + " " * max(1, 7 * len(allon) - 15) + "| median  spread | nearest eighth / sixteenth / triplet (error) | octave below : as charted : above")
    for j, (s, m) in enumerate(line):
        v = allon[:, j]; md = float(np.median(v)); fr_ = md - np.floor(md)
        def near(div):
            q = round(md * div) / div
            return f"{bb(q, P.bpb)} ({md - q:+.2f})"
        w = octs[j] / (octs[j].sum() + 1e-9)
        print(f"   {'rest' if m is None else nm(m):5}  {bb(s, P.bpb):7}  | " + " ".join(f"{bb(z, P.bpb):6}" for z in v) + f" | {bb(md, P.bpb):6}  {v.max() - v.min():.2f}  | {near(2)} / {near(4)} / {near(3)} | " + ("" if m is None else " : ".join(f"{z:.2f}" for z in w)))
    if a.slices:   # the raw evidence: the two strongest pitches in each twelfth of a beat
        b0, b1 = [float(z) for z in a.slices.split("-")]
        for gi, g in enumerate(P.places):
            print(f"\n   #{gi + 1}, strongest two pitches per twelfth of a beat")
            for b in range(int(b0), int(b1)):
                row = []
                for q in range(12):
                    f = min(C.shape[1] - 1, int(np.interp(b + (q + .5) / 12 + lag, np.arange(len(g)), g) * SR / HOP))
                    z = [sal(C[:, f], m) for m in cand]
                    row.append("/".join(nm(cand[i]) for i in np.argsort(z)[::-1][:2]))
                print(f"   {bb(b, P.bpb)}  " + " ".join(f"{r:8}" for r in row))


if __name__ == "__main__":
    main()
