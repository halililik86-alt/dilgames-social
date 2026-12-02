# Otopilot Üretici — günde 1 reel, insan onayı olmadan yayın

Kullanıcı 29 Kasım 2026'da tam otomasyon istedi: üret, kalite kapısından geçir, **onaya sunmadan** yayına al.
Güvence artık insan değil; şu üç katman:
1. Bağımsız **denetçi** ajanın ön izlemesi (adım 9, `agents/otopilot-denetci.md`, üreticiden farklı model),
2. `scripts/autopilot_gate.py` otomatik kalite kapısı (adım 10),
3. Kapatma anahtarı: `content/autopilot/config.json` → `"enabled": false`.

Herhangi bir katman kalırsa o gün **yayın yok**. Spec `status: planned` kalır, sebep loga yazılır, kullanıcıya bildirilir. Kaliteyi zorlamak için kuralları gevşetme.

## 0. Başlangıç (her çalışmada, sırayla)
1. Depoyu güncelle (`git fetch && git reset --hard origin/main`).
2. Şu dosyaları oku: `CLAUDE.md`, `content/autopilot/config.json`, `content/autopilot/lessons.md` (eleştirmenin dersleri, **hepsini uygula**), en yeni `reports/analysis-*.md`, son 7 günün `content/autopilot/log/*.md` kayıtları.
3. `enabled` false ise dur ve "otopilot kapalı" diye bildir.
4. Bugün için `content/reels/` altında `autopilot` işaretli bir spec zaten varsa (yayınlanmış ya da onaylı) ikinci üretimi yapma. Günde 1 üretim.
5. **Güncel skill'leri yükle.** Skill listesine bak ve isimleri değişmiş olsa bile karşılıklarını `Skill` aracıyla yükle:
   - `social-media-skills:short-form-video-script` (ya da `reels-script`)
   - `hook-writer`
   - `instagram-seo`
   - `instagram-reels-publishing`
   - `ai-voiceover`
   - `thumbnail-design`

   Listede yeni bir ilgili skill varsa onu da kullan. Hangi skill'leri yüklediğini loga yaz.

## 1. Format ve konu seçimi
- Haftalık sıra `config.series.rotation` içinde (gün → seri). Eleştirmen dersleri sırayı değiştirebilir; ders daha yeniyse o geçerli.
- Kurallar (analiz 2026-11-29):
  - Tek bölümde biten mizah. Diziye bağlı bölüm yok.
  - İlk 1 saniyede komik sonuç ya da yanlış çeviri, büyük yazıyla ("X İSTEDİ. Y GELDİ!").
  - Konuda yemek ve sipariş öncelikli.
  - Sözlük sorusu, gizem kancası ve "kurabilir misin?" kancası yok.
- Son 30 günde işlenmiş kelime, kalıp ve deyimi tekrarlama. `content/reels/*.json` içinde `seo.phrase`, `beats[].word`, `card` alanlarına bak.
- **Ses ve karakter kuralları (kullanıcı kararı 2026-12-02; denetçi K1–K3, kapı bunları ölçer):**
  - Replikler üst üste binmez. Bir replik bittikten sonra bir sonrakine en az `config.gates.min_line_gap` (0,6 sn) nefes payı kalır.
  - Konuşma hızı yavaşlatılmaz (ElevenLabs `speed` düşürülmez). Gerekirse video uzar; kapı üst sınırı `config.gates.max_sec`.
  - Sabit `dur` verilen bir beat'te, içindeki repliğin sesi bitmeden sonraki beat'in repliği başlamaz. Kısa görsel kesme (L16) için ses beat'ler arasında sürebilir, ama bir sonraki replik ancak o ses bitip boşluk dolunca girer.
  - Ekranda yüzü görünen karakter varken duyulan her replik o karakterin kendi sesidir (`config.characters.*.voice`) ve dudak senkronludur. Anlatıcı (Ayça, Alice, George) yalnızca karakter yüzü görünmeyen karelerde konuşur: kart, `blur: true` arka plan, nesne yakın planı.
  - Ekranda görünen her ana karakter kendi sesiyle en az bir replik söyler.
  - Her beat/sahneye `on_screen: ["Ellie", …]` yaz (yüzü görünenler; yoksa `[]`). Kapı bu alanla kontrol eder.
  - Anlatımlı serilerde (harf, duel2) karakterler kendi repliklerini söyler. Türkçe deyim ya da yanlış sipariş repliği Türk karakterde (Kerem, Anne), İngilizce karşılık Ellie ya da Tom'da olur. Anlatıcı kartları ve geçişleri seslendirir.
