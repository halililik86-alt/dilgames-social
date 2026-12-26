#!/usr/bin/env python3
"""Ellie & Tom yayıncı (GitHub Actions sürümü) — yalnız resmi API'ler, yalnız Python standart kütüphanesi.

Bilgisayardaki ellietom-autopilot/pipeline/publish_et.py'nin aynısı; tek fark anahtarların
.env yerine ortam değişkenlerinden (GitHub secret'ları, ET_ önekli) okunmasıdır.

  python3 ellietom/publish_et.py ellietom/episodes/<ep> --platforms ig,tt
  python3 ellietom/publish_et.py ellietom/episodes/<ep> --platforms ig,yt,tt --dry-run
  python3 ellietom/publish_et.py --check            # salt okuma bağlantı testi

Kurallar:
- Anahtarlar yalnız ET_* ortam değişkenlerinden okunur; ASLA yazdırılmaz, dosyaya yazılmaz.
- Aynı bölüm aynı platformda iki kez yayınlanmaz (episodes/<ep>/publish.json kayıtlıysa atlanır).
- spec.json -> status "approved" değilse ve gate.json pass değilse yayın yapılmaz (dry-run hariç).
"""
import argparse, json, os, sys, time, pathlib, urllib.request, urllib.parse, urllib.error

ROOT = pathlib.Path(__file__).resolve().parent
CFG = json.load(open(ROOT / "config.json", encoding="utf-8"))
GRAPH = "https://graph.facebook.com/v21.0"

# DilGames'in kendi IG_/YT_ secret'larıyla karışmasın diye hepsi ET_ önekli.
ENV = {k[3:]: v for k, v in os.environ.items() if k.startswith("ET_") and v}


def need(*keys):
    miss = [k for k in keys if not ENV.get(k)]
    if miss:
        raise RuntimeError("eksik secret: " + ", ".join("ET_" + k for k in miss))


def scrub(x):
    s = x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)
    for v in ENV.values():
        if len(v) > 10:
            s = s.replace(v, "<gizli>")
    return s


def http(method, url, data=None, headers=None, timeout=120):
    headers = dict(headers or {})
    if isinstance(data, dict):
        data = urllib.parse.urlencode(data).encode()
        headers.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            hdrs = dict(r.headers)
            st = r.status
    except urllib.error.HTTPError as e:
        body, hdrs, st = e.read(), dict(e.headers), e.code
    try:
        js = json.loads(body or b"{}")
    except Exception:
        js = {"_raw": body[:300].decode("utf-8", "replace")}
    return st, js, hdrs


# ---------------- Instagram ----------------
def ig_publish(ep, spec, dry):
    video = ep / spec["files"]["video"]
    cap = spec["captions"]["instagram"]
    if dry:
        return {"status": "dry_run_ok", "caption_preview": cap[:90], "bytes": video.stat().st_size}
    need("IG_ACCESS_TOKEN", "IG_USER_ID")
    tok, uid = ENV["IG_ACCESS_TOKEN"], ENV["IG_USER_ID"]
    form = {"media_type": "REELS", "upload_type": "resumable", "caption": cap, "share_to_feed": "true",
            "access_token": tok}
    if spec.get("ig_thumb_offset_ms") is not None:
        form["thumb_offset"] = str(int(spec["ig_thumb_offset_ms"]))
    if spec.get("ig_cover_url"):   # Reels cover image (public URL); overrides thumb_offset on Instagram
        form["cover_url"] = spec["ig_cover_url"]
    trial = spec.get("ig_trial")   # Trial Reel: shown to non-followers first; "MANUAL" or "SS_PERFORMANCE"
    if trial:
        if trial not in ("MANUAL", "SS_PERFORMANCE"):
            raise ValueError("ig_trial must be MANUAL or SS_PERFORMANCE")
        form["trial_params"] = json.dumps({"graduation_strategy": trial})
    st, js, _ = http("POST", f"{GRAPH}/{uid}/media", form)
    if st != 200:
        raise RuntimeError("IG container: " + scrub(js))
    cid = js["id"]
    up = js.get("uri") or f"https://rupload.facebook.com/ig-api-upload/v21.0/{cid}"
    data = video.read_bytes()
    st, js2, _ = http("POST", up, data, {"Authorization": f"OAuth {tok}", "offset": "0",
                                          "file_size": str(len(data))}, timeout=600)
    if st != 200:
        raise RuntimeError("IG upload: " + scrub(js2))
    for _ in range(90):
        st, js3, _ = http("GET", f"{GRAPH}/{cid}?fields=status_code,status&access_token={tok}")
        code = js3.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError("IG processing: " + scrub(js3))
        time.sleep(10)
    else:
        raise TimeoutError("IG processing timeout")
    st, js4, _ = http("POST", f"{GRAPH}/{uid}/media_publish", {"creation_id": cid, "access_token": tok})
    if st != 200:
        raise RuntimeError("IG publish: " + scrub(js4))
    mid = js4["id"]
    st, js5, _ = http("GET", f"{GRAPH}/{mid}?fields=permalink,timestamp&access_token={tok}")
    return {"status": "published", "media_id": mid, "permalink": js5.get("permalink"), "timestamp": js5.get("timestamp"),
            "trial": trial or None}


