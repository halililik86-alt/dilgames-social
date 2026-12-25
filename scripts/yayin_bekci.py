#!/usr/bin/env python3
"""Yayın bekçisi: 'bekci': true olan onaylı Instagram reel'lerinin publish_at saatini bekler ve publish.yml'i başlatır.

Neden: GitHub'ın zamanlayıcısı (cron) saatlerce gecikebiliyor. Bekçi kendisi hiçbir şey yayınlamaz; saati gelince
yalnızca publish.yml'i çağırır, yayın kuralları orada kalır. 10 dakikada bir main'i yeniden okur: main'de saati
değişen ya da sıradan çıkarılan reel'e uyar. Bir iş en çok 6 saat sürebildiği için ~5 saatte bir kendini yeniden
başlatır; sırada reel kalmayınca durur.
Ellie & Tom: spec.json'ında "bekci_at" (ISO saat) olan onaylı ve kapısı geçmiş bölüm de sıraya girer; saati gelince
ellietom-publish.yml (mode=episode) başlar. publish.json oluşunca sıradan düşer; başkası önce başlattıysa ikinci kez başlatılmaz.
Kullanım: python3 scripts/yayin_bekci.py [--dry-run]   (dry-run: planı yazar, beklemez, publish.yml'i yalnızca deneme modunda başlatır)
"""
import datetime as dt, glob, json, os, subprocess, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.environ.get('GITHUB_REPOSITORY', '')
SHIFT = 5 * 3600      # bu kadar sonra nöbeti yeni çalışmaya devret
POLL = 600            # main'i yeniden okuma aralığı (sn)
ET = 'ellietom/'      # sıradaki kimlik bununla başlıyorsa Ellie & Tom bölümüdür
TRIES = 3             # bir reel için publish.yml en çok kaç kez başlatılır


def now():
    return dt.datetime.now(dt.timezone.utc)


def refresh():
    try:
        subprocess.run(['git', 'fetch', '-q', '--depth=1', 'origin', 'main'], cwd=ROOT, check=True, timeout=120)
        subprocess.run(['git', 'reset', '-q', '--hard', 'origin/main'], cwd=ROOT, check=True)
    except subprocess.SubprocessError as e:  # geçici ağ hatası: eldeki sırayla devam, bir sonraki turda yeniden oku
        print(f'main okunamadı: {e}', flush=True)


def queue():
    out = []
    for p in glob.glob(os.path.join(ROOT, 'content/reels/*.json')):
        s = json.load(open(p, encoding='utf-8'))
        if s.get('bekci') and s.get('status') == 'approved' and 'instagram' in s.get('platforms', ['instagram']):
            out.append((dt.datetime.fromisoformat(s['publish_at']), s['id']))
    for p in glob.glob(os.path.join(ROOT, 'ellietom/episodes/*/spec.json')):
        ep = os.path.dirname(p); s = json.load(open(p, encoding='utf-8'))
        if s.get('bekci_at') and s.get('status') == 'approved' and not os.path.exists(os.path.join(ep, 'publish.json')):
            at = dt.datetime.fromisoformat(s['bekci_at'])
            if now() < at + dt.timedelta(hours=3):  # çok geç kalan bölümü kendiliğinden yayınlama
                out.append((at, ET + os.path.basename(ep)))
    return sorted(out)


def gh(*a, tries=5):
    for k in range(tries):
        r = subprocess.run(['gh', 'api', *a], capture_output=True, text=True)
        if r.returncode == 0: return r.stdout.strip()
        print(f'gh hatası ({k + 1}/{tries}): {r.stderr.strip()[:200]}', flush=True); time.sleep(20)
    raise SystemExit('GitHub API yanıt vermedi')


def dispatch(wf, *inputs):
    gh('-X', 'POST', f'repos/{REPO}/actions/workflows/{wf}/dispatches', '-f', 'ref=main', *inputs)


def publish_once(rid, at):
    """publish.yml'i (Ellie & Tom'da ellietom-publish.yml'i) başlatır, bitmesini bekler; yayınlandıysa True."""
    t0 = now().strftime('%Y-%m-%dT%H:%M:%SZ')
    if rid.startswith(ET):
        wf = 'ellietom-publish.yml'
        # Saatinden 10 dk öncesinden beri elle/hatırlatıcıyla başlatılmışsa ikinci kez başlatma (hatalı bittiyse de: önce günlüğe bakılmalı).
        since = (at.astimezone(dt.timezone.utc) - dt.timedelta(minutes=10)).strftime('%Y-%m-%dT%H:%M:%SZ')
        if gh(f'repos/{REPO}/actions/workflows/{wf}/runs?event=workflow_dispatch&created=%3E%3D{since}&per_page=5', '--jq', '.total_count') != '0':
            print(f'{rid}: yayın zaten başlatılmış, ikinci kez başlatmıyorum', flush=True)
        else:
            dispatch(wf, '-f', 'inputs[mode]=episode', '-f', f'inputs[episode]={rid[len(ET):]}', '-F', 'inputs[dry_run]=false')
    else:
        wf = 'publish.yml'
        dispatch(wf, '-F', 'inputs[dry_run]=false', '-f', f'inputs[only]={rid}')
    for k in range(60):  # en çok ~20 dk
        time.sleep(20)
        q = 'per_page=10' if rid.startswith(ET) else f'event=workflow_dispatch&created=%3E%3D{t0}&per_page=5'
        n = gh(f'repos/{REPO}/actions/workflows/{wf}/runs?{q}',
               '--jq', '[.workflow_runs[]|select(.status!="completed")]|length')
        refresh()
        if rid not in [i for _, i in queue()]:
            return True
        if n == '0' and k >= 3:
            return False
    return False


def main():
    dry = '--dry-run' in sys.argv
    start, tries = time.time(), {}
    while True:
        refresh() if not dry else None
        q = [x for x in queue() if tries.get(x[1], 0) < TRIES]
        if not q:
            if dry: dispatch('publish.yml', '-F', 'inputs[dry_run]=true')
            print('Sırada bekçilik edilecek reel yok, duruyorum.', flush=True); return
        at, rid = q[0]
        left = (at - now()).total_seconds()
        if dry:
            dispatch('publish.yml', '-F', 'inputs[dry_run]=true')  # başlatma yetkisini de dene (publish.yml deneme modunda)
            for a, i in q: print(f'{a.astimezone(dt.timezone.utc):%Y-%m-%d %H:%M} UTC  {i}  ({(a - now()).total_seconds() / 3600:.1f} saat sonra)')
            return
        if left <= 0:
            tries[rid] = tries.get(rid, 0) + 1
            ok = publish_once(rid, at)
            print(f'{now():%F %T} {rid}: {"yayınlandı" if ok else "yayınlanamadı"} (deneme {tries[rid]})', flush=True)
            if not ok: time.sleep(120)
            continue
        over = SHIFT - (time.time() - start)
        if over <= 0:
            dispatch('yayin-bekci.yml', '-F', 'inputs[dry_run]=false')
            print('Nöbeti yeni çalışmaya devrettim.', flush=True); return
        print(f'{now():%F %T} sıradaki: {rid}, {left / 60:.0f} dk var', flush=True)
        time.sleep(min(left, over, POLL) + 1)


if __name__ == '__main__':
    main()
