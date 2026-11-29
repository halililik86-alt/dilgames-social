#!/usr/bin/env python3
"""Otopilot kalite kapısı: insan onayı olmadan yayına girecek her reel bu kontrollerden geçmek ZORUNDA.
Bir kontrol bile kalırsa spec yayına alınmaz (status: planned kalır) ve sebep loga yazılır.

  python3 scripts/autopilot_gate.py <spec.json> <video.mp4> [<video_muziksiz.mp4>] [--offline]

Çıkış kodu 0 = geçti, 1 = kaldı. stdout'a JSON rapor yazar.
--offline: herkese açık adres (cover_url/video_url) kontrolünü atlar (yerel deneme için).
"""
import json, os, re, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, 'content/autopilot/config.json'), encoding='utf-8'))
G = CFG['gates']


def probe(path):
    j = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries',
                   'format=duration:stream=codec_type,width,height,r_frame_rate', '-of', 'json', path]))
    v = next((s for s in j['streams'] if s['codec_type'] == 'video'), {})
    a = any(s['codec_type'] == 'audio' for s in j['streams'])
    num, den = (v.get('r_frame_rate') or '0/1').split('/')
    return float(j['format']['duration']), v.get('width'), v.get('height'), float(num) / max(1, float(den)), a


def silences(path, db, dur):
    err = subprocess.run(['ffmpeg', '-hide_banner', '-i', path, '-af', f'silencedetect=noise={db}dB:d={dur}', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    return [float(x) for x in re.findall(r'silence_duration: ([\d.]+)', err)]


def loudness(path):
    err = subprocess.run(['ffmpeg', '-hide_banner', '-i', path, '-af', 'ebur128', '-f', 'null', '-'], capture_output=True, text=True).stderr
    m = re.findall(r'I:\s+(-?[\d.]+) LUFS', err)
    return float(m[-1]) if m else None


def reachable(url):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    offline = '--offline' in sys.argv
    spec_p, video = args[0], args[1]
    dry = args[2] if len(args) > 2 else None
    s = json.load(open(spec_p, encoding='utf-8'))
    checks = []
    ok = lambda name, cond, info='': checks.append({'kontrol': name, 'gecti': bool(cond), 'bilgi': info})

    d, w, h, fps, has_a = probe(video)
    ok('9:16, en az 720x1280', h and w and abs(w / h - 9 / 16) < 0.01 and h >= 1280, f'{w}x{h}')
    ok('süre', G['min_sec'] <= d <= G['max_sec'], f'{d:.1f} sn ({G["min_sec"]}-{G["max_sec"]})')
    ok('kare hızı', fps >= 24, f'{fps:.1f}')
    ok('ses var', has_a)
    lu = loudness(video)
    ok('ses yüksekliği', lu is not None and G['lufs_min'] <= lu <= G['lufs_max'], f'{lu} LUFS')
    if dry:
        sl = silences(dry, G['silence_db'], G['max_silence_sec'])
        ok(f'müziksiz kopyada {G["max_silence_sec"]} sn+ sessizlik yok', not sl, f'{sl}')
    else:
        ok('müziksiz kopya verildi', False, 'sessizlik ölçümü için müziksiz kopya şart')

    cap = s.get('caption') or ''
    first = cap.split('\n')[0] if cap else ''
    ok('açıklama var, ilk satır anahtar kelimeli', bool(first) and len(first) <= 125, first[:80])
    tags = s.get('hashtags') or re.findall(r'#\w+', cap)
    ok('hashtag ≤ 5', len(tags) <= 5, f'{len(tags)}')
    ok('YouTube başlığı ≤ 95', 0 < len(s.get('yt_title') or '') <= 95, s.get('yt_title', '')[:60])
    low = (cap + ' ' + (s.get('yt_title') or '')).lower()
    bad = [b for b in G['banned_words'] if b.lower() in low]
    ok('yasaklı kelime yok', not bad, f'{bad}')
    cov = os.path.join(ROOT, s.get('cover') or '')
    ok('kapak dosyası', bool(s.get('cover')) and os.path.exists(cov))
    if s.get('cover') and os.path.exists(cov):
        cw, ch = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', cov]).decode().strip().split(',')[:2]
        ok('kapak 1080x1920', (int(cw), int(ch)) == (1080, 1920), f'{cw}x{ch}')
    ok('kapak gözden geçirildi', s.get('autopilot', {}).get('cover_checked') is True, 'üretici kapağı Read ile görüp cover_checked: true yazmalı')
    ok('eleştirmen (bağımsız ajan) onayı', s.get('autopilot', {}).get('critic_verdict') in ('yayınla', 'yayınla-düzeltmeyle'),
       s.get('autopilot', {}).get('critic_verdict'))
    if not offline:
        ok('video_url herkese açık', reachable(s.get('video_url', '')), s.get('video_url'))
        ok('cover_url herkese açık', reachable(s.get('cover_url', '')), s.get('cover_url'))
    res = {'spec': s['id'], 'gecti': all(c['gecti'] for c in checks), 'kontroller': checks}
    print(json.dumps(res, ensure_ascii=False, indent=1))
    sys.exit(0 if res['gecti'] else 1)


if __name__ == '__main__':
    main()
