#!/usr/bin/env python3
"""Run inside the candidate capture directory, next to the read-only baseline."""
# Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
import csv
import hashlib
import json
from collections import defaultdict
from pathlib import Path
import xml.etree.ElementTree as ET

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from scipy.io import wavfile

base, here = Path('../baseline'), Path('.')
evidence = {}
def rows(path, sep=','):
    with path.open(encoding='utf-8') as f:
        return list(csv.reader(f, delimiter=sep))

def session(path):
    binary = path.read_bytes()
    assert binary[:4] == b'VC2!'
    return ET.fromstring(binary[8:].strip(b'\0'))

def canonical(x):
    return [x.tag, sorted(x.attrib.items()), [canonical(c) for c in x]]

a, b = [session(d/'session.bin') for d in (base, here)]
assert b.attrib.pop('fxLocked') == '0'
new = {'fx.renderer':0,'fx.delayMode':1,'clouds.on':0,'clouds.mix':54,
       'clouds.decay':104,'clouds.damp':75}
for child in list(b):
    key = child.get('id')
    if key in new:
        assert float(child.get('value')) == new.pop(key)
        b.remove(child)
assert not new and canonical(a) == canonical(b)
evidence['frozen_project_minus_appended_fields'] = 'match'

params = rows(base/'parameters.tsv','\t')
assert len(params) == 341 and params == rows(here/'parameters.tsv','\t')
evidence['catalog_matches'] = len(params)
for name, count in [('original',852),('legacy',285)]:
    old, candidate = [rows(d/(name+'.tsv'),'\t') for d in (base, here)]
    assert len(old) == len(candidate) == count + 1
    assert all(len(x)==len(y)==16 and x[:-1]==y[:-1] for x,y in zip(old,candidate))
    evidence[name] = dict(matched=count, invalid=sum(int(r[7]) for r in old[1:]),
                          clipped=sum(int(r[8]) for r in old[1:]), peak=max(float(r[9]) for r in old[1:]))
old, curr = [rows(d/'matrix.csv') for d in (base, here)]
assert len(old)==222 and curr[:len(old)] == old
evidence['matched_matrix'] = len(old)
c = {r[0]:r[1:] for r in curr}
assert c['legacy-0']==c['fine-0']
assert c['sequence-dry'][1:3]==c['sequence-space'][1:3] and int(c['sequence-dry'][2])>0
for n in [129,181,237,301]:
    assert c[f'dry-{n}'][1:3]==c[f'space-{n}'][1:3]
evidence['sequence_events'] = c['sequence-dry'][1:3]
evidence['board_comparisons'] = {}
for i in range(17):
    assert (base/f'legacy-{i}.f32').read_bytes() == (here/f'legacy-{i}.f32').read_bytes()
    evidence['board_comparisons'][i] = c[f'legacy-{i}'][0] == c[f'fine-{i}'][0]

programs = ['Off','Distortion','Crush','Comb plus','Comb minus','Ring Mod','Delay','Delay FB',
            'Delay Dub','Crush Delay FB','Crush Delay Dub','Delay 1-16','Delay 1-12',
            'Delay 1-8','Delay 3-16','Looper','Pitch']
stats = {}
def export(source, name):
    s = np.fromfile(source,dtype='<f4').reshape(-1,2)
    assert np.isfinite(s).all() and np.any(s)
    wav = Path('listen')/(name+'.wav')
    wav.parent.mkdir(parents=True,exist_ok=True)
    wavfile.write(wav,48000,s)
    rate,check = wavfile.read(wav)
    assert rate==48000 and check.dtype == np.float32 and check.tobytes()==s.tobytes()
    stereo = not np.array_equal(s[:,0], s[:,1])
    assert stereo == ('Space' in name or 'Clouds' in name or 'Rapid' in name)
    stats[name] = dict(sha256=hashlib.sha256(wav.read_bytes()).hexdigest(),
                       frames=len(s), peak=float(abs(s).max()), over=int((abs(s)>1).sum()),
                       rms=np.sqrt(np.mean(s.astype(float)**2,axis=0)).tolist(),
                       mean=s.mean(axis=0,dtype=float).tolist(), stereo=stereo)
export(base/'legacy-0.f32','Board/00 Off - A Frozen')
for i,name in enumerate(programs):
    for tag,label in [('legacy','B Candidate' if i==0 else 'A Legacy'), ('fine','C Fine' if i==0 else 'B Fine')]:
        hd = ' HD' if tag=='fine' and i in (6,7,8,11,12,13,14) else ''
        export(here/f'{tag}-{i}.f32',f'Board/{i:02} {name} - {label}{hd}')
export(here/'fine-legacy.f32','Board/07 Delay FB - C Fine Legacy')
for tag,label in [('dry-long','01 Dry'),('clouds','02 Clouds'),('combined','03 HD Dub and Clouds'),
                  ('rapid','04 Rapid sync and Clouds'),('sequence-dry','05 Sequence dry'),
                  ('sequence-space','06 Sequence Space')]:
    export(here/(tag+'.f32'),'Tails and motion/'+label)
for n in [129,181,237,301]:
    for tag,label in [('dry','A Dry'),('space','B Space')]:
        export(here/f'{tag}-{n}.f32',f'Originals/{n} {params[n][2]} - {label}')
Path('audio.json').write_text(json.dumps(stats,indent=2)+'\n')
evidence['wav_count'] = len(stats)
evidence['over_unity'] = {k:v['over'] for k,v in stats.items() if v['over']}
Path('preservation.json').write_text(json.dumps(evidence,indent=2)+'\n')
print(json.dumps(evidence,indent=2))

def times(folder):
    traces = defaultdict(list)
    for tag,index,ns in rows(folder/'callback.csv'):
        assert int(index) == len(traces[tag])
        traces[tag].append(float(ns)*.001)
    return {k:np.array(v) for k,v in traces.items()}
frozen, candidate = times(base), times(here)
budget = 1.e6*256/48000
fig, ax = plt.subplots(figsize=(11,6))
with open('performance.tsv','w') as f:
    print('case','window','blocks','mean_us','p95_us','p99_us','max_us','misses',sep='\t',file=f)
    for traces,label in [(frozen,'P01'),(candidate,'FX01')]:
        for tag in ['idle','legacy-0','legacy-7','fine-1','fine-legacy','fine-7','clouds','combined','rapid']:
            if tag not in traces:
                continue
            raw = traces[tag]
            title = label+' '+tag
            windows = {'all':raw, 'settled':raw[63:] if tag=='idle' else raw[63:375]}
            if tag != 'idle':
                windows['late'] = raw[750:]
            for name,t in windows.items():
                print(title,name,len(t),*(f'{v:.3f}' for v in [t.mean(),*np.percentile(t,[95,99]),t.max()]),
                      (t>budget).sum(),sep='\t',file=f)
            t = np.sort(windows['settled'])
            ax.plot(t,100*np.arange(1,len(t)+1)/len(t),label=title)
ax.set(xscale='log',xlabel='Callback time (µs, logarithmic)',ylabel='Cumulative fraction (%)',
       title='48 kHz · 256 frames · settled callbacks · Linux')
ax.axvline(budget,ls='--',c='black',label='Block period')
ax.grid(True,alpha=.18)
ax.legend(fontsize=8,loc='lower right')
fig.tight_layout()
fig.savefig('plots/callbacks.png',dpi=150)
