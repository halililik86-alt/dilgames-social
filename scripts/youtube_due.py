#!/usr/bin/env python3
"""Instagram için onaylanmış (approved/published) ve saati gelmiş reel'leri YouTube Shorts'a da yükler.

Onay aynıdır: yalnızca main'de 'approved' ya da 'published' durumundaki reel'ler yüklenir.
'yt_schedule': true olan onaylı reel, saati gelmeden gizli yüklenir ve YouTube'un kendi zamanlamasıyla publish_at'te açılır.
'yt_publish_at' varsa YouTube saati odur (publish_at o zaman yalnızca Instagram'ındır); zaten yüklenmiş videonun saatini değiştirmez.
'parts_branch': depoya sığmayan uzun film, o dalda <id>.mp4.000, .001... parçaları olarak durur; indirilip birleştirilir ('sha256' ile denetlenir).
'cover_later': true ise kapak yükleme anında değil, video işlendikten sonra (en az 90 dk) sonraki çalışmada kurulur.
Her reel bir kez yüklenir; sonuç spec'e 'youtube' alanı olarak yazılır. Instagram yayınından bağımsızdır.
Kullanım: python3 scripts/youtube_due.py [--dry-run] [--max 1]
"""
import datetime as dt, glob, hashlib, json, os, subprocess, sys, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import yt  # noqa: E402
import playlists  # noqa: E402
from tr import soru_eki  # noqa: E402
from produce import post_text  # noqa: E402

START = os.environ.get('YT_START', '2026-10-21')  # bundan eski reel'ler geriye dönük yüklenmez


def yt_at(s):
    return dt.datetime.fromisoformat(s.get('yt_publish_at') or s['publish_at'])


def title(s):
    t = s.get('type')
    if s.get('yt_title'):
        return s['yt_title']
    if t == 'duel':
        return f"{s['tr']['idiom']} İngilizcede ne demek? | Deyim Düellosu #{s.get('episode', '')}"
    if t == 'ff':
        return f"{s['en_word']} = {s['tr_word']} {soru_eki(s['tr_word'])}? | Yanlış Arkadaşlar #{s.get('episode', '')}"
    if t == 'kaza':
        return f"{s['wrong']} değil! Doğrusu: {s['right']} | Türk İngilizcesi Kazaları #{s.get('episode', '')}"
    if s.get('format') == 'F1':
        lv = s['id'].split('-')[3].upper() if s['id'][:4].isdigit() else ''
        return f"Bu cümleyi kurabilir misin? {lv} İngilizce meydan okuma".strip()
    first = s['caption'].strip().splitlines()[0]
    return first[:90]


