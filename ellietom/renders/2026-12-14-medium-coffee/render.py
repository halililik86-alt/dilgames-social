"""Final kurgu: yeni 2. sahne, 1. sn yakınlaştırma, koyu plakalı metinler, uzayan final."""
import json, re, subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

FPS = 30
W_, H_ = 720, 1280
YEL = (255, 216, 77, 255)
WHITE = (255, 255, 255, 255)

def run(cmd):
    print("+", " ".join(map(str, cmd)), flush=True)
    r = subprocess.run(cmd, text=True, capture_output=True)
    if r.returncode:
        print(r.stdout[-3000:], r.stderr[-6000:]); raise SystemExit(r.returncode)
    return r

def font(sz, bold=True):
    for q in (("Inter:style=Bold" if bold else "Inter:style=SemiBold"), "DejaVu Sans:style=Bold"):
        f = subprocess.run(["fc-match", "-f", "%{file}", q], text=True, capture_output=True).stdout.strip()
        if f and Path(f).exists():
            try: return ImageFont.truetype(f, sz)
            except Exception: pass
    return ImageFont.load_default()

# Kaynak (story) kare sınırları, 30 fps: 0 | 1.0 | 3.0667 || yeni sahne 5 s || 7.6667 | 10.4 | 11.9 | 14.8 (+donma)
SEGS = [  # (kaynak, başlangıç, bitiş, zoom: (w,h,x,y) ya da None)
    ("story", 0.0, 1.0, None),
    ("story", 1.0, 92/30, (590, 1049, 65, 35)),
    ("scene2", 0.0, 86/30, None),
    ("story", 178/30, 230/30, None),
    ("story", 230/30, 312/30, None),
    ("story", 312/30, 357/30, (480, 853, 136, 230)),
    ("story", 357/30, 444/30, None),
]
FREEZE = 2.2

def out_times():
    t, ts = 0.0, []
    for s in SEGS:
        d = s[2] - s[1]; ts.append((t, t + d)); t += d
    return ts, t + FREEZE