- Her seri için yapı:
  - **harf** (Bir Harfin Hikâyesi, `scripts/build_harf_reel.py`): 15–22 sn. Anlatıcı Ayça, İngilizce Alice. Şablon: `content/reels/harf-004-soap-soup.json`. Karakterli sahnelerde dudak senkronu gerekmez, anlatım üstten akar.
  - **duel2** (Deyim Düellosu 2. sezon, `scripts/build_harf_reel.py`): 15–22 sn. Şablon: en iyi duel2 spec'i.
  - **ellietom** (Ellie & Tom, `scripts/build_ifade_reel.py`): 9–14 sn, 2–3 sahne + bitiş kartı. Ellie kalıbı söyler, Tom harfiyen anlar (ya da tersi). Konuşmalı sahneler **web dudak senkronu** ile (adım 4). Şablon: en iyi et-* spec'i (et-002, et-006, et-001).
- Karakterler ve sesler `config.characters` içinde, konuk kuralları `config.guests` içinde. Bölümde en çok 1 konuk olur; ana karakterler korunur.

## 2. Senaryo ve spec
- Yeni spec dosya adı: `content/reels/ap-<YYYY-AA-GG>-<seri>-<kısa-ad>.json`.
- Spec'e şu alanları yaz:
  - `type`: seri.
  - `publish_at`: `<bugün>T<config.slot>:00+03:00`.
  - `status`: `"planned"`.
  - `autopilot`: `{"date": "...", "skills": [...], "lessons_applied": ["L3", ...]}`.
- Bitiş kartında (son 1,5 sn) şunlar olsun: "📩 Bilmeyen arkadaşına gönder" ve "Yarın 18:47" + yarının konusu (biliniyorsa).
- Repliği kısa tut: sahne başına en çok 8–10 kelime. İngilizce satırın altında Türkçe altyazı olsun.
- Kurgudan sonra betik `out/<id>.timeline.json` yazar ve çakışma varsa `UYARI: replik çakışması` basar. Uyarı varsa beat sürelerini ya da gecikmeleri düzelt; denetçiye çakışmalı kurgu gönderme.

