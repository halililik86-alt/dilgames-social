#!/usr/bin/env python3
"""Denetçi için ses raporu: her replik videonun hangi saniyesinde, kimin sesiyle, ekranda kim varken söyleniyor;
bir sonrakiyle arasındaki boşluk ve konuşma hızı (bilgi amaçlı; hız sınırı yok, kullanıcı kararı 2026-12-02).

  python3 scripts/qa_audio_report.py <spec.json> <çıktı.timeline.json>   → Markdown tablo (stdout)
"""
import json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, 'content/autopilot/config.json'), encoding='utf-8'))
V = 'aeıioöuüAEIİOÖUÜ'


def main():
    s = json.load(open(sys.argv[1], encoding='utf-8')); tl = json.load(open(sys.argv[2], encoding='utf-8'))
    req = os.path.join(ROOT, 'tts/requests', os.path.basename(s.get('voice_dir', '')) + '.json')
    lines = {l['id']: l for l in json.load(open(req, encoding='utf-8')).get('lines', [])} if os.path.exists(req) else {}
    names = {c['voice']: n for n, c in CFG.get('characters', {}).items()}
    names.update({c['voice']: c['name'] + ' (anlatıcı)' for c in CFG.get('narrators', {}).values()})
    gap = CFG['gates'].get('min_line_gap', 0.6)
    say = sorted((x for x in tl['items'] if x['kind'] == 'say'), key=lambda x: x['speech'][0])
    print(f"Video {tl['total']:.2f} sn · {len(say)} replik · kural: replikler arası ≥ {gap} sn, ekrandaki karakter kendi sesiyle konuşur\n")
    print('| # | konuşma (sn) | ses | ekranda | metin | hece/sn | sonrakine boşluk |')
    print('|---|---|---|---|---|---|---|')
    for k, x in enumerate(say):
        take = x['name'].split('#')[0]; ln = lines.get(take, {})
        text = x['name'].split('#', 1)[1] if '#' in x['name'] else re.sub(r'\[[^\]]*\]', '', ln.get('text', '')).strip()
        a, b = x['speech']; syl = sum(c in V for c in text) if ln.get('language') == 'tr' else len(re.findall(r'[aeiouy]+', text.lower()))
        nxt = f"{say[k + 1]['speech'][0] - b:+.2f}" + (' ❌' if say[k + 1]['speech'][0] - b < gap else '') if k + 1 < len(say) else '—'
        scr = 'bulanık' if x['blur'] else ('/'.join(x['on_screen']) or '—')
        print(f"| {k + 1} | {a:.2f}–{b:.2f} | {names.get(ln.get('voice'), ln.get('voice', '?'))} | {scr} | {text[:60]} | {syl / max(0.1, b - a):.1f} | {nxt} |")


if __name__ == '__main__':
    main()
