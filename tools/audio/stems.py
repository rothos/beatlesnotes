"""Split the tracks whose charts write out a tune or bass line (demucs), and track the pitch of voice and bass
-> CACHE/stems/<track>.npz     python stems.py "~/Downloads/The Beatles" figures.json CACHE [start]
"""
import json
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np
import torch
from demucs.apply import apply_model
from demucs.pretrained import get_model

from align import norm


def main(src, figs, cache, k=0):
    want = {norm(f["title"]) for f in json.loads(Path(figs).read_text()) if any(e.get("kind") == "note" for e in f["events"])}
    files = [f for f in sorted(src.rglob("*.mp3")) if norm(f.stem) in want]
    files = files[k:] + files[:k]
    out = cache / "stems"
    out.mkdir(exist_ok=True)
    model = get_model("htdemucs").eval()
    for n, f in enumerate(files):
        o = out / (str(f.relative_to(src)).replace("/", "__")[:-4] + ".npz")
        if o.exists():
            continue
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:a:0", "-ac", "2", "-ar", "44100", "-f", "f32le", "-"], capture_output=True, check=True).stdout
        x = torch.from_numpy(np.frombuffer(raw, np.float32).copy().reshape(-1, 2).T)
        ref = x.mean(0)
        with torch.no_grad():
            y = apply_model(model, ((x - ref.mean()) / ref.std())[None], device="mps", overlap=0.1)[0]
        stems = {s: librosa.resample(y[i].mean(0).cpu().numpy(), orig_sr=44100, target_sr=22050) for i, s in enumerate(model.sources)}
        res = {"f0_hop": 1024}
        for s, lo, hi in (("vocals", 80, 1000), ("bass", 35, 400)):
            f0, voiced, p = librosa.pyin(stems[s], fmin=lo, fmax=hi, sr=22050, frame_length=2048 if s == "vocals" else 4096, hop_length=1024, resolution=0.25)
            res[s + "_f0"], res[s + "_p"] = f0.astype(np.float32), p.astype(np.float32)
        for s in ("vocals", "bass", "other"):
            C = np.abs(librosa.cqt(stems[s], sr=22050, hop_length=512, fmin=librosa.note_to_hz("C1"), n_bins=84))
            res[s + "_cqt"] = C.astype(np.float16)
        np.savez_compressed(o, **res)
        print(f"{n + 1}/{len(files)} {f.stem}", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), sys.argv[2], Path(sys.argv[3]), int(sys.argv[4]) if len(sys.argv) > 4 else 0)
