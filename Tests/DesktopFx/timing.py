#!/usr/bin/env python3
"""Summarize every processor timing window, including misses and warmup."""
# Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
import csv
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.io import wavfile
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

budget = 1.e6 * 256 / 48000
folder = Path('bench')
for trace in ('loaded','serial'):
    f = folder/(trace+'.csv')
    if not f.exists():
        continue
    groups = defaultdict(list)
    for tag, n, stage, wall, cpu in csv.reader(f.open()):
        assert int(n) == len(groups[tag, 'all']) - 63
        row = (int(wall) / 1000, int(cpu) / 1000)
        groups[tag,stage].append(row)
        groups[tag,'all'].append(row)
    assert len(groups) == 53 and sum(len(v) for (k,s),v in groups.items() if s=='all') == 20827
    fig,ax = plt.subplots(2,1,figsize=(11,9))
    with (folder/(trace+'.tsv')).open('w') as stream:
        print('scene','stage','clock','n','avg_us','median_us','p95_us','p99_us','max_us','over_period',
              sep='\t',file=stream)
        for (tag,stage), rows in groups.items():
            for i, t in enumerate(np.array(rows).T):
                print(tag,stage,('wall','thread')[i],len(t),
                      *(f'{x:.3f}' for x in (t.mean(),*np.percentile(t,[50,95,99]),t.max())),
                      (t>budget).sum(),sep='\t',file=stream)
                if stage=='main':
                    ax[i].plot(np.sort(t),np.arange(1,len(t)+1)*100/len(t),label=tag)
    for a,title in zip(ax,['Wall time','Thread CPU']):
        a.axvline(budget,ls='--',c='black',label='Block period')
        a.set(title=title+' · 48 kHz · 256 frames · '+trace,xlabel='µs (logarithmic)',
              ylabel='Cumulative fraction (%)',xscale='log')
        a.grid(True,alpha=.18)
        a.legend(fontsize=8,loc='lower right',ncol=2)
    fig.tight_layout()
    fig.savefig('plots/timing-'+trace+'.png',dpi=150)
    plt.close(fig)
if (folder/'serial-hashes.csv').exists():
    assert (folder/'serial-hashes.csv').read_bytes()==(folder/'loaded-hashes.csv').read_bytes()
for tag in ('motion','ceiling'):
    s=np.fromfile(folder/(tag+'.f32'),dtype='<f4').reshape(-1,2)
    assert len(s)==1974*256 and np.isfinite(s).all()
    assert np.max(abs(s[:,0]-s[:,1])) > .0001
    dest=Path('listen/Tails and motion')
    dest.mkdir(parents=True,exist_ok=True)
    file=dest/('07 Moving delay heads.wav' if tag=='motion' else '08 Sync feedback and tempo.wav')
    wavfile.write(file,48000,s)
    rate,read=wavfile.read(file)
    assert rate==48000 and read.dtype==np.float32 and read.tobytes()==s.tobytes()
    print(tag,'peak',abs(s).max(),'over',np.count_nonzero(abs(s)>1))
