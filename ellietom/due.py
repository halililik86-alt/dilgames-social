#!/usr/bin/env python3
"""Saati gelen Ellie & Tom bölümünü yayınlar (GitHub Actions'tan çağrılır).

  python3 ellietom/due.py                 # saatine göre A ya da B; erken ise yayın saatine kadar bekler
  python3 ellietom/due.py --slot B        # yalnız B hattı
  python3 ellietom/due.py --episode 2026-12-03-q002-lose-the-bus --now   # elle: saat beklemeden (kapı kuralları yine geçerli)
  python3 ellietom/due.py ... --dry-run   # hiçbir şey yayınlamaz

Bölüm = ellietom/episodes/<İstanbul tarihi>-ep* (A, 19:47) ya da -q* (B, 02:47).
Video depoda değil, bölüme özel geçici dalda durur: et-media/<bölüm> (içinde final.mp4).
Bütün platformlar başarılı olunca dal silinir; hata varsa kalır ki yeniden denenebilsin.

Çıkış kodu: 0 = yapılacak iş yok ya da başarılı, 1 = bir platformda hata, 2 = bölüm hazır değil (onay/kapı/video yok).
"""
import argparse, datetime as dt, json, os, pathlib, subprocess, sys, time
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent
REPO = ROOT.parent
CFG = json.load(open(ROOT / "config.json", encoding="utf-8"))
TZ = ZoneInfo(CFG.get("timezone", "Europe/Istanbul"))
DONE = ("published", "scheduled", "sent_to_inbox", "direct_posted")


def summary(line):
    print(line)
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write(line + "\n")


def target(slot, now_tr):
    hh, mm = map(int, CFG["slots"][slot]["time"].split(":"))
    return now_tr.replace(hour=hh, minute=mm, second=0, microsecond=0)


def pick_slot(now_tr):
    w = CFG["window"]
    for s in CFG["slots"]:
        t = target(s, now_tr)
        if t - dt.timedelta(minutes=w["early_min"]) <= now_tr <= t + dt.timedelta(minutes=w["late_min"]):
            return s, t
    return None, None


def find_episode(slot, day):
    pat = day + CFG["slots"][slot]["folder_glob"].lstrip("*")
    hits = sorted(p for p in (ROOT / "episodes").glob(pat) if p.is_dir())
    return hits[-1] if hits else None


def git(*a, check=True):
    return subprocess.run(["git", "-C", str(REPO), *a], check=check, capture_output=True, text=True)


def fetch_video(ep):
    spec = json.load(open(ep / "spec.json", encoding="utf-8"))
    name = spec["files"]["video"]
    dest = ep / name
    if dest.exists() and dest.stat().st_size > 0:
        return True
    branch = "et-media/" + ep.name
    r = git("fetch", "--depth=1", "origin", f"{branch}:refs/remotes/origin/{branch}", check=False)
    if r.returncode != 0:
        summary(f"- video dalı yok: `{branch}`")
        return False
    with open(dest, "wb") as f:
        subprocess.run(["git", "-C", str(REPO), "show", f"origin/{branch}:{name}"], check=True, stdout=f)
    return dest.stat().st_size > 0


def all_done(ep, platforms):
    pf = ep / "publish.json"
    pub = json.load(open(pf, encoding="utf-8")) if pf.exists() else {}
    keys = {"ig": "instagram", "tt": "tiktok", "yt": "youtube", "fb": "facebook"}
    return all(pub.get(keys[p], {}).get("status") in DONE for p in platforms)


