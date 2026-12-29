"""Find where each chart sits on its record, and how fast it goes there -> CACHE/align.json

    python align.py figures.json CACHE

For each chart: slide its chords over the track's beat-by-beat chroma, at one, two or half a tracked beat per
chart beat, and keep the best place. All of a song's charts vote on the beat ratio together.
"""
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

RATIOS = {"0.333": 1 / 3, "0.5": 0.5, "1": 1.0, "2": 2.0, "3": 3.0}   # tracked beats to one of Pollack's


# Pollack's titles (or a file's mislabelled one) -> the track's
ALIAS = {"revolution": "revolutionandrevolution1", "littleme": "littlechild", "withalittlehelpfrommyfriends": "withalittlehelpfromfriends",
         "everybodysgotsomethingtohideexceptmeandmymonkey": "everybodysgotsomethingtohideexceptformeandmymonkey",
         "revolution1": "revolutionandrevolution1", "maggiemae": "maggiemaeandothergetbacksessionfragments"}


def norm(t):
    t = t.lower().replace("&", "and").replace("`", "'")
    t = re.sub(r"\(.*?\)", "", t)
    t = re.sub(r"[^a-z0-9]+", "", t)
    t = re.sub(r"^\d\d(?=[a-z])", "", t)
    return ALIAS.get(t, t)


def tempo(beats):
    """bpm of a run of beats: a line fitted through them, ignoring dropped or doubled beats"""
    if len(beats) < 4:
        return None
    ibi = np.diff(beats)
    med = np.median(ibi)
    idx = np.concatenate([[0], np.cumsum(np.maximum(1, np.round(ibi / med)))])
    return 60 / np.polyfit(idx, beats, 1)[0]


def grids(beats, r):
    """the beats as Pollack counts them, in every phase"""
    if r >= 1:
        return [beats[k::int(r)] for k in range(int(r))]
    n = round(1 / r)
    return [np.sort(np.concatenate([beats[:-1] + np.diff(beats) * k / n for k in range(n)] + [beats[-1:]]))]


def chroma_at(d, g):
    C = np.asarray(d["cqt"], float)
    fr = np.clip((g * 22050 / 512).astype(int), 0, C.shape[1])
    P = np.log1p(50 * C / (C.max() + 1e-9))
    ch = P.reshape(6, 12, -1).sum(0)
    out = np.array([ch[:, a:max(b, a + 1)].mean(1) if a < ch.shape[1] else np.zeros(12) for a, b in zip(fr, fr[1:])])
    out -= out.mean(1, keepdims=True)
    return out / (np.linalg.norm(out, axis=1, keepdims=True) + 1e-9)


def template(fig):
    n = int(round(fig["total"]))
    T, last, ev = np.zeros((n, 12)), None, {}
    evs = sorted([e for e in fig["events"] if e.get("kind") in ("chord", "hold")], key=lambda e: e["beat"])
    times = [(e["beat"], e.get("chord")) for e in evs if e.get("chord")]
    if not times:
        return None, 0
    for b in range(n):
        cur = [c for t, c in times if t <= b + 0.25]
        if not cur:
            continue
        c = cur[-1]
        v = np.zeros(12)
        for i in c["iv"]:
            v[(c["pc"] + i) % 12] += 1
        v[c["pc"]] += 0.3
        v -= v.mean()
        T[b] = v / np.linalg.norm(v)
    names = {c["text"] for _, c in times}
    return T, len(names)


def local_tempo(beats, w=16):
    """bpm over every run of w beats"""
    return np.array([tempo(beats[i:i + w + 1]) for i in range(max(1, len(beats) - w))])


def main_tempo(lt):
    """the commonest local tempo: a median is dragged off by stretches where the tracker counts triplets or halves"""
    x = np.log(lt)
    dens = np.exp(-0.5 * ((x[:, None] - x[None]) / 0.02) ** 2).sum(1)
    return float(np.median(lt[np.abs(x - x[dens.argmax()]) < 0.04]))