def wrap(dr, text, fnt, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if dr.textlength(test.replace("*", ""), font=fnt) <= maxw: cur = test
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def draw_line(dr, y, line, fnt, color):
    total = dr.textlength(line.replace("*", ""), font=fnt); x = (W_ - total) / 2
    hl = False
    for part in re.split(r"(\*)", line):
        if part == "*": hl = not hl; continue
        if not part: continue
        dr.text((x + 2, y + 3), part, font=fnt, fill=(0, 0, 0, 160))
        dr.text((x, y), part, font=fnt, fill=YEL if hl else color)
        x += dr.textlength(part, font=fnt)

def plate(img, band, text, size, color=WHITE):
    y0, y1 = band[:2]
    full = len(band) > 2
    dr = ImageDraw.Draw(img, "RGBA")
    x0, x1 = (-40, W_ + 40) if full else (18, W_ - 18)
    dr.rounded_rectangle((x0, y0, x1, y1), radius=30, fill=(14, 14, 20, 255))
    if not text: return
    for fsz in range(size, 22, -2):
        fnt = font(fsz); blocks = [wrap(dr, t, fnt, W_ - 90) for t in text.split("\n")]
        lines = [l for b in blocks for l in b]
        lh = int(fsz * 1.22)
        if lh * len(lines) <= (y1 - y0) - 24: break
    y = y0 + ((y1 - y0) - lh * len(lines)) / 2 - fsz * 0.08
    for l in lines:
        draw_line(dr, y, l, fnt, color); y += lh

def overlays(ts, end):
    K = lambda i: ts[i]
    S = [  # (başlangıç, bitiş, [(bant, metin, punto)])
        (0.0, K(0)[1], [((195, 335), "HE ORDERED A *“MEDIUM”*…", 50), ((850, 975), "I asked for a *MEDIUM* Turkish coffee!", 40)]),
        (K(1)[0], K(1)[1], [((185, 375), "*MEDIUM* = SIZE", 64), ((985, 1155), "I asked for a *MEDIUM* Turkish coffee!", 44)]),
        (K(2)[0], K(2)[1], [((110, 250), "*MEDIUM SWEET* = HOW MUCH SUGAR", 46), ((1060, 1185), "Medium is the *SIZE*, Tom! Say medium *SWEET*.", 40)]),
        (K(3)[0], K(3)[1], [((195, 335), "*MEDIUM SWEET* = HOW MUCH SUGAR", 46), ((850, 975), "Medium is the *SIZE*, Tom! Say medium *SWEET*.", 40)]),
        (K(4)[0], K(4)[1], [((195, 335), "NO SUGAR · *MEDIUM SWEET* · SWEET", 46), ((850, 975), "No sugar, *medium sweet*, or sweet.", 40)]),
        (K(5)[0], K(5)[1], [((110, 220), "*UNESCO* HERITAGE SINCE 2013", 44), ((915, 1130, "full"), "Fun fact: it's *UNESCO* heritage!", 46)]),
        (K(6)[0], K(6)[1] - (444 - 400) / 30, [((850, 975), "Fun fact: it's *UNESCO* heritage!", 40)]),
        (K(6)[1] - (444 - 400) / 30, K(6)[1], [((150, 350), "HOW DO YOU TAKE *YOURS*?", 52), ((850, 975), "Of course it is.", 40)]),
        (K(6)[1], end + 0.1, [((150, 360), "HOW DO YOU TAKE *YOURS*?\nNo sugar · Medium sweet · Sweet", 52), ((850, 975), "*COMMENT* BELOW", 50)]),
    ]
    return S

def main(story, scene2, OUT, WK):
    ts, end = out_times()
    print("segment times", ts, "end", end)
    # Not: 5. segment (11.9–14.8) içinde "Of course it is." 13.333'te başlıyor -> 400. kare.
    # 1) taban video + ses
    fc, vl, al = [], [], []
    for i, (src, a, b, z) in enumerate(SEGS):
        inp = 0 if src == "story" else 1
        f = f"[{inp}:v]trim=start={a:.4f}:end={b:.4f},setpts=PTS-STARTPTS,fps={FPS}"
        if z: f += f",crop={z[0]}:{z[1]}:{z[2]}:{z[3]},scale={W_}:{H_}:flags=lanczos"
        else: f += f",scale={W_}:{H_}:flags=lanczos"
        f += ",setsar=1,format=yuv420p"
        if i == len(SEGS) - 1: f += f",tpad=stop_mode=clone:stop_duration={FREEZE}"
        fc.append(f + f"[v{i}]"); vl.append(f"[v{i}]")
    fc.append("".join(vl) + f"concat=n={len(SEGS)}:v=1:a=0[vb]")
    # ses: Ellie'nin repliği yeni sahnede yoktu; ses baştan sona orijinal hikâyeden, kesintisiz (video kare süreleri aynı)
    fc.append(f"[0:a]atrim=0:{444/30:.4f},asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo,afade=t=out:st={444/30-0.15:.4f}:d=0.15[a0]")
    # son kartta sessizlik kalmasın: yeni sahnenin kafe sesi, yumuşak giriş/çıkış
    fc.append(f"[1:a]atrim=2.9:5.0,asetpts=PTS-STARTPTS,aresample=44100,aformat=channel_layouts=stereo,volume=0.8,afade=t=in:d=0.15,afade=t=out:st=1.5:d=0.6,adelay={int(444/30*1000)-100}|{int(444/30*1000)-100}[amb]")
    fc.append(f"[a0][amb]amix=inputs=2:normalize=0:duration=longest,apad=whole_dur={end:.3f},loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100[ab]")
    base = WK / "base.mp4"
    run(["ffmpeg", "-y", "-hide_banner", "-i", str(story), "-i", str(scene2), "-filter_complex", ";".join(fc),
         "-map", "[vb]", "-map", "[ab]", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-c:a", "aac", "-b:a", "192k",
         "-t", f"{end:.3f}", str(base)])
    # 2) metin plakaları
    ovs = overlays(ts, end); args = ["ffmpeg", "-y", "-hide_banner", "-i", str(base)]; chain, last = [], "[0:v]"
    for j, (a, b, items) in enumerate(ovs):
        img = Image.new("RGBA", (W_, H_), (0, 0, 0, 0))
        for band, text, sz in items: plate(img, band, text, sz)
        p = WK / f"ov{j}.png"; img.save(p); args += ["-loop", "1", "-t", f"{end:.3f}", "-i", str(p)]
        chain.append(f"{last}[{j+1}:v]overlay=0:0:enable='between(t,{a:.4f},{b - 0.001:.4f})'[o{j}]"); last = f"[o{j}]"
    final = OUT / "ellietom_medium_coffee_final_9x16.mp4"
    args += ["-filter_complex", ";".join(chain), "-map", last, "-map", "0:a", "-c:v", "libx264", "-preset", "slow", "-crf", "18",
             "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "copy", "-movflags", "+faststart", "-t", f"{end:.3f}", str(final)]
    run(args)
    # 3) kontrol çıktıları
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", "1.6", "-i", str(final), "-frames:v", "1", "-q:v", "2", str(OUT / "cover.jpg")])
    d = WK / "chk"; d.mkdir(exist_ok=True)
    run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(final), "-vf", "fps=4,scale=240:-2", str(d / "%03d.png")])
    fs = sorted(d.glob("*.png")); cols = 6; w, h = Image.open(fs[0]).size; rows = (len(fs) + cols - 1) // cols
    S = Image.new("RGB", (cols * w, rows * (h + 18)), "white"); dr = ImageDraw.Draw(S)
    for i, f in enumerate(fs):
        x, y = (i % cols) * w, (i // cols) * (h + 18); S.paste(Image.open(f).convert("RGB"), (x, y + 18)); dr.text((x + 4, y + 3), f"{i/4:.2f}s", fill="black")
    S.save(OUT / "sheet_final.jpg", quality=85)
    for t in (0.5, 1.5, 4.0, 6.5, 9.0, 11.0, 12.5, 14.2, 16.0):
        run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", str(t), "-i", str(final), "-frames:v", "1", "-q:v", "3", str(OUT / f"final_{t:05.2f}.jpg")])
    rep = {"segments_out": ts, "duration": end}
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(final), "-af", "ebur128=peak=true", "-f", "null", "-"], text=True, capture_output=True)
    rep["loudness"] = r.stderr[-900:]
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(final), "-af", "silencedetect=noise=-35dB:d=0.25", "-f", "null", "-"], text=True, capture_output=True)
    rep["silences"] = re.findall(r"silence_(?:start|end): [0-9.]+", r.stderr)
    r = run(["ffprobe", "-v", "error", "-print_format", "json", "-show_streams", "-show_format", str(final)]); rep["probe"] = json.loads(r.stdout)
    # 4) konuşma dökümü (replik zamanları ve aralar)
    try:
        subprocess.run(["python3", "-m", "pip", "install", "-q", "--break-system-packages", "faster-whisper==1.1.1"], check=True)
        from faster_whisper import WhisperModel
        m = WhisperModel("small.en", device="cpu", compute_type="int8")
        segs, _ = m.transcribe(str(final), word_timestamps=True, vad_filter=False)
        rep["words"] = [(round(wd.start, 2), round(wd.end, 2), wd.word) for s in segs for wd in s.words]
    except Exception as e:
        rep["words_error"] = repr(e)
    (OUT / "render_report.json").write_text(json.dumps(rep, indent=1))