def join_parts(s, v):
    """Uzun filmi geçici daldaki parçalardan birleştirir; özet tutmazsa yükleme yapılmaz."""
    git = lambda *a, **k: subprocess.run(['git', *a], cwd=ROOT, check=True, **k)
    git('fetch', '-q', '--depth=1', 'origin', s['parts_branch'])
    names = git('ls-tree', '--name-only', 'FETCH_HEAD', 'film/', capture_output=True, text=True).stdout.split()
    parts = sorted(n for n in names if os.path.basename(n).startswith(s['id'] + '.mp4.'))
    os.makedirs(os.path.dirname(v), exist_ok=True)
    with open(v + '.part', 'wb') as f:
        for n in parts:
            git('cat-file', 'blob', 'FETCH_HEAD:' + n, stdout=f); f.flush()
    h = hashlib.sha256()
    with open(v + '.part', 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    if h.hexdigest() != s['sha256']:
        sys.exit(f"{s['id']}: birleşen dosya asıl dosyayla aynı değil, yüklenmedi.")
    os.replace(v + '.part', v)


def video_path(s):
    if s.get('video') and os.path.exists(os.path.join(ROOT, s['video'])):
        return os.path.join(ROOT, s['video'])
    v = os.path.join(ROOT, 'out', s['id'] + '.mp4')
    if not os.path.exists(v) and s.get('parts_branch'):
        join_parts(s, v)
    if not os.path.exists(v) and s.get('release'):
        os.makedirs(os.path.dirname(v), exist_ok=True)
        subprocess.run(['gh', 'release', 'download', s['release'], '-p', s['id'] + '.mp4', '-D', os.path.dirname(v), '--clobber'], check=True)
    if not os.path.exists(v) and s.get('video_url'):  # yalnızca site deposunda duran video
        os.makedirs(os.path.dirname(v), exist_ok=True)
        urllib.request.urlretrieve(s['video_url'], v + '.part'); os.replace(v + '.part', v)
    return v


def thumb(s):
    """Özel kapağı YouTube küçük resmi yapar; hata yüklemeyi bozmaz (sonuç spec'e yazılır, tekrar denenmez)."""
    cov = s.get('cover') and os.path.join(ROOT, s['cover'])
    if not cov or not os.path.exists(cov):
        return False
    try:
        yt.set_thumbnail(s['youtube']['video_id'], cov); s['youtube']['thumbnail'] = 'custom'
    except SystemExit as e:
        s['youtube']['thumb_error'] = str(e)[:300]; print(f"Kapak ayarlanamadı ({s['id']}): {e}")
    return True


def backfill_thumbs(dry, mx=3):
    """Önceden yüklenmiş, kapağı sonradan eklenmiş Shorts'a küçük resmi uygular."""
    for p in sorted(glob.glob(os.path.join(ROOT, 'content/reels/*.json'))):
        if mx <= 0: return
        s = json.load(open(p, encoding='utf-8'))
        y = s.get('youtube') or {}
        if not y.get('video_id') or 'thumbnail' in y or 'thumb_error' in y or not s.get('cover'):
            continue
        if s.get('cover_later') and dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(y['uploaded_at']) < dt.timedelta(minutes=90):
            continue  # YouTube işlemeyi bitirmeden gönderilen kapak video karesine dönüyor
        if dry:
            print('kapak sırada:', s['id']); continue
        if thumb(s):
            mx -= 1; print('kapak:', s['id'], s['youtube'].get('thumbnail') or 'hata')
            json.dump(s, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2); open(p, 'a').write('\n')


def autopilot_on():
    # Kapatma anahtarı: content/autopilot/config.json "enabled": false iken otopilot spec'leri yayınlanmaz.
    try:
        return json.load(open(os.path.join(ROOT, 'content/autopilot/config.json'), encoding='utf-8')).get('enabled', False)
    except FileNotFoundError:
        return False



def main():
    dry = '--dry-run' in sys.argv
    mx = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 1
    if not yt.configured():
        print('YouTube henüz bağlı değil (YT_* secret yok).'); return
    now = dt.datetime.now(dt.timezone.utc)
    due = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'content/reels/*.json'))):
        s = json.load(open(p, encoding='utf-8'))
        if s.get('autopilot') and s.get('status') == 'approved' and not autopilot_on():
            continue  # kapatma anahtarı
        if s.get('status') not in ('approved', 'published') or s.get('youtube') or s.get('media') in ('image', 'story'):
            continue
        at = yt_at(s)
        early = s.get('yt_schedule') and at > now + dt.timedelta(minutes=20)  # YouTube zamanlamasıyla önceden yükle
        if (at <= now or early) and s['publish_at'][:10] >= START:
            due.append((s['publish_at'], p, s))
    due.sort()
    if dry:
        print(json.dumps({'kanal': yt.whoami(), 'sirada': [d[2]['id'] for d in due]}, ensure_ascii=False))
    for _, p, s in due[:mx]:
        at = yt_at(s).astimezone(dt.timezone.utc)
        when = at.strftime('%Y-%m-%dT%H:%M:%SZ') if at > now else None
        desc = s.get('yt_description') or (post_text(s) + '\n\n#shorts')  # seo.py üretir
        res = yt.upload(video_path(s), title(s), desc, s.get('yt_tags') or s.get('hashtags', []), dry, synthetic=s.get('type') in ('duel', 'ff', 'kaza', 'harf', 'duel2', 'ifade', 'sitkom', 'promo', 'ellietom', 'gelin', 'kagit'),
                        lang=s.get('yt_lang', 'tr'), audio_lang=s.get('yt_audio_lang'), publish_at=when, category=s.get('yt_category', '27'))
        print(json.dumps({s['id']: res}, ensure_ascii=False))
        if dry: continue
        s['youtube'] = {'video_id': res['video_id'], 'url': res['url'], 'privacy': res.get('privacy'),
                        'uploaded_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')}
        if when: s['youtube']['scheduled_for'] = res.get('publish_at') or when
        if not s.get('cover_later'): thumb(s)
        pl = playlists.add_one(s)  # serinin oynatma listesine (content/series.json); hata yüklemeyi etkilemez
        if pl: s['youtube']['playlist'] = pl
        json.dump(s, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=2); open(p, 'a').write('\n')
    if not due:
        print('YouTube için sırada reel yok.')
    backfill_thumbs(dry)


if __name__ == '__main__':
    main()