def place(X, T, on):
    """score of the chart at every starting beat, for the record at pitch, a semitone below and a semitone above;
    minus what the same chart scores in unrelated keys, so short or static charts don't look better than they are"""
    n = len(T)
    ok = np.abs(T).sum(1) > 0
    def slide(k):
        S = np.roll(X, k, 1) @ T.T
        return np.array([np.trace(S[i:i + n]) for i in range(len(X) - n + 1)]) / ok.sum()
    null = [slide(k).max() for k in (2, 3, 4, 6, 8, 9, 10)]
    bonus = 0.02 * on[:len(X) - n + 1]
    return {k: slide(k) + bonus for k in (0, 1, -1)}, float(np.mean(null))


def main(figs, cache):
    figs = json.loads(Path(figs).read_text())
    tracks = defaultdict(list)
    for p in sorted(cache.glob("*.npz")):
        k = "reprise" if "Reprise" in p.stem else norm(p.stem.split("__")[-1])
        tracks[k].append(p)
    songs = defaultdict(list)
    for f in figs:
        songs[(f["essay"], f["part"], f["title"])].append(f)
    out, missing = [], []
    for (essay, part, title), fs in songs.items():
        ps = tracks.get("reprise" if "Reprise" in (title or "") else norm(title or ""))
        if not ps:
            missing.append(title)
            continue
        for p in ps:
            d = np.load(p)
            beats, down = d["beats"], d["down"]
            if len(beats) < 16:
                print("few beats:", p.stem)
                continue
            cand = {}
            for rn, r in RATIOS.items():
                if rn in ("0.333", "3") and not re.search(r"\b(3/4|6/8|12/8|9/8)", fs[0]["meter"] or ""):
                    continue
                gs = grids(beats, r)
                Xs = [(g, chroma_at(d, g), np.array([np.abs(down - t).min() < 0.04 for t in g], float)) for g in gs]
                for f in fs:
                    T, nch = template(f)
                    if T is None or nch < 2 or len(T) < 4:
                        continue
                    for g, X, on in Xs:
                        if len(X) < len(T):
                            continue
                        sc, null = place(X, T, on)
                        cand.setdefault(f["id"], {}).setdefault(rn, []).append((g, sc, null, len(T)))
            # the song's pitch (at, below or above the chart's key) and beat ratio, by all charts together
            votes = {}
            for rn in RATIOS:
                for tr in (0, 1, -1):
                    v = [(max(sc[tr].max() - null for _, sc, null, _ in c[rn]), n[0][3] ** 0.5) for c in cand.values() if rn in c for n in [c[rn]]]
                    if v:
                        votes[rn, tr] = float(np.average([x[0] for x in v], weights=[x[1] for x in v])) - (0.02 if tr else 0)
            lt = local_tempo(beats)
            rec = {"essay": essay, "part": part, "title": title, "file": p.stem, "bpm": main_tempo(lt),
                   "lo": float(np.percentile(lt, 10)), "hi": float(np.percentile(lt, 90)), "tuning": float(d["tuning"]), "dur": float(d["dur"]),
                   "bar": int(np.median(np.diff(np.searchsorted(beats, down - 0.02)))) if len(down) > 4 else None, "rows": []}
            if votes:
                tr = max(votes, key=votes.get)[1]
                rv = {rn: round(votes[rn, tr], 3) for rn in RATIOS if (rn, tr) in votes}
                best = max(rv, key=rv.get)
                rec.update(tr=tr, ratio=best, votes=rv, margin=round(rv[best] - max([v for k, v in rv.items() if k != best] or [0]), 3))
                for fid, c in cand.items():
                    opts = {}
                    for rn, lst in c.items():
                        for g, sc, null, n in lst:
                            m = sc[tr].max()
                            if rn not in opts or m - null > opts[rn]["ev"]:
                                i = int(np.flatnonzero(sc[tr] >= m - 0.05)[0])   # the first of the equally good places
                                a, b = float(g[i]), float(g[min(i + n, len(g) - 1)])
                                opts[rn] = {"ev": round(float(m - null), 3), "score": round(float(m), 3), "start": round(a, 2), "end": round(b, 2),
                                            "bpm": tempo(run := beats[(beats >= a - 0.03) & (beats <= b + 0.03)]), "n": n,
                                            "steady": bool(len(run) > 4 and np.mean(np.abs(np.diff(run) / np.median(np.diff(run)) - 1) < 0.12) > 0.9)}
                    rec["rows"].append({"id": fid, "opts": opts})
            out.append(rec)
    (cache / "align.json").write_text(json.dumps(out))
    print(len(out), "song/track pairs;", len(missing), "without a track:", missing)


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
