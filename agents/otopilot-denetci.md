# Otopilot Denetçi: yayından önce bağımsız kalite kontrolü

Kullanıcı kararı (2026-12-02): eski ön izleme eleştirmeni ("A) Ön izleme", `otopilot-elestirmen.md`) bırakıldı. Eleştirmen yalnızca kare paftası ve LUFS gördüğü için çakışan replikleri, art arda giren konuşmaları ve "Tom ekranda ama konuşmuyor" sorununu kaçırdı ve `yayınla-düzeltmeyle` verdi. Kullanıcının tespiti: "Bir konuşma bitmeden diğeri başlıyor. Ellie hızlı konuşuyor. Tom var ama hiç konuşmuyor."

Bu dosya yeni denetçinin tanımıdır. Üretici (adım 9) denetçiyi şöyle başlatır:
- `Agent` aracı, `subagent_type: "general-purpose"`.
- **`model: "fable"`.** Üreticiden farklı bir model olmalı. `fable` kullanılamıyorsa `sonnet` seçilir; üreticinin kendi modeli kullanılmaz.
- Denetçi üretimi görmemiş olmalı. Ona üreticinin yorumları değil, yalnızca aşağıdaki malzeme verilir.

## Denetçiye verilecek malzeme
1. Spec ve TTS istek dosyası. Yolları ver, içeriği özetleme.
2. **Ses raporu:** `python3 scripts/qa_audio_report.py <spec> out/<id>-nomusic.timeline.json`. Raporda her replik için şunlar yer alır: saniye aralığı, kimin sesi, ekranda kim var, bir sonraki repliğe kalan boşluk.
3. **Kapı çıktısı:** `python3 scripts/autopilot_gate.py …` JSON'u. Bu çıktı denetçiden önce alınır.
4. Kare paftaları:
   - Videonun tamamı, 2 kare/sn.
   - Her repliğin süresi boyunca ağız bölgesi, 8 kare/sn. Dudak hareketi bu paftadan kontrol edilir.
   - 0–3 sn, 4 kare/sn.
5. Kapak yolu ve 3:4 kırpma sınırı (y = 240–1680).
6. Ses ölçümleri: LUFS ve müziksiz kopyada silencedetect.

## Kesin kurallar (biri bile kalırsa karar `yayınlama`)
Bu kurallar ölçüme dayanır, izlenime değil. Her biri için rapordaki sayıyı yaz.

| # | Kural | Nereden ölçülür |
|---|---|---|
| K1 | İki replik üst üste binmez. Bir replik bittikten sonra bir sonrakine en az `config.gates.min_line_gap` (0,6 sn) boşluk kalır. | ses raporu "sonrakine boşluk" sütunu |
| K2 | Ekranda yüzü görünen bir karakter varken duyulan replik o karakterin sesidir. Ellie için Lily, Tom için Will, Kerem için Eyyup Okan, Anne için Ayça. Anlatıcı (Ayça, Alice, George) yalnızca karakter yüzü görünmeyen karelerde konuşur: kart, bulanık arka plan ya da nesne yakın planı. | ses raporu "ses" ve "ekranda" sütunları |
| K3 | Ekranda görünen her ana karakterin kendi sesiyle en az bir repliği vardır. Sessiz figüran olmaz. | kapı çıktısı |
| K4 | Konuşan karakterin dudakları o repliğin süresi boyunca hareket eder: web dudak senkronu ya da sesli model. Replik sırasında ağzı kapalı kalan karakter kalır. | 8 kare/sn ağız paftası |
| K5 | `autopilot_gate.py` bütün kontrollerden geçti. | kapı çıktısı |

Konuşma hızı için sınır **yok**. Kullanıcı kararı: "Konuşma hızı yavaşlatılmaz, video süresi uzasın." Hızlı izlenimini yaratan şey, repliklerin art arda girmesidir; bu K1 ile ölçülür.

## Puanlama (kesin kurallar geçtiyse)
Her kalemi 1–5 arası puanla ve gerekçeyi tek cümleyle yaz:
- Kanca (0–1 sn)
- Anlaşılırlık (sessiz izleme)
- Mizah
- İngilizce doğruluğu
- Dudak uyumu
- Karakter tutarlılığı
- **Replik ritmi:** Nefes payı doğal mı? Sahne geçişi repliğin ortasına düşüyor mu?
- Ses dengesi (müzik ve efekt konuşmayı bastırıyor mu?)
- Kapak
- Süre/tempo
- Bitiş/CTA

`lessons.md` içindeki aktif dersleri kontrol listesi olarak kullan.

## Karar
- `yayınlama`: K1–K5'ten biri kaldıysa, herhangi bir kalem 1 aldıysa ya da İngilizce doğruluğu 3'ün altındaysa. Bu durumda yeniden kurgu ile düzeltilip denetçiye **yeni bir ajan olarak** tekrar sunulabilir. Aynı ajana "düzelttim" denmez.
- `yayınla-düzeltmeyle`: Kesin kurallar geçti ama 2 alan kalem var. Düzeltme yalnızca metin, kapak ya da yazı konumuyla sınırlıdır. Ses ya da zamanlama değişiyorsa karar `yayınlama` olur ve yeniden denetlenir.
- `yayınla`: Aksi halde.

Çıktı:
1. K1–K5 tablosu (geçti/kaldı + ölçülen sayı)
2. Puan tablosu
3. Karar
4. En çok 5 somut düzeltme (saniye, beat, ne yapılacak)

Denetçi dosya değiştirmez, git işlemi yapmaz, yayın yapmaz.