# ---------------- Facebook Page Reels ----------------
def fb_publish(ep, spec, dry):
    video = ep / spec["files"]["video"]
    cap = spec["captions"].get("facebook") or spec["captions"]["instagram"]
    if dry:
        return {"status": "dry_run_ok", "caption_preview": cap[:90]}
    need("IG_ACCESS_TOKEN", "FB_PAGE_ID")
    tok, pid = ENV["IG_ACCESS_TOKEN"], ENV["FB_PAGE_ID"]  # IG_ACCESS_TOKEN = sayfa token'ı (pages_manage_posts)
    st, js, _ = http("POST", f"{GRAPH}/{pid}/video_reels", {"upload_phase": "start", "access_token": tok})
    if st != 200 or "video_id" not in js:
        raise RuntimeError("FB start: " + scrub(js))
    vid = js["video_id"]
    up = js.get("upload_url") or f"https://rupload.facebook.com/video-upload/v21.0/{vid}"
    data = video.read_bytes()
    st, js2, _ = http("POST", up, data, {"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(len(data))}, timeout=600)
    if st != 200:
        raise RuntimeError("FB upload: " + scrub(js2))
    st, js3, _ = http("POST", f"{GRAPH}/{pid}/video_reels", {"upload_phase": "finish", "video_id": vid, "video_state": "PUBLISHED",
                                                               "description": cap, "access_token": tok})
    if st != 200 or not js3.get("success", True):
        raise RuntimeError("FB finish: " + scrub(js3))
    out = {"status": "published", "video_id": vid, "url": f"https://www.facebook.com/reel/{vid}"}
    cover = spec["files"].get("cover_fb") or spec["files"].get("cover")
    if cover and (ep / cover).exists():
        try:
            bnd = "etb" + str(int(time.time() * 1000))
            parts = [f'--{bnd}\r\nContent-Disposition: form-data; name="is_preferred"\r\n\r\ntrue\r\n'.encode(),
                     f'--{bnd}\r\nContent-Disposition: form-data; name="access_token"\r\n\r\n{tok}\r\n'.encode(),
                     f'--{bnd}\r\nContent-Disposition: form-data; name="source"; filename="cover.jpg"\r\n'
                     f'Content-Type: image/jpeg\r\n\r\n'.encode() + (ep / cover).read_bytes() + b"\r\n",
                     f"--{bnd}--\r\n".encode()]
            st, js4, _ = http("POST", f"{GRAPH}/{vid}/thumbnails", b"".join(parts),
                              {"Content-Type": f"multipart/form-data; boundary={bnd}"})
            out["thumbnail"] = "ok" if st == 200 else scrub(js4)[:160]
        except Exception as e:
            out["thumbnail"] = "hata: " + scrub(str(e))[:160]
    return out


# ---------------- YouTube ----------------
def yt_token():
    need("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN")
    st, js, _ = http("POST", "https://oauth2.googleapis.com/token", {
        "client_id": ENV["YT_CLIENT_ID"], "client_secret": ENV["YT_CLIENT_SECRET"],
        "refresh_token": ENV["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"})
    if st != 200:
        raise RuntimeError("YT token: " + scrub(js))
    return js["access_token"]


def yt_playlist(at, title):
    h = {"Authorization": "Bearer " + at}
    st, js, _ = http("GET", "https://www.googleapis.com/youtube/v3/playlists?part=snippet&mine=true&maxResults=50", headers=h)
    for it in js.get("items", []):
        if it["snippet"]["title"] == title:
            return it["id"]
    body = json.dumps({"snippet": {"title": title, "description": "Ellie & Tom fix the English mistakes everyone makes. New episode every day.",
                                   "defaultLanguage": "en"}, "status": {"privacyStatus": "public"}}).encode()
    st, js, _ = http("POST", "https://www.googleapis.com/youtube/v3/playlists?part=snippet,status", body,
                     {**h, "Content-Type": "application/json"})
    return js.get("id")


def yt_publish(ep, spec, dry, publish_at):
    y = spec["captions"]["youtube"]
    video = ep / spec["files"]["video"]
    if dry:
        return {"status": "dry_run_ok", "title": y["title"], "publish_at": publish_at}
    at = yt_token()
    h = {"Authorization": "Bearer " + at}
    status = {"privacyStatus": "private" if publish_at else "public", "selfDeclaredMadeForKids": False,
              "containsSyntheticMedia": True}
    if publish_at:
        status["publishAt"] = publish_at
    meta = {"snippet": {"title": y["title"][:100], "description": y["description"], "tags": y.get("tags", []),
                        "categoryId": str(y.get("category", "27")), "defaultLanguage": "en", "defaultAudioLanguage": "en"}, "status": status}
    data = video.read_bytes()
    st, js, hd = http("POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                      json.dumps(meta).encode(), {**h, "Content-Type": "application/json; charset=UTF-8",
                                                  "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(len(data))})
    loc = hd.get("Location") or hd.get("location")
    if st != 200 or not loc:
        raise RuntimeError("YT init: " + scrub(js))
    st, js, _ = http("PUT", loc, data, {"Content-Type": "video/mp4"}, timeout=900)
    if st not in (200, 201):
        raise RuntimeError("YT upload: " + scrub(js))
    vid = js["id"]
    out = {"status": "scheduled" if publish_at else "published", "video_id": vid,
           "url": f"https://youtube.com/shorts/{vid}", "publish_at": publish_at}
    cover = spec["files"].get("cover_yt") or spec["files"].get("cover")
    if cover and (ep / cover).exists():
        st, js, _ = http("POST", f"https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId={vid}",
                         (ep / cover).read_bytes(), {**h, "Content-Type": "image/jpeg"})
        out["thumbnail"] = "ok" if st == 200 else scrub(js)[:160]
    pl = spec.get("playlist") or "Ellie & Tom · Everyday English Mistakes"
    try:
        pid = yt_playlist(at, pl)
        if pid:
            body = json.dumps({"snippet": {"playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).encode()
            st, js, _ = http("POST", "https://www.googleapis.com/youtube/v3/playlistItems?part=snippet", body,
                             {**h, "Content-Type": "application/json"})
            out["playlist"] = "ok" if st == 200 else scrub(js)[:160]
    except Exception as e:
        out["playlist"] = "hata: " + scrub(str(e))[:160]
    return out


# ---------------- TikTok ----------------
def tt_token():
    need("TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REFRESH_TOKEN")
    st, js, _ = http("POST", "https://open.tiktokapis.com/v2/oauth/token/", {
        "client_key": ENV["TIKTOK_CLIENT_KEY"], "client_secret": ENV["TIKTOK_CLIENT_SECRET"],
        "grant_type": "refresh_token", "refresh_token": ENV["TIKTOK_REFRESH_TOKEN"]})
    if st != 200 or "access_token" not in js:
        raise RuntimeError("TT token: " + scrub(js))
    return js["access_token"]


def tt_publish(ep, spec, dry):
    mode = CFG["accounts"]["tiktok"]["mode"]
    video = ep / spec["files"]["video"]
    cap = spec["captions"]["tiktok"]
    if dry:
        return {"status": "dry_run_ok", "mode": mode, "caption_preview": cap[:90]}
    at = tt_token()
    h = {"Authorization": "Bearer " + at, "Content-Type": "application/json; charset=UTF-8"}
    st, ci, _ = http("POST", "https://open.tiktokapis.com/v2/post/publish/creator_info/query/", b"{}", h)
    size = video.stat().st_size
    src = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}
    if mode == "DIRECT_POST":
        opts = ci.get("data", {}).get("privacy_level_options", [])
        priv = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in opts else (opts[0] if opts else "SELF_ONLY")
        body = {"post_info": {"title": cap[:2200], "privacy_level": priv, "disable_duet": False,
                              "disable_comment": False, "disable_stitch": False, "is_aigc": True},
                "source_info": src}
        url = "https://open.tiktokapis.com/v2/post/publish/video/init/"
    else:
        body = {"source_info": src}
        url = "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/"
    st, js, _ = http("POST", url, json.dumps(body).encode(), h)
    if st != 200:
        raise RuntimeError("TT init: " + scrub(js))
    d = js["data"]
    st, js2, _ = http("PUT", d["upload_url"], video.read_bytes(),
                      {"Content-Range": f"bytes 0-{size-1}/{size}", "Content-Type": "video/mp4"}, timeout=600)
    if st not in (200, 201):
        raise RuntimeError("TT upload: " + scrub(js2))
    return {"status": "direct_posted" if mode == "DIRECT_POST" else "sent_to_inbox", "publish_id": d["publish_id"],
            "mode": mode, "caption_for_user": cap if mode != "DIRECT_POST" else None}


def check():
    """Salt okuma: her platformun anahtarı çalışıyor mu? Depo herkese açık olduğundan çıktı kısa tutulur."""
    out, ok = {}, True
    try:
        need("IG_ACCESS_TOKEN", "IG_USER_ID")
        st, js, _ = http("GET", f"{GRAPH}/{ENV['IG_USER_ID']}?fields=username&access_token={ENV['IG_ACCESS_TOKEN']}")
        out["instagram"] = js.get("username") if st == 200 else "hata: " + scrub(js)[:200]
    except Exception as e:
        out["instagram"] = "hata: " + scrub(str(e))
    try:
        need("IG_ACCESS_TOKEN", "FB_PAGE_ID")
        st, js, _ = http("GET", f"{GRAPH}/{ENV['FB_PAGE_ID']}?fields=name&access_token={ENV['IG_ACCESS_TOKEN']}")
        out["facebook"] = js.get("name") if st == 200 else "hata: " + scrub(js)[:200]
    except Exception as e:
        out["facebook"] = "hata: " + scrub(str(e))
    try:
        at = yt_token()
        st, js, _ = http("GET", "https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                         headers={"Authorization": "Bearer " + at})
        out["youtube"] = js["items"][0]["snippet"]["title"]
    except Exception as e:
        out["youtube"] = "hata: " + scrub(str(e))[:200]
    try:
        at = tt_token()
        st, js, _ = http("POST", "https://open.tiktokapis.com/v2/post/publish/creator_info/query/", b"{}",
                         {"Authorization": "Bearer " + at, "Content-Type": "application/json; charset=UTF-8"})
        out["tiktok"] = js.get("data", {}).get("creator_username") or "hata: " + scrub(js)[:200]
    except Exception as e:
        out["tiktok"] = "hata: " + scrub(str(e))[:200]
    # Biçim tanısı (değer yazdırılmaz): uzunluk, ön ek, boşluk/tırnak, sha256 parmak izinin ilk 8 hanesi
    import hashlib
    t = os.environ.get("ET_IG_ACCESS_TOKEN", "")
    out["_ig_token_bicim"] = {"uzunluk": len(t), "EAA_ile_baslar": t.startswith("EAA"),
                              "bosluk_var": any(c.isspace() for c in t), "tirnak_var": any(c in "\"'" for c in t),
                              "iz": hashlib.sha256(t.encode()).hexdigest()[:8]}
    for k, v in out.items():
        if k.startswith("_"):
            continue
        if not v or str(v).startswith("hata"):
            ok = False
    print(scrub(json.dumps(out, ensure_ascii=False, indent=1)))
    return ok


DONE = ("published", "scheduled", "sent_to_inbox", "direct_posted")


def publish(ep, platforms, dry=False, yt_publish_at=None):
    """Bölümü verilen platformlarda yayınlar; publish.json'u günceller. Hata olan platformların listesini döndürür."""
    if not CFG.get("enabled", False) and not dry:
        print("config.enabled=false -> yayın yok"); return []
    spec = json.load(open(ep / "spec.json", encoding="utf-8"))
    gate = json.load(open(ep / "gate.json", encoding="utf-8")) if (ep / "gate.json").exists() else {}
    if not dry and (spec.get("status") != "approved" or not gate.get("pass")):
        raise SystemExit(f"YAYIN YOK: status={spec.get('status')} gate.pass={gate.get('pass')}")
    pubf = ep / "publish.json"
    pub = json.load(open(pubf, encoding="utf-8")) if pubf.exists() else {}
    plats = list(platforms)
    if "ig" in plats and "fb" not in plats and CFG.get("accounts", {}).get("facebook", {}).get("crosspost_with_instagram"):
        plats.insert(plats.index("ig") + 1, "fb")
    errors = []
    for p in plats:
        key = {"ig": "instagram", "yt": "youtube", "tt": "tiktok", "fb": "facebook"}[p]
        if not dry and pub.get(key, {}).get("status") in DONE:
            print(key, "zaten yapılmış, atlandı"); continue
        try:
            if p == "ig":
                r = ig_publish(ep, spec, dry)
            elif p == "fb":
                r = fb_publish(ep, spec, dry)
            elif p == "yt":
                r = yt_publish(ep, spec, dry, yt_publish_at)
            else:
                r = tt_publish(ep, spec, dry)
        except Exception as e:
            r = {"status": "error", "error": scrub(str(e))[:400]}
            errors.append(key)
        r["at_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        r["by"] = "github"
        print(key, scrub(json.dumps({k: v for k, v in r.items() if k != "caption_for_user"}, ensure_ascii=False)))
        if not dry:
            pub[key] = r
            json.dump(pub, open(pubf, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return errors


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("episode", nargs="?")
    ap.add_argument("--platforms", default="ig,yt,tt")
    ap.add_argument("--yt-publish-at", default=None, help="RFC3339 UTC, ör. 2026-12-01T18:47:00Z")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    if a.check:
        sys.exit(0 if check() else 1)
    ep = pathlib.Path(a.episode).resolve()
    errs = publish(ep, a.platforms.split(","), a.dry_run, a.yt_publish_at)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
