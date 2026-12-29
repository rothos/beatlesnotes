"""Split each track into voice, bass and the rest (demucs), kept as sound -> CACHE/split/<track>.<stem>.flac (mono, 22050 Hz)

    python split.py "~/Downloads/The Beatles" CACHE first.json     (first.json: track names to do first)
"""
import json
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
import torch
from demucs.apply import apply_model
from demucs.pretrained import get_model

src, cache = Path(sys.argv[1]).expanduser(), Path(sys.argv[2])
first = json.loads(Path(sys.argv[3]).read_text())
out = cache / "split"
out.mkdir(exist_ok=True)
name = lambda f: str(f.relative_to(src)).replace("/", "__")[:-4]
files = {name(f): f for f in sorted(src.rglob("*.mp3"))}
files = {k: v for k, v in files.items() if (cache / (k + ".npz")).exists()}
order = [k for k in first if k in files] + [k for k in files if k not in set(first)]
model = get_model("htdemucs").eval()
for n, k in enumerate(order):
    if (out / (k + ".rest.flac")).exists():
        continue
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(files[k]), "-map", "0:a:0", "-ac", "2", "-ar", "44100", "-f", "f32le", "-"], capture_output=True, check=True).stdout
    x = torch.from_numpy(np.frombuffer(raw, np.float32).copy().reshape(-1, 2).T)
    m, s = x.mean(), x.mean(0).std()
    with torch.no_grad():
        y = apply_model(model, ((x - m) / s)[None], device="mps", overlap=0.1)[0]
    y = {a: y[i].mean(0).cpu().numpy() * float(s) for i, a in enumerate(model.sources)}
    for a, z in (("voice", y["vocals"]), ("bass", y["bass"]), ("drums", y["drums"]), ("rest", y["other"])):
        sf.write(out / f"{k}.{a}.flac", np.clip(librosa.resample(z, orig_sr=44100, target_sr=22050), -1, 1), 22050)
    print(f"{n + 1}/{len(order)} {k}", flush=True)