## 3. Seslendirme (ElevenLabs v4)
- İstek dosyası: `tts/requests/<id>.json`. Alanlar:
  - `model: ["eleven_v4","eleven_v3"]`, `timestamps: true`
  - Aynı konuşmacının cümleleri tek parça olsun, duygu etiketleriyle (`[surprised]`, `[pause]`…).
  - `sfx` + `music` (müzik ElevenLabs'ten, sözsüz).
- Dalı `tts/<id>` olarak it. `tts.yml` bitince sesleri o daldan al: `git fetch origin tts/<id>`, ardından `git checkout origin/tts/<id> -- tts/audio/<id>`.
- Bekleme: Actions çalışmasını 15 sn aralıkla izle, en çok 10 dk. Hata olursa logdaki satırı kaydet, o gün yayın yok.

## 4. Görüntü (Renderforest)
**Sahne başlangıç karesi:** Önce her sahne için karakter + mekân görseli gerekir. MCP `generate_image` ile üret. `config.characters.*.image` referans olarak verilir; stil Pixar tarzı 3B, sıcak ışık, 9:16. Önce maliyet tahmini al. Günlük kredi tavanı `config.renderforest.max_credits_per_day`. Üretilen görseli `media/ap/<id>/<sahne>.jpg` olarak indir ve site deposunda `lipsync/<id>/` altına koy (herkese açık adres gerekir).

**Konuşmalı sahne → web dudak senkronu** (bütün serilerde; harf ve duel2 dahil, karakter ekranda konuşuyorsa) (bilgisayar açıksa; `mcp__remote-devices__Claude_Browser__*`):
1. `https://www.renderforest.com/home/v-editor/new?selectedTab=aiVideo` adresini aç.
2. Model: **Renderforest Fast** (0 kredi). En-boy oranı: **9:16**.
3. İstem: sahne, karakter hareketi ve duygu. Ekranda yazı olmasın ("no on-screen text").
4. References → **Start/End frame** → Start frame. Dosya seçicisini açmadan önce şu yakalayıcıyı kur (javascript_tool):
   ```js
   window.__fileInputs=[]; if(!window.__origClick){window.__origClick=HTMLInputElement.prototype.click;
   HTMLInputElement.prototype.click=function(){ if(this.type==='file'){window.__fileInputs.push(this);return;} return window.__origClick.call(this);};} 'ok'
   ```
   Sonra Start frame → **Upload**'a tıkla ve dosyayı aktar:
   ```js
   const inp=window.__fileInputs.at(-1); const f=new File([await (await fetch('<HERKESE_AÇIK_GÖRSEL_URL>')).blob()],'kare.jpg',{type:'image/jpeg'});
   const dt=new DataTransfer(); dt.items.add(f); inp.files=dt.files; inp.dispatchEvent(new Event('change',{bubbles:true})); inp.files.length
   ```
5. **Lip sync** anahtarını aç. Anahtar, başlangıç karesi gelince etkinleşir. Arayüz `v-editor-element` shadow root'unda:
   ```js
   document.querySelector('v-editor-element').shadowRoot.querySelector('[data-testid=lip-sync-toggle-slot] [role=switch]')
   ```
   Durumu `aria-checked` / `aria-disabled` ile doğrula.
6. **Upload voice** → "Upload your audio file" → **Upload** (yakalayıcıyı tekrar kur). ElevenLabs mp3'ünü aynı yöntemle aktar. Sesin site deposunda `lipsync/<id>/<satır>.mp3` olarak herkese açık olması gerekir.
7. **Generate** butonunda "0" yazdığını doğrula, sonra tıkla. Klip süresi sesin süresi kadar olur.
8. Bitince klibi MCP `list_videos(kind:"short", includeProcessing:true)` ile bul: en yeni ve başlığı istemle eşleşen klip. `mediaUrl`'ü curl ile `media/ap/<id>/<sahne>.mp4` olarak indir.
9. Doğrulama:
   - Ses, ElevenLabs dosyasıyla korelasyon testi ile aynı olmalı (≥ 0,95).
   - Ağız bölgesinden 8 fps kare paftası çıkar ve Read ile bak: dudaklar konuşmayla hareket etmeli.
10. Kurguda klibin sesi ElevenLabs kaydının aynısıdır ve t=0'da başlar. Sahnede `start: 0` ve `say: [["<satır id>", 0]]` kullan; `"auto"` hizalaması gerekmez.

**Deneme üretiminden (2026-11-29) pratik notlar:**
- Karakter görseli için referans `config.characters.<ad>.image` ve `look` alanıdır (`ap-ellie.jpg`, `ap-tom.jpg`). Eski `tom.jpg` dizideki Tom değildir; kullanma.
- Aynı başlangıç karesi birden çok sahnede kullanılabilir (ör. Ellie iki sahnede). Oyunculuğu istem değiştirir.
- Yükleme menüsü (Upload / My Files) aşağıdan kayarak açılır. "Upload"a tıklamadan önce 2 sn bekle; `noinput` dönerse tıklamayı tekrarla.
- Yeni sahne için aynı sekmede `…/v-editor/new?selectedTab=aiVideo` adresine yeniden git. En-boy oranı her seferinde 16:9'a döner, 9:16'yı yeniden seç.
- 3 sahne ≈ 10 dk içinde biter; klipler 3 sn olur (ses ≤ 3 sn ise). Ses 3 sn'yi biraz aşarsa kurguda ses karta taşar, sorun değil.
- Spec'e `"lufs": -15` yaz (en iyi ET bölümü -15,7 LUFS). Kurgu betiği bu hedefe normalleştirir.
- Bölüm numarası: serinin yayınlanmış ya da duraklatılmış en büyük numarasının bir fazlası.

**Konuşmasız sahne:** MCP `generate_video` (forest-1.0, 0 kredi), başlangıç karesi referanslı.

**Yedek:** Tarayıcıya erişilemiyorsa (bilgisayar kapalı ya da masaüstü uygulaması kapalı) konuşmalı sahneleri MCP forest-1.0 ile üret: replik istemde yazılır ve `say: [id,"auto"]` hizalaması kullanılır. Bunu loga "yedek yol" diye yaz. Eleştirmen dudak uyumunu ayrıca puanlar.

## 5. Kurgu
```
python3 scripts/build_<…>.py <spec> out/<id>.mp4
python3 scripts/build_<…>.py <spec> out/<id>-nomusic.mp4 --nomusic   # sessizlik ölçümü için
```
Videoyu `media/ap/<id>.mp4` olarak kopyala, spec'e `video` alanını yaz.

## 6. Kapak
`python3 scripts/cover.py <spec> media/covers/<id>.jpg` ile üret. Kapağı **Read ile gör**:
- Kanca yazısı ilk kareyle aynı olmalı.
- Yüz yazının altında kalmamalı.
- Yazılar 3:4 alanında olmalı.

Uygunsa spec'e `autopilot.cover_checked: true` yaz. Uygun değilse `cover_t` / `cover_y` ile yeniden üret.

## 7. Metinler (SEO/GEO)
`python3 scripts/seo.py <spec>` çalıştır. Elle başlık yazma. Hashtag ≤ 5. İlk satırda ana anahtar kelime olsun ("X ne demek?" / "X İngilizce nasıl söylenir?").

## 8. Yayın adresleri
- Video ve kapağı site deposuna koy: `halililik86-alt.github.io` → `reels/<id>.mp4`, `covers/<id>.jpg`.
- Spec'e `video_url` ve `cover_url` alanlarını yaz.
- İki adres de 200 dönene kadar bekle.

## 9. Bağımsız denetçi ön izlemesi (ZORUNLU)
Önce kapıyı çalıştır (adım 10'daki komut). Kapı kaldıysa denetçiye gitmeden düzelt.

Sonra **`agents/otopilot-denetci.md`** dosyasındaki tanıma göre denetçiyi başlat:
- `Agent`, `general-purpose`, **`model: "fable"`** (yoksa `sonnet`; üreticinin modeli kullanılmaz).
- Denetçi üretimi görmemiş olmalı.
- Vereceklerin o dosyada listeli: ses raporu (`scripts/qa_audio_report.py`), kapı çıktısı, 2 fps tam pafta, her replik için 8 fps ağız paftası, 0–3 sn paftası, kapak, ölçümler.

Karara göre:
- `yayınla-düzeltmeyle`: yalnızca metin, kapak ya da yazı konumu düzeltilir.
- Ses ya da zamanlama değişecekse yeniden kurgu yapılır ve **yeni** bir denetçi ajanına tekrar sunulur.
- `yayınlama`: düzeltilip yeni denetçiye sunulabilir. Gün içinde düzelmezse o gün yayın yok.

Kararı spec'e `autopilot.critic_verdict` + `autopilot.critic_notes` olarak yaz (alan adları kapı için aynı kalır). `autopilot.critic_model` alanına denetçinin modelini yaz.

## 10. Kalite kapısı ve yayına alma
```
python3 scripts/autopilot_gate.py <spec> media/ap/<id>.mp4 out/<id>-nomusic.mp4
```
- **Geçerse:** spec'te `status: "approved"` yap. Spec ve medyayı **doğrudan main'e** it (otopilot istisnası; CLAUDE.md'de tanımlı). `publish.yml` slot saatinde yayınlar; 18:47'deki yayın tetikleyicisi de onu başlatır.
- **Kalırsa:** `status: "planned"` bırak, kapı raporunu loga yaz ve kullanıcıya bildir.

## 11. Log ve bildirim
`content/autopilot/log/<YYYY-AA-GG>.md` dosyasına yaz:
- Seri, konu, kanca
- Yüklenen skill'ler
- Uygulanan dersler (L-numaraları)
- Kredi harcaması
- Dudak senkronu yolu (web / yedek)
- Eleştirmen puanları ve kararı
- Kapı sonucu
- Sorunlar

Bu dosyayı main'e it. Kullanıcıya 3–5 satırlık Türkçe özet gönder: ne üretildi, saat kaçta yayınlanacak, kapı/eleştirmen sonucu.

## Yasaklar
- Secret okuma/yazma yok. Instagram'a ya da Meta'ya doğrudan bağlanma yok; yayın yalnızca `publish.yml` ile olur.
- Takip, beğeni, yorum ya da DM otomasyonu yok.
- Gerçek kişi, ünlü, marka karakteri ya da başkasının telifli müziği yok.
- Günlük kredi tavanını aşma. Aşacaksan daha ucuz yolu seç ya da o gün yayın yapma.
