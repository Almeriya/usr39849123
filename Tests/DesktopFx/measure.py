#!/usr/bin/env python3
"""Measure raw probes and an independently compiled Clouds oracle in the review directory."""
# Copyright 2026 MontroneDSP. SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path
import numpy as np
from scipy.signal import hilbert
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out = Path('plots')
out.mkdir(exist_ok=True)
data = {}
def raw(name):
    x = np.fromfile(Path('numerical') / (name + '.f32'), dtype='<f4').astype(float)
    assert x.size and np.isfinite(x).all()
    return x

def db(x):
    return 20 * np.log10(np.maximum(np.abs(x), 1.e-15))

def save(fig, name):
    for ax in fig.axes:
        ax.grid(True, alpha=.18)
        ax.legend(fontsize=8, loc='best')
    fig.tight_layout()
    fig.savefig(out / (name + '.png'), dpi=150)
    plt.close(fig)

fig, ax = plt.subplots(2, 1, figsize=(10, 7))
data['response'] = {}
for fs in (8000, 22050, 32000, 44100, 48000, 88200, 96000, 176400, 192000, 384000):
    h = raw('response-' + str(fs))
    response = np.fft.rfft(h)
    freq = np.fft.rfftfreq(len(h), 1/fs)
    x = freq / 19000
    ripple = 10**.3-1
    target = np.sqrt((1+ripple)/(1+ripple*(8*x**4-8*x**2+1)**2))
    # Independent minimum-phase target from a mirrored log spectrum.
    phase = -hilbert(np.log(np.r_[target, target[-2:0:-1]])).imag[:len(freq)]
    error = db(response / target)
    phase_error = np.angle(response * np.exp(-1j*phase))
    keep = freq <= min(19100, .48*fs)
    base = freq <= min(16000, .45*fs)
    data['response'][fs] = dict(dc=h.sum(), peak=max(abs(h)), l1=sum(abs(h)),
        baseband_db=max(abs(error[base])), fit_db=max(abs(error[keep])),
        phase_deg=np.rad2deg(max(abs(phase_error[keep]))), last=max(abs(h[-50:])))
    ax[0].plot(freq[keep], db(response[keep]), label=str(fs))
    ax[1].plot(freq[keep], error[keep], label=str(fs))
ax[0].plot(freq[keep], db(target[keep]), 'k--', label='Analog')
ax[0].set(title='Fine board reconstruction', ylabel='Gain (dB)')
ax[1].set(xlabel='Frequency (Hz)', ylabel='Error (dB)')
save(fig,'response')

fig, ax = plt.subplots(2, 1, figsize=(10, 6))
data['tones'] = {}
clock = 20000000 / 510 / 31
for i,hz in enumerate((997,4000)):
    fold = abs(hz - round(hz/clock)*clock)
    for mode in ('legacy','hd'):
        s = raw(f'tone-{hz}-{mode}')[-48000:]
        win = np.hanning(len(s))
        spectrum = db(np.fft.rfft(win*s) * 2 / win.sum())
        ax[i].plot(spectrum[:6000],label=mode.upper(),linewidth=.9)
        data['tones'][str(hz)+mode]=dict(fold_hz=fold, peak_hz=int(spectrum.argmax()),
            wanted_dbfs=spectrum[hz], fold_dbfs=max(spectrum[round(fold)-2:round(fold)+3]))
    ax[i].set(xlabel='Hz',ylabel='Wet dBFS',title=f'{hz} Hz at X = 254',ylim=(-170,0))
save(fig,'aliasing')
fig, ax = plt.subplots(2,1,figsize=(10,6))
x,legacy,fine=raw('quiet').reshape(-1,3).T
for y, name in [(legacy,'12-bit board input'),(fine,'Fine unity transfer')]:
    error=y-x
    data[name]=dict(error_dbfs=db(np.sqrt(np.mean(error**2))), peak_error=max(abs(error)))
    ax[0].plot(y[:140],label=name)
    ax[1].plot(error[:140],label=name)
ax[0].set(title='−60 dBFS 997 Hz alignment probe',ylabel='Amplitude')
ax[1].set(xlabel='Frame',ylabel='Quantization error')
save(fig,'precision')

