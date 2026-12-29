"""CACHE/align.json -> data/recordings.json: each song's tempo, pitch and beat count, measured from the record.

    python make_recordings.py CACHE
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent

# Where the charts fit two counts about equally well, the one whose section lengths match the record.
# Tracked beats to one of Pollack's beats.
RULED = {
    "Tell Me Why": 1, "Thank You Girl": 1, "Getting Better": 1, "Yellow Submarine": 1, "Eleanor Rigby": 1, "Paperback Writer": 1,
    "Love Me Do": 1, "The End": 1, "Blue Jay Way": 1, "Dear Prudence": 1, "“Revolution” and “Revolution 1”": 1,
    "It's All Too Much": 1,
    "Blackbird": 0.5,           # two chart beats to the foot tap (by ear)
    "What Goes On?": 0.5,       # refrain 0:06-0:30
    "One After 909": 0.5,       # verse 0:09-0:30
    "Mother Nature's Son": 0.5, # a 16-bar verse takes 22 seconds
    "Everybody's Got Something To Hide Except For Me And My Monkey": 0.5,  # 8-bar intro takes 8 seconds
}
# Where the tracker locked on to the wrong beat for most of the song
BPM = {
    "Blue Jay Way": 76,   # its 102 is 4/3 of the real beat; the first verse, 0:19-0:43, tracks cleanly at 74-77 (and by ear)
}
# Songs that really change speed, where the change happens to look like a tracker slip (3:2, 4:3)
CHANGES = {"Lucy In The Sky With Diamonds", "The Continuing Story Of Bungalow Bill", "You Know My Name (Look Up The Number)"}
# Openings at their own speed, read off the beats of the first seconds (the matcher only accepts strong, steady matches)
OPENINGS = {
    "108.1": 121, "108.2": 126,   # Lucy: the intro and first verse start slow and gather speed
    "63.1": 133, "7.1": 126, "187.1": 155, "110.1": 103, "157.1": 97, "170.1": 170, "151.1": 110, "109.1": 115,
    "117.2": 79, "140.1": 89, "149.1": 79, "184.1": 78,
    "152.1": 72,                  # Honey Pie: the slow, spoken-sung introduction, about half the song's speed
}
# Passages out of tempo: [beat of the chart, seconds] for the chords, timed from the record's chroma and onsets
FREE = {
    "96.1": [[0, 0], [2, 1.68], [4, 3.58], [8, 6.32], [12, 8.16], [16, 9.70]],                             # Here, There and Everywhere
    "32.1": [[0, 0], [4, 3.02], [6, 3.93], [8, 6.48], [12, 9.18], [14, 10.83], [16, 14.2]],     # Do You Want to Know a Secret
    "68.1": [[0, 0], [8, 3.97], [12, 5.36], [16, 6.99], [24, 9.22]],                            # You Like Me Too Much
    "182.1": [[0, 0], [8, 8.97], [10, 13.2]],                                                   # I Want You: steady 6/8, last chord held
}
# Charts that count their beats differently from the rest of their song: (tempo, chart beats to each of its beats)
COUNTED = {
    "127.4": (95, 1),             # Lady Madonna: the last lick, slowing (by ear)
    "74.1": (None, 1), "74.2": (None, 1), "74.3": (None, 1),   # I've Just Seen A Face: these charts are in 2/2
    "178.4": (None, 1),           # Something: timed against the record at 1:14
}
FRAC = {"0.333": 1 / 3, "0.5": 0.5, "1": 1, "2": 2, "3": 3}


def main(cache):
    A = json.loads((cache / "align.json").read_text())
    by = {}
    for s in A:
        by.setdefault((s["essay"], s["part"]), []).append(s)
    out = []
    for (essay, part), ss in sorted(by.items()):
        text = (ROOT / f"content/essays/{essay}.md").read_text()
        block = next(b for b in text.split("+++")[1].split("[[parts]]")[1:] if f'id = "{part}"' in b)
        m = re.search(r'^cd = "(.*)"$', block, re.M)
        cd = m.group(1).replace('\\"', "").lower() if m else ""
        # of two versions, the one on the CD Pollack cites
        def cited(s):
            folder = s["file"].split("__")[0].lower().split("(")[0].strip()
            return folder in cd
        s = sorted(ss, key=lambda s: (not cited(s), s["file"]))[0]
        if len(ss) > 1:
            print("versions:", s["title"], "->", s["file"], "| cd:", cd[:60])
        r = RULED.get(s["title"], FRAC.get(s.get("ratio"), 1))
        rec = {"essay": essay, "part": part, "title": s["title"], "track": s["file"].split("__")[-1], "album": s["file"].split("__")[0],
               "bpm": round(s["bpm"], 1),
               "count": round(1 / r, 3), "cents": round(100 * (s["tuning"] - s.get("tr", 0))), "seconds": round(s["dur"])}
        rec["bpm"] = BPM.get(s["title"], rec["bpm"])
        if essay == "r":   # one note on two records
            other = next(x for x in ss if x is not s)
            rec["versions"] = [{"title": "“Revolution 1”", "bpm": round(other["bpm"], 1)}]
        if s["title"] == "Julia" and rec["bpm"] > 100:   # tracked in eighths; everyone (Isophonics too) counts it at 67
            rec["bpm"], rec["count"] = round(rec["bpm"] / 2, 1), rec["count"] * 2
        # charts of passages at their own speed
        rn = min(FRAC, key=lambda k: abs(FRAC[k] - r))
        own = {}
        for row in s["rows"]:
            o = row["opts"].get(rn)
            if not o or not o["bpm"] or o["ev"] < 0.15 or not o["steady"] or s["title"] in ("Julia", "Her Majesty", "I've Just Seen A Face"):   # (two tracker slips)
                continue
            q = o["bpm"] / rec["bpm"]
            slip = min(abs(max(q, 1 / q) / x - 1) for x in (4 / 3, 3 / 2, 2, 3)) < 0.03
            if 0.6 < q < 1.6 and abs(q - 1) > 0.03 and (not slip or s["title"] in CHANGES):
                own[row["id"]] = round(o["bpm"], 1)
        ids = set(re.findall(r"^```figure (\S+)", text, re.M))
        own.update({k: v for k, v in OPENINGS.items() if k in ids})
        free = {k: v for k, v in FREE.items() if k in ids}
        own.update({k: round(60 * v[-1][0] / v[-1][1] / rec["count"], 1) for k, v in free.items()})   # the average speed
        if free:
            rec["free"] = free
        counted = {k: v for k, v in COUNTED.items() if k in ids}
        own.update({k: bpm for k, (bpm, _) in counted.items() if bpm})
        if counted:
            rec["counts"] = {k: c for k, (_, c) in counted.items()}
        if own:
            rec["charts"] = own
        out.append(rec)
    json.dump({"source": "Measured from the records with beat_this (beats) and librosa (pitch, chroma); see tools/audio/",
               "songs": out}, open(ROOT / "data/recordings.json", "w"), indent=1, ensure_ascii=False)
    print(len(out), "songs -> data/recordings.json")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
