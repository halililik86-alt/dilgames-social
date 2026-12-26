#!/usr/bin/env python3
"""Zamanı gelmiş ve onaylanmış ('approved') Reels'leri (ve media: image görsel gönderileri) Instagram'a yayınlar.

Onay: haftalık üretim PR'ı main'e birleştirildiğinde reel'ler 'approved' olur.
Video dosyası, PR'daki GitHub Release'ten (reels-<tarih>) indirilir.
Kullanım: python3 scripts/publish_due.py [--dry-run] [--max 1]
"""
import datetime as dt, glob, json, os, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import ig  # noqa: E402
from produce import post_text  # noqa: E402


STORY_MAX = 3  # bir çalışmada en çok kaç hikâye-only öğe


def video_file(s):
    rid = s['id']
    video = os.path.join(ROOT, 'out', rid + '.mp4')
    if s.get('video') and os.path.exists(os.path.join(ROOT, s['video'])):
        return os.path.join(ROOT, s['video'])  # repoda duran (elle ya da yerelde üretilmiş) video
    if s.get('video_url') and not s.get('release') and not s.get('video'):
        return video  # Instagram dosyayı video_url'den kendisi çeker; yerel kopya gerekmez
    if not os.path.exists(video):
        os.makedirs(os.path.dirname(video), exist_ok=True)
        subprocess.run(['gh', 'release', 'download', s['release'], '-p', rid + '.mp4', '-D', os.path.dirname(video), '--clobber'], check=True)
    return video


def first_line(t):
    return ((t or '').strip().splitlines() or [''])[0].strip()


def already_posted(s):
    """'once_check': true olan spec için: açıklamasının ilk satırı aynı olan gönderi hesapta varsa onu döndürür."""
    return next((m for m in ig.recent_media() if first_line(m.get('caption')) == first_line(s['caption'])), None)


def autopilot_on():
    # Kapatma anahtarı: content/autopilot/config.json "enabled": false iken otopilot spec'leri yayınlanmaz.
    try:
        return json.load(open(os.path.join(ROOT, 'content/autopilot/config.json'), encoding='utf-8')).get('enabled', False)
    except FileNotFoundError:
        return False



def main():
    dry = '--dry-run' in sys.argv
    mx = int(sys.argv[sys.argv.index('--max') + 1]) if '--max' in sys.argv else 1
    now = dt.datetime.now(dt.timezone.utc)
    if dry:
        # Deneme: yayın yapmadan bağlantıyı ve 24 saatlik yayın kotasını doğrula (yalnızca okuma).
        acct = ig.whoami()
        print(json.dumps({'hesap': acct.get('username'), 'takipci': acct.get('followers_count'), 'gonderi': acct.get('media_count'),
                          'kota': ig.publishing_limit().get('data')}, ensure_ascii=False))
        for m in ig.recent_media():
            print('gonderi:', m.get('timestamp'), m.get('permalink'), first_line(m.get('caption'))[:80])
    only = os.environ.get('ONLY', '').strip()  # bekçi tek bir reel ister; onay ve saat koşulu yine aranır
    if dry and only:  # deneme + id (virgülle birden çok): videoyu Instagram'a işlet, yayınlama
        for rid in only.split(','):
            s = json.load(open(os.path.join(ROOT, 'content/reels', os.path.basename(rid) + '.json'), encoding='utf-8'))
            try: r = ig.test_reel(post_text(s), s['video_url'], s.get('cover_offset_ms', 1500), s.get('cover_url'))
            except SystemExit as e: r = str(e)[:300]
            print('isleme:', rid, r, flush=True)
        return
    due = []
    for path in sorted(glob.glob(os.path.join(ROOT, 'content/reels/*.json'))):
        s = json.load(open(path, encoding='utf-8'))
        if only and s['id'] != only:
            continue
        if s.get('autopilot') and not autopilot_on():
            continue  # kapatma anahtarı
        if 'instagram' not in s.get('platforms', ['instagram']):
            continue  # yalnızca YouTube'a giden onaylı video (ör. oyun tanıtımı); youtube_due.py yükler
        if s.get('status') == 'approved' and dt.datetime.fromisoformat(s['publish_at']) <= now:
            due.append((s['publish_at'], path, s))
    due.sort()
    # Hikâye-only öğeler (media: story) gönderi kotasını (--max) yemez: önce zamanı gelen gönderiler, sonra en çok
    # STORY_MAX hikâye. Aksi halde 16:30 tanıtım hikâyesi 16:48 reel'inin önüne geçip onu sonraki çalışmaya bırakıyordu.
    posts = [d for d in due if d[2].get('media') != 'story'][:mx]
    stories = [d for d in due if d[2].get('media') == 'story'][:STORY_MAX]
    for _, path, s in posts + stories:
        rid = s['id']
        if s.get('media') == 'story':  # yalnızca hikâye (seri tanıtımı/öne çıkan içeriği); akışa/YouTube'a gitmez
            if s.get('source'):  # yayınlanmış bir reel'in videosu hikâye olarak
                src = json.load(open(os.path.join(ROOT, 'content/reels', s['source'] + '.json'), encoding='utf-8'))
                res = ig.publish_story(video_file(src), dry, video_url=src.get('video_url'))
            else:
                res = ig.publish_story_image(s['image_url'], dry)
            print(json.dumps({rid: res}, ensure_ascii=False))
            if dry: continue
            s.update({'status': 'published', 'story_id': res['story_id'], 'published_at': now.isoformat(timespec='seconds')})
            json.dump(s, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2); open(path, 'a').write('\n')
            continue
        if s.get('media') == 'image':  # kapak/görsel akış gönderisi (hikâyeye eklenmez)
            res = ig.publish_image(s['image_url'], post_text(s), dry)
            print(json.dumps({rid: res}, ensure_ascii=False))
            if dry: continue
            s.update({'status': 'published', 'media_id': res['media_id'], 'permalink': res.get('permalink'), 'published_at': res.get('timestamp')})
            json.dump(s, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2); open(path, 'a').write('\n')
            continue
        if s.get('once_check'):  # aynı video hesapta varsa (elle ya da yarım kalmış çalışmadan) yeniden paylaşma
            m = already_posted(s)
            if m:
                print(json.dumps({rid: {'zaten_yayinda': m.get('permalink')}}, ensure_ascii=False))
                if dry: continue
                s.update({'status': 'published', 'media_id': m['id'], 'permalink': m.get('permalink'), 'published_at': m.get('timestamp')})
                json.dump(s, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2); open(path, 'a').write('\n')
                continue
        video = video_file(s)
        res = ig.publish_reel(video, post_text(s), s.get('cover_offset_ms', 1500), True, dry, bool(s.get('trial')), s.get('cover_url'), s.get('video_url'))
        print(json.dumps({rid: res}, ensure_ascii=False))
        if dry: continue
        s.update({'status': 'published', 'media_id': res['media_id'], 'permalink': res.get('permalink'), 'published_at': res.get('timestamp')})
        if s.get('story', True):  # aynı videoyu hikâyeye de ekle; hata olursa reel yayını etkilenmez
            try:
                st = ig.publish_story(video, video_url=s.get('video_url'))
                s['story_id'] = st['story_id']; print(json.dumps({rid: st}, ensure_ascii=False))
            except SystemExit as e:
                s['story_error'] = str(e)[:300]; print(f'Hikâye paylaşılamadı: {e}')
        json.dump(s, open(path, 'w', encoding='utf-8'), ensure_ascii=False, indent=2); open(path, 'a').write('\n')
    if not due:
        print('Zamanı gelmiş onaylı reel yok.')


if __name__ == '__main__':
    main()
