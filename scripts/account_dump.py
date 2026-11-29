#!/usr/bin/env python3
"""Hesap düzeyinde salt okuma istatistik dökümü (resmi Instagram Graph API):
- hesaptaki tüm medya (id, tür, tarih, permalink, açıklamanın ilk satırı) + reel istatistikleri
- takipçilerin saat saat çevrimiçi olma verisi (online_followers), son 30 günlük erişim/takipçi değişimi
Çıktı: reports/data/account-<YYYY-AA-GG>.json. Analiz ve otopilot saat seçimi bu dosyayı okur.
"""
import datetime as dt, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'scripts'))
import ig  # noqa: E402


def safe(fn, *a, **k):
    try:
        return fn(*a, **k)
    except SystemExit as e:
        return {'error': str(e)[:300]}


def main():
    uid = ig.env('IG_USER_ID')
    out = {'at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'), 'account': ig.whoami()}
    media, url = [], None
    params = {'fields': 'id,media_type,media_product_type,timestamp,permalink,caption,like_count,comments_count', 'limit': 50}
    while True:
        r = ig.call('GET', '', {}, url=url) if url else ig.call('GET', f'{uid}/media', params)
        for m in r.get('data', []):
            m['caption'] = (m.get('caption') or '').split('\n')[0][:160]
            if m.get('media_product_type') == 'REELS':
                m['insights'] = ig.insights(m['id'])
            media.append(m)
        url = (r.get('paging') or {}).get('next')
        if not url or len(media) > 400: break
    out['media'] = media
    since = int((dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=29)).timestamp())
    until = int(dt.datetime.now(dt.timezone.utc).timestamp())
    out['online_followers'] = safe(ig.call, 'GET', f'{uid}/insights', {'metric': 'online_followers', 'period': 'lifetime', 'since': until - 86400 * 7, 'until': until})
    out['daily'] = safe(ig.call, 'GET', f'{uid}/insights', {'metric': 'reach,follower_count', 'period': 'day', 'since': since, 'until': until})
    out['demographics'] = safe(ig.call, 'GET', f'{uid}/insights', {'metric': 'follower_demographics', 'period': 'lifetime', 'metric_type': 'total_value', 'breakdown': 'city'})
    p = os.path.join(ROOT, 'reports', 'data', f'account-{dt.date.today().isoformat()}.json')
    os.makedirs(os.path.dirname(p), exist_ok=True)
    json.dump(out, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(p, len(media), 'medya')


if __name__ == '__main__':
    main()
