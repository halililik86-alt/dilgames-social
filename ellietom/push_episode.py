#!/usr/bin/env python3
"""Bilgisayarda üretilmiş, onaylı bir Ellie & Tom bölümünü GitHub yayın hattına koyar.

Üretici ajan (bulut oturumu) bunu çalıştırır:
  1) device_stage_files ile bölüm klasöründen şu dosyaları buluta al:
       spec.json, gate.json, publish.json (varsa), cover.jpg, final.mp4
     (+ bilgisayardaki ellietom-autopilot/config.json)
  2) python3 ellietom/push_episode.py <buluttaki bölüm klasörü> [--config <buluttaki config.json>]

Yaptığı:
  - ellietom/episodes/<bölüm>/ altına küçük dosyaları (spec, gate, publish, cover) koyar, main'e iter.
  - final.mp4'ü yalnız o bölüme ait geçici dala (et-media/<bölüm>, geçmişsiz tek commit) iter.
    Yayın iş akışı bütün platformlar başarılı olunca bu dalı siler; depo büyümez.
  - Bilgisayardaki config.json'un "enabled" değerini ellietom/config.json'a taşır (kapatma anahtarı tek yerde kalsın).
Onaylı değilse ya da kapı geçmemişse hiçbir şey itmez.
"""
import argparse, json, os, pathlib, shutil, subprocess, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parent
SMALL = ("spec.json", "gate.json", "publish.json", "cover.jpg", "cover_yt.jpg", "cover_fb.jpg", "cover_tt.jpg")


def run(*a, cwd=REPO, check=True):
    r = subprocess.run(list(a), cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"HATA: {' '.join(a)}\n{r.stdout}\n{r.stderr}")
    return r


def push_main(wt):
    for _ in range(5):
        if run("git", "push", "-q", "origin", "HEAD:main", cwd=wt, check=False).returncode == 0:
            return
        run("git", "fetch", "-q", "origin", "main", cwd=wt)
        run("git", "rebase", "-q", "origin/main", cwd=wt)
    sys.exit("HATA: main'e itilemedi")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", help="buluta alınmış bölüm klasörü (adı = bölüm adı)")
    ap.add_argument("--config", help="bilgisayardaki ellietom-autopilot/config.json'un buluttaki kopyası")
    ap.add_argument("--name", help="bölüm adı (klasör adından farklıysa)")
    ap.add_argument("--only-meta", action="store_true", help="yalnız küçük dosyaları güncelle (ör. publish.json), videoyu itme")
    a = ap.parse_args()

    src = pathlib.Path(a.src).resolve()
    name = a.name or src.name
    spec = json.load(open(src / "spec.json", encoding="utf-8"))
    gate = json.load(open(src / "gate.json", encoding="utf-8")) if (src / "gate.json").exists() else {}
    if spec.get("status") != "approved" or gate.get("pass") is not True:
        sys.exit(f"İTİLMEDİ: status={spec.get('status')} gate.pass={gate.get('pass')} — onaysız bölüm yayın hattına girmez.")
    video = src / spec["files"]["video"]
    if not a.only_meta and (not video.exists() or video.stat().st_size == 0):
        sys.exit(f"HATA: video yok: {video}")

    # Çalışma kopyasına dokunmamak için origin/main'den geçici bir worktree açılır.
    run("git", "fetch", "-q", "origin", "main")
    wt = pathlib.Path(tempfile.mkdtemp(prefix="et-wt-"))
    run("git", "worktree", "add", "-q", "--detach", str(wt), "origin/main")
    try:
        meta(a, src, name, wt)
    finally:
        run("git", "worktree", "remove", "--force", str(wt), check=False)
    if not a.only_meta:
        push_video(spec, video, name)


def meta(a, src, name, wt):
    et = wt / "ellietom"
    dst = et / "episodes" / name
    dst.mkdir(parents=True, exist_ok=True)
    for f in SMALL:
        if (src / f).exists():
            if f == "publish.json" and (dst / f).exists():
                # GitHub'ın yazdığı sonuçlar kaybolmasın: depodakiyle birleştir, depodaki kazanır.
                local = json.load(open(src / f, encoding="utf-8"))
                remote = json.load(open(dst / f, encoding="utf-8"))
                local.update(remote)
                json.dump(local, open(dst / f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            else:
                shutil.copy2(src / f, dst / f)
    cfg_note = ""
    if a.config:
        lc = json.load(open(a.config, encoding="utf-8"))
        rc_path = et / "config.json"
        rc = json.load(open(rc_path, encoding="utf-8"))
        if rc.get("enabled") != lc.get("enabled"):
            rc["enabled"] = bool(lc.get("enabled"))
            json.dump(rc, open(rc_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            open(rc_path, "a").write("\n")
            cfg_note = f", enabled={rc['enabled']}"
    run("git", "add", "ellietom", cwd=wt)
    if run("git", "diff", "--cached", "--quiet", cwd=wt, check=False).returncode != 0:
        run("git", "-c", "user.name=ellietom-bot", "-c", "user.email=ellietom-bot@users.noreply.github.com",
            "commit", "-q", "-m", f"Ellie & Tom: {name} yayın hattına (approved{cfg_note})", cwd=wt)
        push_main(wt)
    print(f"meta: ellietom/episodes/{name} main'de")


def push_video(spec, video, name):
    branch = "et-media/" + name
    with tempfile.TemporaryDirectory() as td:
        run("git", "init", "-q", td, cwd=td)
        shutil.copy2(video, pathlib.Path(td) / spec["files"]["video"])
        run("git", "add", spec["files"]["video"], cwd=td)
        run("git", "-c", "user.name=ellietom-bot", "-c", "user.email=ellietom-bot@users.noreply.github.com",
            "commit", "-q", "-m", f"video: {name}", cwd=td)
        url = run("git", "remote", "get-url", "origin").stdout.strip()
        run("git", "push", "-q", "-f", url, f"HEAD:refs/heads/{branch}", cwd=td)
    print(f"video: {branch} dalında ({video.stat().st_size // 1024 // 1024} MB)")


if __name__ == "__main__":
    main()
