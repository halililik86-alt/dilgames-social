# Ellie & Tom · GitHub yayın hattı

Ellie & Tom kanallarının (Instagram @ellieandtom.english, Facebook "Ellie & Tom English" sayfası, YouTube @ellie.and.tom.english,
TikTok @ellie.tom.english) **yayını** burada, GitHub Actions'ta çalışır (kullanıcı kararı 2026-12-03). DilGames hesabından
bağımsızdır: anahtarlar `ET_` önekli secret'larda, DilGames'in `IG_*`/`YT_*` secret'larına dokunulmaz.

**Üretim** (Renderforest, ElevenLabs, kurgu, kapı, bağımsız ön izleme) değişmedi: bilgisayardaki
`C:\Users\halil\gemini.halil\ellietom-autopilot` klasöründe kalır; o klasör üretimin tek doğru kaynağıdır.

## Akış
```
Üretici A/B (bilgisayar)  → bölüm approved + gate pass → YouTube'u zamanlar
                          → python3 ellietom/push_episode.py <bölüm>   (bulut oturumundan)
                             ellietom/episodes/<bölüm>/{spec,gate,publish}.json + cover.jpg  → main
                             final.mp4                                                       → et-media/<bölüm> dalı
Yayın tetikleyici (Claude, bulut, bilgisayar gerekmez) 19:41 ve 02:41 TR
                          → ellietom-publish.yml (workflow_dispatch)  [yedek: kendi cron'ları]
ellietom-publish.yml      → yayın saatine kadar bekler (A 19:47, B 02:47 TR)
                          → Instagram + Facebook Reels + TikTok gelen kutusu (+ YouTube zamanlanmamışsa)
                          → publish.json'u main'e yazar, her şey başarılıysa et-media/<bölüm> dalını siler
Bilgisayar                → pipeline/sync_github.py publish.json'u ve log satırını geri çeker (metrik/DM için)
```

## Kurallar
- Yayına yalnız `spec.status == approved` **ve** `gate.json.pass == true` olan bölüm girer (`push_episode.py` ve `due.py` ikisi de denetler).
- Aynı bölüm aynı platformda iki kez yayınlanmaz (`publish.json`).
- Kapatma anahtarı: bilgisayardaki `config.json → enabled` (üretici her itişte buraya taşır) ya da doğrudan `ellietom/config.json → enabled`.
- `ellietom/config.json → publisher`: `github` iken GitHub yayınlar ve bilgisayardaki `publish_et.py` ig/fb/tt yayınını reddeder; `local` iken GitHub yayın yapmaz.
- Depo herkese açık: iş akışı çıktısına anahtar, hesap kimliği ya da token yazılmaz (`scrub`). Video yalnız yayın saatine kadar geçici dalda durur.
- Takip/beğeni/yorum otomasyonu yok; DM yalnız bilgisayardaki yorum→DM hunisinin işi.

## Secret'lar (Settings → Secrets and variables → Actions)
`ET_IG_ACCESS_TOKEN`, `ET_IG_USER_ID`, `ET_FB_PAGE_ID`, `ET_YT_CLIENT_ID`, `ET_YT_CLIENT_SECRET`, `ET_YT_REFRESH_TOKEN`,
`ET_TIKTOK_CLIENT_KEY`, `ET_TIKTOK_CLIENT_SECRET`, `ET_TIKTOK_REFRESH_TOKEN` — değerleri bilgisayardaki ellietom `.env`'deki aynı adlı
(öneksiz) anahtarlardır. Test: Actions → "Ellie & Tom yayını" → Run workflow → mode `check`.

## Elle
- Belirli bölümü hemen yayınla: Run workflow → mode `episode`, episode `<klasör adı>`.
- Deneme: `dry_run` işaretli.
