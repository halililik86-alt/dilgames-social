#!/usr/bin/env python3
"""Ellie & Tom 'medium coffee' final kurgusu (tek seferlik).
mode=analyze: kaynakları indirir, ölçer, kare sayfası çıkarır.
mode=render : render_plan.json'a göre final mp4'ü üretir.
Çıktılar alıcının açık anahtarıyla şifrelenir (repo herkese açık)."""
import json, os, subprocess, sys, tarfile, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
W = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "etwork"
W.mkdir(parents=True, exist_ok=True)
OUT = W / "out"; OUT.mkdir(exist_ok=True)
job = json.loads((HERE / "job.json").read_text())

def sh(cmd, **kw):
    print("+", cmd if isinstance(cmd, str) else " ".join(map(str, cmd)), flush=True)
    return subprocess.run(cmd, shell=isinstance(cmd, str), check=True, text=True, capture_output=True, **kw)

def dl(url, dst):
    if not dst.exists():
        sh(["curl", "-sSfL", "--retry", "3", "-o", str(dst), url])
    return dst

def probe(p):
    r = sh(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(p)])
    return json.loads(r.stdout)

def scenes(p, thr=0.25):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(p), "-vf", f"select='gt(scene,{thr})',showinfo", "-f", "null", "-"],
                       text=True, capture_output=True)
    return [float(m) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr)]

def silences(p):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(p), "-af", "silencedetect=noise=-32dB:d=0.25", "-f", "null", "-"],
                       text=True, capture_output=True)
    s = re.findall(r"silence_start: ([0-9.]+)", r.stderr); e = re.findall(r"silence_end: ([0-9.]+)", r.stderr)
    return list(zip(map(float, s), map(float, e + ["nan"] * (len(s) - len(e)))))

def sheet(p, step, name, cols=6):
    from PIL import Image, ImageDraw
    d = W / ("fr_" + name); d.mkdir(exist_ok=True)
    sh(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(p), "-vf", f"fps=1/{step},scale=240:-2", str(d / "%03d.png")])
    fs = sorted(d.glob("*.png"))
    if not fs: return
    im0 = Image.open(fs[0]); w, h = im0.size
    rows = (len(fs) + cols - 1) // cols
    S = Image.new("RGB", (cols * w, rows * (h + 18)), "white"); dr = ImageDraw.Draw(S)
    for i, f in enumerate(fs):
        x, y = (i % cols) * w, (i // cols) * (h + 18)
        S.paste(Image.open(f).convert("RGB"), (x, y + 18)); dr.text((x + 4, y + 3), f"{i*step:.2f}s", fill="black")
    S.save(OUT / f"sheet_{name}.jpg", quality=85)

def encrypt_and_store(tag):
    tarp = W / f"{tag}.tar"
    with tarfile.open(tarp, "w") as t:
        for f in sorted(OUT.iterdir()): t.add(f, arcname=f.name)
    key = os.urandom(32).hex()
    dst = HERE / "results"; dst.mkdir(exist_ok=True)
    sh(["openssl", "enc", "-aes-256-cbc", "-pbkdf2", "-salt", "-in", str(tarp), "-out", str(dst / f"{tag}.tar.enc"), "-pass", f"pass:{key}"])
    kp = W / "k.txt"; kp.write_text(key)
    sh(["openssl", "pkeyutl", "-encrypt", "-pubin", "-inkey", str(HERE / "recipient_pub.pem"), "-pkeyopt", "rsa_padding_mode:oaep",
        "-in", str(kp), "-out", str(dst / f"{tag}.key.enc")])
    kp.unlink()

story = dl(job["story_url"], W / "story.mp4")
s2 = dl(job["scene2_url"], W / "scene2.mp4")

if job["mode"] == "analyze":
    rep = {}
    for n, p in (("story", story), ("scene2", s2)):
        rep[n] = {"probe": probe(p), "scenes": scenes(p), "silences": silences(p)}
        sheet(p, 0.25 if n == "story" else 0.5, n)
        # tam boy birkaç kare (metin konumları için)
    for t in (0.5, 2.0, 5.0, 8.0, 10.5, 13.0):
        sh(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", str(t), "-i", str(story), "-frames:v", "1", str(OUT / f"full_{t:05.2f}.jpg")])
    (OUT / "analysis.json").write_text(json.dumps(rep, indent=1))
    encrypt_and_store("analyze")
elif job["mode"] == "render":
    sys.path.insert(0, str(HERE)); import render
    render.main(story, s2, OUT, W)
    encrypt_and_store("render")
