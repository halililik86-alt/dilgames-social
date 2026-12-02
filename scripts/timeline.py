#!/usr/bin/env python3
"""Ses zaman çizelgesi: kurgu betikleri her replik/efekt için videodaki yerini <çıktı>.timeline.json olarak yazar.
Kapı (autopilot_gate.py) ve denetçi bu dosyayla çakışmayı, konuşma hızını ve "ekrandaki karakter kimin sesiyle konuşuyor" kuralını ölçer.

Kayıt: {"name", "kind": "say"|"sfx", "start", "end", "speech": [konuşma_başı, konuşma_sonu], "beat", "on_screen", "blur"}
  start/end   : parçanın videodaki yeri (dolgu sessizliği dahil)
  speech      : parçanın içindeki gerçek konuşmanın videodaki aralığı (-35 dB üstü)
"""
import json, re, subprocess


def speech_span(path, noise=-35):
    """Dosyada konuşmanın ilk başladığı ve son bittiği an (sn)."""
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
                               capture_output=True, text=True).stdout.strip() or 0)
    err = subprocess.run(['ffmpeg', '-hide_banner', '-nostats', '-i', path, '-af', f'silencedetect=n={noise}dB:d=0.05', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    ev = [(k, float(v)) for k, v in re.findall(r'silence_(start|end): ([0-9.]+)', err)]
    a, b = 0.0, dur
    if ev and ev[0][0] == 'end' and ev[0][1] < dur: a = ev[0][1]          # baştaki sessizlik
    if ev and ev[-1][0] == 'start': b = ev[-1][1]                          # sondaki sessizlik
    return round(a, 3), round(max(a, b), 3), round(dur, 3)


def item(name, kind, at, path, beat=None, on_screen=None, blur=False, tempo=1.0):
    a, b, d = speech_span(path)
    return {'name': name, 'kind': kind, 'start': round(at, 3), 'end': round(at + d / tempo, 3),
            'speech': [round(at + a / tempo, 3), round(at + b / tempo, 3)], 'beat': beat,
            'on_screen': on_screen or [], 'blur': bool(blur)}


def write(out_video, items, total):
    p = out_video[:-4] + '.timeline.json'
    json.dump({'total': round(total, 3), 'items': sorted(items, key=lambda x: x['start'])}, open(p, 'w', encoding='utf-8'),
              ensure_ascii=False, indent=1)
    return p