fig, ax = plt.subplots(2, 1, figsize=(10, 7))
data['delay']={}
for p,label in zip((6,7,8,11,12,13,14),('Delay','FB','Dub','1/16','1/12','1/8','3/16')):
    s = raw('echo-'+str(p))
    assert s[0]==1
    s[0]=0
    start=np.where(abs(s)>1.e-8)[0][0]
    t=np.arange(len(s))/48000
    ax[0].plot(t[:48000],s[:48000],label=label)
    levels = db(np.sqrt(np.sum(s.reshape(-1,1200)**2,axis=1)))
    ax[1].scatter(t[::1200],levels,s=7,label=label)
    d = start+1
    energy=[np.sum(s[n*d-64:n*d+512]**2) for n in range(1,5)]
    areas=[np.sum(s[n*d-64:n*d+512]) for n in range(1,5)]
    data['delay'][label]=dict(onset=int(start), first_area=areas[0],
        ratio=areas[1]/areas[0], energy_db=list(db(np.sqrt(energy))))
ax[0].set(xlabel='Seconds',ylabel='Amplitude',title='HD impulse responses at 120 BPM or X = 192')
ax[1].set(xlabel='Seconds',ylabel='Energy (dB / 25 ms)',ylim=(-100,2))
save(fig,'echoes')

def tank_metrics(s):
    power=np.sum(s*s,axis=1)
    edc=np.cumsum(power[::-1])[::-1]
    edc=db(np.sqrt(edc/edc[0]))
    def crossing(d):
        i=np.flatnonzero(edc<=-d)
        return float(i[0]/32000) if len(i) else None
    t5,t25=crossing(5),crossing(25)
    return dict(energy=power.sum(), correlation=np.corrcoef(s.T)[0,1],
        t20_extrapolated=3*(t25-t5) if t25 and t5 else None,
        first_stereo=int(np.flatnonzero(abs(s[:,0]-s[:,1])>1.e-5)[0]),
        final_rms=db(np.sqrt(power[-32000:].mean()*.5)), dc=s.mean(axis=0).tolist()),edc

data['tank']={}
fig, axes=plt.subplots(2,2,figsize=(12,8))
for d in (0,104,127):
    for name in ('upstream','float','tank'):
        s=raw(f'{name}-{d}').reshape(-1,2)
        stats,edc=tank_metrics(s)
        data['tank'][name+str(d)]=stats
        label=dict(upstream='Clouds Q12',float='Clouds float',tank='Desktop')[name]+f' · {d}'
        axes[0,0].plot(np.arange(len(s))[::320]/32000,edc[::320],label=label)
        if d==104:
            chunk=s.reshape(-1,8000,2)
            rms=np.sqrt((chunk**2).mean(axis=1))
            corr=np.mean(chunk[:,:,0]*chunk[:,:,1],axis=1)/np.maximum(rms.prod(axis=1),1.e-30)
            t=np.arange(len(chunk))*.25
            axes[0,1].plot(t,np.where(rms[:,0]>1.e-9,corr,np.nan),label=label)
            for i,ch in enumerate('LR'):
                axes[1,0].plot(t,db(rms[:,i]),label=label+' '+ch)
                axes[1,1].plot(t,chunk[:,:,i].mean(axis=1),label=label+' '+ch)
axes[0,0].set(title='Integrated stereo decay',ylabel='dB',ylim=(-100,0))
axes[0,1].set(title='L/R correlation per 250 ms',ylim=(-1,1))
axes[1,0].set(title='Stereo RMS per 250 ms',ylabel='dBFS',ylim=(-160,0))
axes[1,1].set(title='DC per 250 ms',ylabel='Mean')
for a in axes.flat:a.set_xlabel('Seconds')
save(fig,'clouds')
Path('measurements.json').write_text(json.dumps(data,indent=2,default=float)+'\n')
assert all(v['baseband_db'] < .13 and abs(v['dc']-1)<.00001 for v in data['response'].values())
assert all(data['tones'][str(hz)+'hd']['fold_dbfs'] < -120 for hz in (997,4000))
for name,target in zip(('Delay','FB','Dub','1/16','1/12','1/8','3/16'),(0,85,224,192,192,192,192)):
    assert abs(data['delay'][name]['ratio']-target/256)<.0001

for d in (0,104,127):
    a,b = (data['tank'][name+str(d)] for name in ('float','tank'))
    assert abs(a['t20_extrapolated']/b['t20_extrapolated']-1)<.01
    assert abs(a['energy']/b['energy']-1)<.01
    assert abs(a['correlation']-b['correlation'])<.01
    assert a['first_stereo']==b['first_stereo']==1652
