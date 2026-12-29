"""Beats, tuning and chroma of each track -> one .npz per track in a cache folder.

    python analyse.py "~/Downloads/The Beatles" CACHE

Needs torch, librosa, soundfile, ffmpeg and beat_this (github.com/CPJKU/beat_this).
"""
import subprocess
import sys
from pathlib import Path

import librosa
import numpy as np


def load(path, sr=22050):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def main(src, cache):
    from beat_this.inference import Audio2Beats
    a2b = Audio2Beats(checkpoint_path="final0", device="mps", dbn=False)
    cache.mkdir(parents=True, exist_ok=True)
    files = sorted(src.rglob("*.mp3"))
    k = int(sys.argv[3]) if len(sys.argv) > 3 else 0   # start part-way round, to share the work between processes
    files = files[k:] + files[:k]
    for n, f in enumerate(files):
        out = cache / (str(f.relative_to(src)).replace("/", "__")[:-4] + ".npz")
        if out.exists():
            continue
        y = load(f)
        beats, down = a2b(y, 22050)
        h = librosa.effects.harmonic(y, margin=2)
        # tuning: fractional semitone against A440, from the harmonic part
        tuning = float(librosa.estimate_tuning(y=h, sr=22050, n_fft=8192, resolution=0.01))
        C = np.abs(librosa.cqt(h, sr=22050, hop_length=512, fmin=librosa.note_to_hz("C2"), n_bins=72, tuning=tuning))
        np.savez_compressed(out, beats=beats, down=down, tuning=tuning, cqt=C.astype(np.float16), dur=len(y) / 22050)
        ibi = np.diff(beats)
        print(f"{n + 1}/{len(files)} {f.stem}: {60 / np.median(ibi) if len(ibi) else 0:.1f} bpm, {tuning * 100:+.0f} cents", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), Path(sys.argv[2]).expanduser())
