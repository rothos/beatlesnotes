"""Shared by tune.py and chords.py: a chart, its record, and every place the passage is played."""
import json
import os
import re
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf

from align import grids, template

CACHE = Path(os.environ["CACHE"])
FIGS = {f["id"]: f for f in json.loads(Path(os.environ["FIGURES"]).read_text())}
ALIGN = json.loads((CACHE.parent / "cache2/align.json").read_text())
NAMES = "C C# D Eb E F F# G Ab A Bb B".split()
SR = 22050


def bb(x, bpb):
    """a beat counted from 0 -> 'bar.beat', both counted from 1"""
    b = int(np.floor(x / bpb + 1e-6))
    return f"{b + 1}.{x - b * bpb + 1:.2f}"


class Passage:
    def __init__(self, fid, at=None, ratio=None, track=None):
        self.fig = FIGS[fid]
        self.id, self.bpb, self.n = fid, self.fig["bpb"], int(np.ceil(self.fig["total"] - 1e-6))
        songs = [(s, r) for s in ALIGN for r in s["rows"] if r["id"] == fid] or \
                [(s, None) for s in ALIGN if (s["essay"], s["part"]) == (self.fig["essay"], self.fig["part"])]
        if track:
            songs = [x for x in songs if track.lower() in x[0]["file"].lower()] or songs
        self.song, row = max(songs, key=lambda x: max([o["ev"] for o in x[1]["opts"].values()] or [0]) if x[1] else -1)
        rn = ratio or self.song.get("ratio", "1")
        self.r = {"0.333": 1 / 3, "0.5": .5, "1": 1., "2": 2., "3": 3.}[rn]
        self.file, self.ratio = self.song["file"], rn
        d = np.load(CACHE / (self.file + ".npz"))
        self.d, self.beats = d, d["beats"]
        self.cents = 100 * (self.song["tuning"] - self.song.get("tr", 0))   # the record against the chart's key
        opt = row and row["opts"].get(rn)
        self.ev = opt["ev"] if opt else 0
        if at:
            starts = at
        elif opt:
            starts = self.others(opt["start"])
        else:
            raise SystemExit(f"{fid}: no match on the record found by its chords. Find it yourself and pass --at SECONDS[,SECONDS...] (where the chart's first downbeat falls).")
        self.places = [self.grid(t) for t in starts]
        self.places = [g for g in self.places if g is not None]

    def grid(self, t):
        """times of the chart's beats (n+1 of them) from the one nearest t"""
        gs = grids(self.beats, self.r)
        g = min(gs, key=lambda g: np.abs(g - t).min())
        i = int(np.abs(g - t).argmin())
        g = g[i:i + self.n + 1]
        if len(g) < 5:
            return None
        while len(g) < self.n + 1:   # runs past the last tracked beat
            g = np.append(g, 2 * g[-1] - g[-2])
        return g

    def chroma(self, t0, t1):
        C = self.d["cqt"].astype(float)
        a, b = int(t0 * SR / 512), max(int(t1 * SR / 512), int(t0 * SR / 512) + 1)
        P = np.log1p(50 * C[:, a:b] / (C.max() + 1e-9))
        ch = P.reshape(6, 12, -1).sum(0).mean(1) if P.shape[1] else np.zeros(12)
        ch = ch - ch.mean()
        return ch / (np.linalg.norm(ch) + 1e-9)

    def others(self, start):
        """the matched place, and every other place whose harmony goes the same way"""
        g0 = [g for g in grids(self.beats, self.r)]
        g = min(g0, key=lambda g: np.abs(g - start).min())
        X = np.array([self.chroma(a, b) for a, b in zip(g, g[1:])])
        i0, n = int(np.abs(g - start).argmin()), min(self.n, len(g) - 1 - int(np.abs(g - start).argmin()))
        ref = X[i0:i0 + n]
        s = np.array([(X[i:i + n] * ref).sum() / n for i in range(len(X) - n + 1)])
        T, _ = template(self.fig)
        ts = np.array([(np.roll(X[i:i + n], self.song.get("tr", 0), 1) * T[:n]).sum() / n for i in range(len(s))]) if T is not None else s
        keep, order = [], np.argsort(-s)
        for i in order:
            if s[i] < 0.62 or ts[i] < ts[i0] - 0.12:
                continue
            if all(abs(i - k) >= max(4, 0.75 * n) for k in keep):
                keep.append(int(i))
        self.sim = {round(float(g[k]), 2): round(float(s[k]), 2) for k in sorted(keep)}
        return [float(g[k]) for k in sorted(keep)][:6]

    def sound(self, stem):
        p = CACHE / "split" / f"{self.file}.{stem}.flac"
        if not p.exists():
            raise SystemExit(f"{p.name} isn't split yet; wait a few minutes (see split.log) or do another chart first")
        return sf.read(p, dtype="float32")[0]

    def lag(self):
        """how late the band's attacks fall after the tracked beats, in chart beats (they all share it)"""
        y = self.sound("drums") + self.sound("rest") + self.sound("bass")
        o = librosa.onset.onset_strength(y=y, sr=SR, hop_length=64, lag=4)
        acc = np.zeros(48)
        for g in self.places:
            for a, b in zip(g, g[1:]):
                ph = np.arange(-8, 40) / 48
                w = o[np.clip(((a + (b - a) * ph) * SR / 64).astype(int), 0, len(o) - 1)]
                acc += w / (w.max() + 1e-6)
        k = np.arange(-8, 40) / 48
        near = np.abs(k) <= 0.17
        return float(k[near][acc[near].argmax()]), acc / max(1, sum(len(g) - 1 for g in self.places))

    def head(self):
        p = f"{self.id}  {self.fig['title']}  | record: {self.file.split('__')[-1]}  | {self.n} chart beats, {self.bpb} to a bar | match strength {self.ev} | record {self.cents:+.0f} cents from the chart's key"
        q = "   played at (seconds): " + ", ".join(f"#{i + 1} {g[0]:.2f}-{g[-1]:.2f}" for i, g in enumerate(self.places))
        warn = "\n   WARNING: weak match. Check that these places really are this passage before believing anything below." if self.ev < 0.15 else ""
        return p + "\n" + q + warn


def at_arg(s):
    return [float(x) for x in s.split(",")] if s else None