def cleanup(keep_days=2):
    """Yayını bitmiş ya da tarihi geçmiş bölümlerin video dallarını siler (depo büyümesin)."""
    r = git("ls-remote", "--heads", "origin", "et-media/*", check=False)
    today = dt.datetime.now(TZ).date()
    for line in r.stdout.splitlines():
        ref = line.split("\t")[-1]
        name = ref.split("et-media/", 1)[-1]
        ep = ROOT / "episodes" / name
        try:
            old = (today - dt.date.fromisoformat(name[:10])).days > keep_days
        except ValueError:
            old = False
        if old or (ep.is_dir() and all_done(ep, ["ig", "fb", "tt"])):
            d = git("push", "origin", "--delete", ref.replace("refs/heads/", ""), check=False)
            summary(f"- eski video dalı silindi: {name}" if d.returncode == 0 else f"- dal silinemedi: {name}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--slot", choices=["A", "B", "auto"], default="auto")
    ap.add_argument("--episode", default="")
    ap.add_argument("--now", action="store_true", help="saat bekleme/pencere denetimi yok (elle tetikleme)")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--cleanup", action="store_true", help="yalnız eski video dallarını temizle")
    a = ap.parse_args()
    if a.cleanup:
        cleanup(); return 0

    if CFG.get("publisher") != "github" and not a.dry_run:
        summary("Ellie & Tom yayını henüz bilgisayarda (config.publisher != github) — GitHub yayın yapmadı.")
        return 0
    if not CFG.get("enabled", False) and not a.dry_run:
        summary("Ellie & Tom otopilot kapalı (enabled=false).")
        return 0

    now_tr = dt.datetime.now(TZ)
    if a.episode:
        ep = ROOT / "episodes" / a.episode
        slot = "B" if "-q" in a.episode else "A"
        t = target(slot, now_tr)
        if not ep.is_dir():
            summary(f"Bölüm depoda yok: {a.episode}"); return 2
    else:
        if a.slot == "auto":
            slot, t = pick_slot(now_tr)
            if not slot:
                summary(f"{now_tr:%H:%M} TR: yayın penceresinde hat yok."); return 0
        else:
            slot, t = a.slot, target(a.slot, now_tr)
            w = CFG["window"]
            if not a.now and not (t - dt.timedelta(minutes=w["early_min"]) <= now_tr <= t + dt.timedelta(minutes=w["late_min"])):
                summary(f"{now_tr:%H:%M} TR: {slot} hattının yayın penceresi dışında ({t:%H:%M})."); return 0
        ep = find_episode(slot, now_tr.strftime("%Y-%m-%d"))
        if not ep:
            summary(f"{slot} hattı: bugünün ({now_tr:%Y-%m-%d}) bölümü depoda yok — yayın yok."); return 2

    summary(f"### Ellie & Tom {slot} · `{ep.name}`")
    spec = json.load(open(ep / "spec.json", encoding="utf-8"))
    gate = json.load(open(ep / "gate.json", encoding="utf-8")) if (ep / "gate.json").exists() else {}
    if spec.get("status") != "approved" or gate.get("pass") is not True:
        summary(f"- YAYIN YOK: status={spec.get('status')} gate.pass={gate.get('pass')}"); return 2

    pub = json.load(open(ep / "publish.json", encoding="utf-8")) if (ep / "publish.json").exists() else {}
    plats = ["ig", "tt"]
    if pub.get("youtube", {}).get("status") not in ("scheduled", "published"):
        plats.append("yt")
    if all_done(ep, plats + ["fb"]) and not a.dry_run:
        summary("- zaten yayınlanmış, yapılacak iş yok."); return 0

    if not fetch_video(ep):
        summary("- video bulunamadı — yayın yok."); return 2

    if not a.now and not a.dry_run:
        wait = (t - dt.datetime.now(TZ)).total_seconds()
        if wait > 0:
            summary(f"- {t:%H:%M} TR bekleniyor ({int(wait)} sn)")
            time.sleep(wait)

    sys.path.insert(0, str(ROOT))
    import publish_et
    errors = publish_et.publish(ep, plats, a.dry_run)
    if a.dry_run:
        summary("- deneme (dry-run) bitti, hiçbir şey yayınlanmadı."); return 0

    pub = json.load(open(ep / "publish.json", encoding="utf-8"))
    for k in ("instagram", "facebook", "youtube", "tiktok"):
        r = pub.get(k)
        if r:
            link = r.get("permalink") or r.get("url") or r.get("status")
            summary(f"- {k}: {r.get('status')} {link if link != r.get('status') else ''}".rstrip())
    if not errors and all_done(ep, ["ig", "fb", "tt"]):
        r = git("push", "origin", "--delete", "et-media/" + ep.name, check=False)
        summary("- video dalı silindi" if r.returncode == 0 else "- video dalı silinemedi (sorun değil)")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
