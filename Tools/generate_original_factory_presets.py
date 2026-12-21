#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 MontroneDSP
# SPDX-License-Identifier: GPL-3.0-or-later
"""Author native SWARA presets from musical recipes and the public control schema.

The generator is self-contained. Its only inputs are its own recipes; it reads
no patch banks, preset dumps, acquired names, decoded records or audio.
"""

import argparse
from dataclasses import dataclass
from enum import IntEnum
import hashlib
import json
from pathlib import Path
import re


class Wave(IntEnum):
    SAW = 1
    PULSE = 2
    TRI = 3
    CZ_SAW = 4
    CZ_RESO = 5
    CZ_TRI = 6
    CZ_PULSE = 7
    CZ_SYNC = 8
    QUAD = 9
    FM = 10
    TABLE1 = 11
    TABLE2 = 12
    TABLE3 = 13
    TABLE4 = 14
    TABLE5 = 15
    TABLE6 = 16
    TABLE7 = 17
    TABLE8 = 18
    CHIPS = 20
    CRUSHED = 21
    DIRTY_PWM = 22
    NOISE = 23
    VOWEL = 24
    TABLE9 = 25
    TABLE10 = 26
    TABLE11 = 27
    TABLE12 = 28
    TABLE13 = 29
    TABLE14 = 30
    TABLE15 = 31
    TABLE16 = 32
    TABLE17 = 33
    TABLE18 = 34


class Mix(IntEnum):
    SUM = 0
    SYNC = 1
    RING = 2
    XOR = 3
    FUZZ = 4
    CRUSH4 = 5
    CRUSH8 = 6
    FOLD = 7
    BITS = 8
    DUO = 9
    PING2 = 10
    PING4 = 11
    PING8 = 12


class ModSource(IntEnum):
    LFO1 = 0
    LFO2 = 1
    SEQUENCE = 2
    WHEEL = 6
    BEND = 8
    ENV1 = 19
    ENV2 = 20
    VELOCITY = 21
    RANDOM = 22


class Destination(IntEnum):
    CUTOFF = 0
    VCA = 1
    OSC1_TIMBRE = 2
    OSC2_TIMBRE = 3
    OSC1_PITCH = 4
    OSC2_PITCH = 5
    COARSE_PITCH = 6
    FINE_PITCH = 7
    BALANCE = 8
    NOISE = 9
    SUB = 10
    RESONANCE = 11


@dataclass(frozen=True)
class Tone:
    name: str
    waves: tuple[Wave, Wave]
    cutoff: int
    resonance: float = 0.20
    timbre: tuple[int, int] = (48, 60)
    pitches: tuple[int, int] = (0, 0)
    balance: int = 56
    sub: int = 0
    noise: int = 0
    operator: Mix = Mix.SUM
    sub_shape: int = 1
    effect: int = 0


W = Wave
M = Mix
DESIGNS = {
    "Bass": [
        Tone("Carbon Floor", (W.SAW, W.TRI), 480, .24, pitches=(-12, 0), sub=26),
        Tone("Copper Coil", (W.PULSE, W.SAW), 760, .42, timbre=(33, 22), pitches=(-12, -12), sub=22),
        Tone("Basalt Pressure", (W.CZ_RESO, W.TRI), 640, .36, timbre=(42, 18), pitches=(-12, 0), balance=38, sub=15),
        Tone("Silt Current", (W.TABLE3, W.PULSE), 520, .17, timbre=(80, 46), pitches=(-12, 0), balance=44, sub=30),
        Tone("Obsidian Thrust", (W.FM, W.TRI), 940, .29, timbre=(35, 0), pitches=(-12, 0), balance=32, sub=12),
        Tone("Pressure Valve", (W.DIRTY_PWM, W.SAW), 870, .44, timbre=(55, 24), pitches=(-12, -12), sub=15),
        Tone("Iron Step", (W.CZ_SYNC, W.PULSE), 720, .31, timbre=(27, 38), pitches=(-12, 0), balance=48, sub=17),
        Tone("Bedrock", (W.TRI, W.CRUSHED), 390, .11, timbre=(24, 31), pitches=(-24, -12), balance=38, sub=14),
        Tone("Coastal Current", (W.QUAD, W.TABLE7), 1150, .22, timbre=(36, 63), pitches=(-12, 0), balance=38, sub=21),
    ],
    "Leads": [
        Tone("Porcelain Ray", (W.PULSE, W.CZ_SAW), 2250, .28, timbre=(39, 68), pitches=(0, 12)),
        Tone("Mercury Ribbon", (W.CZ_SYNC, W.SAW), 2850, .35, timbre=(75, 38)),
        Tone("Signal Lantern", (W.TABLE6, W.TRI), 3100, .21, timbre=(25, 45)),
        Tone("Luminous Reed", (W.VOWEL, W.PULSE), 2750, .32, timbre=(47, 42), balance=40),
        Tone("Neon Horizon", (W.QUAD, W.CZ_PULSE), 3900, .18, timbre=(62, 33), pitches=(0, 7)),
        Tone("Graphite Arc", (W.FM, W.CZ_TRI), 3300, .25, timbre=(52, 18), balance=42),
        Tone("Photon Needle", (W.CHIPS, W.SAW), 4400, .12, timbre=(74, 16), pitches=(0, 12), balance=40),
        Tone("Kite Transmission", (W.DIRTY_PWM, W.TABLE11), 2400, .32, timbre=(50, 93), balance=69),
    ],
    "Sequences": [
        Tone("Rivet Circuit", (W.SAW, W.PULSE), 1040, .34, pitches=(-12, 0), sub=18),
        Tone("Tunnel Lantern", (W.CZ_RESO, W.TRI), 1260, .42, timbre=(45, 37), pitches=(-12, 0)),
        Tone("Slipstream", (W.TABLE2, W.CZ_PULSE), 1800, .25, timbre=(27, 66)),
        Tone("Paper Relay", (W.CHIPS, W.TRI), 2450, .18, timbre=(64, 21), balance=45),
        Tone("Plasma Rail", (W.FM, W.PULSE), 1600, .29, timbre=(64, 37), pitches=(0, 7)),
        Tone("Mica Trestle", (W.CZ_SYNC, W.SAW), 1350, .36, timbre=(53, 24), pitches=(-12, 0)),
        Tone("Clocked Current", (W.DIRTY_PWM, W.TABLE12), 2100, .31, timbre=(47, 86), noise=4),
        Tone("Auroral Grid", (W.QUAD, W.TABLE18), 2800, .17, timbre=(38, 97), balance=50),
    ],
    "Arpeggios": [
        Tone("Brass Prism", (W.CZ_SAW, W.PULSE), 2400, .28, timbre=(44, 37)),
        Tone("Quartz Lattice", (W.FM, W.TRI), 3550, .16, timbre=(64, 28), balance=38),
        Tone("Alpine Echo", (W.TABLE5, W.SAW), 2150, .23, timbre=(72, 22), effect=6),
        Tone("Ion Cascade", (W.CZ_TRI, W.CZ_SYNC), 2750, .32, timbre=(33, 75), pitches=(0, 12)),
        Tone("Larch Pattern", (W.PULSE, W.TABLE8), 1700, .19, timbre=(27, 54)),
        Tone("Violet Tessera", (W.VOWEL, W.CRUSHED), 2900, .20, timbre=(96, 42), balance=45),
        Tone("Optical Current", (W.CHIPS, W.TABLE15), 3800, .14, timbre=(24, 65), pitches=(0, 7)),
    ],
    "Drones": [
        Tone("Abyss Weather", (W.QUAD, W.TABLE1), 650, .27, timbre=(26, 69), pitches=(-12, 0), sub=20),
        Tone("Salt Cathedral", (W.TRI, W.VOWEL), 1100, .35, timbre=(16, 94), pitches=(-12, 7), balance=34),
        Tone("Tectonic Glass", (W.FM, W.TABLE13), 1450, .26, timbre=(37, 65), pitches=(-12, 12), balance=38),
        Tone("Cloud Chamber", (W.TABLE7, W.NOISE), 950, .15, timbre=(45, 29), balance=19, noise=9),
        Tone("Magnetic Fjord", (W.CZ_RESO, W.QUAD), 900, .38, timbre=(76, 47), pitches=(-12, 7)),
        Tone("Polar Undertow", (W.PULSE, W.TABLE16), 700, .24, timbre=(56, 31), pitches=(-12, 0), balance=64),
    ],
    "Pads and Duo sounds": [
        Tone("Silk Meridian", (W.QUAD, W.TRI), 1800, .16, timbre=(65, 20), pitches=(0, 7), operator=M.DUO),
        Tone("Pearly Distance", (W.TABLE4, W.CZ_TRI), 2400, .18, timbre=(74, 38)),
        Tone("Distant Atrium", (W.SAW, W.PULSE), 1600, .23, timbre=(20, 42), pitches=(0, 12)),
        Tone("Rain on Slate", (W.FM, W.TABLE9), 2000, .12, timbre=(29, 76), balance=32, effect=6),
        Tone("Frosted Sundial", (W.TABLE10, W.QUAD), 2700, .19, timbre=(91, 49), pitches=(0, 7), operator=M.DUO),
        Tone("Tulle Aurora", (W.VOWEL, W.TRI), 1700, .24, timbre=(37, 51), balance=49),
        Tone("Paper Moon", (W.DIRTY_PWM, W.TABLE14), 2100, .21, timbre=(29, 85), pitches=(0, 12), operator=M.DUO),
    ],
    "FM and metallic textures": [
        Tone("Nickel Chimes", (W.FM, W.TRI), 4900, .14, timbre=(94, 31), pitches=(0, 19), balance=40),
        Tone("Tungsten Plates", (W.FM, W.CZ_RESO), 3450, .28, timbre=(66, 79), pitches=(0, 7), operator=M.RING),
        Tone("Bronze Filament", (W.CRUSHED, W.PULSE), 4100, .23, timbre=(54, 22), pitches=(0, 12), operator=M.RING),
        Tone("Silver Harmonics", (W.FM, W.TABLE17), 5800, .12, timbre=(22, 38), pitches=(0, 24), balance=40),
        Tone("Wire Sculpture", (W.CZ_SYNC, W.FM), 3700, .36, timbre=(89, 46), pitches=(0, 7)),
        Tone("Glass Rotor", (W.TABLE5, W.FM), 3300, .19, timbre=(68, 87), pitches=(0, 12), operator=M.RING),
        Tone("Tin Meteor", (W.CZ_RESO, W.CRUSHED), 2650, .31, timbre=(102, 57), pitches=(0, 19), operator=M.FOLD),
    ],
    "Percussion": [
        Tone("Quarry Kick", (W.TRI, W.FM), 480, .18, timbre=(0, 32), pitches=(-24, -12), balance=22, sub=24, sub_shape=6),
        Tone("Ceramic Tap", (W.CZ_TRI, W.NOISE), 2400, .16, timbre=(67, 41), balance=37, sub=9, sub_shape=10),
        Tone("Tin Shards", (W.NOISE, W.FM), 7200, .09, timbre=(94, 112), pitches=(0, 19), balance=24, noise=14, sub_shape=9),
        Tone("Rubble Snare", (W.TRI, W.NOISE), 3100, .14, timbre=(12, 68), pitches=(-12, 0), balance=78, noise=32),
        Tone("Glass Knock", (W.FM, W.PULSE), 4600, .22, timbre=(85, 23), pitches=(0, 7), operator=M.RING),
        Tone("Air Cylinder", (W.NOISE, W.CZ_RESO), 2200, .35, timbre=(24, 51), balance=78, noise=16, sub_shape=8),
        Tone("Timber Pop", (W.CRUSHED, W.TRI), 1450, .25, timbre=(42, 18), pitches=(-12, 0), balance=30, sub=20, sub_shape=10),
    ],
    "Experimental": [
        Tone("Fractured Glyph", (W.CHIPS, W.CZ_SYNC), 2400, .38, timbre=(93, 42), operator=M.XOR),
        Tone("Parallax Teeth", (W.DIRTY_PWM, W.FM), 1900, .30, timbre=(78, 60), pitches=(0, 7), operator=M.BITS),
        Tone("Spectral Knot", (W.TABLE11, W.TABLE3), 2800, .27, timbre=(100, 19), pitches=(0, 12), operator=M.PING4),
        Tone("Rusted Logic", (W.CZ_RESO, W.PULSE), 1250, .42, timbre=(51, 26), operator=M.FOLD),
        Tone("Flux Shards", (W.CRUSHED, W.CHIPS), 4600, .14, timbre=(96, 28), pitches=(0, 7), operator=M.CRUSH8),
        Tone("Hollow Glyph", (W.VOWEL, W.CZ_SYNC), 2300, .31, timbre=(15, 76), balance=67, operator=M.SYNC),
    ],
    "Sound effects": [
        Tone("Comet Wake", (W.NOISE, W.CZ_SYNC), 3100, .39, timbre=(76, 18), pitches=(0, 12), balance=32, noise=21),
        Tone("Signal Bloom", (W.FM, W.TABLE12), 1500, .40, timbre=(21, 54), pitches=(-12, 0), effect=6),
        Tone("Thermal Haze", (W.NOISE, W.TABLE2), 1250, .28, timbre=(60, 33), balance=40, noise=13),
        Tone("Helix Beacon", (W.CZ_RESO, W.PULSE), 2200, .36, timbre=(88, 52), pitches=(0, 12)),
        Tone("Electric Mist", (W.TABLE8, W.NOISE), 2700, .13, timbre=(45, 96), balance=54, noise=26, effect=6),
        Tone("Orbital Debris", (W.CHIPS, W.FM), 3900, .23, timbre=(83, 105), pitches=(0, 19), operator=M.XOR),
    ],
}

# Distinct musical treatments rather than random parameter perturbations.
TREATMENTS = {
    "Bass": ("Foundation", "Punch", "Weight", "Motion"),
    "Leads": ("Clear", "Portamento", "Harmony", "Vibrato"),
    "Sequences": ("Pulse", "Offbeat", "Octave", "Broken"),
    "Arpeggios": ("Rise", "Fall", "Pendulum", "Scatter"),
    "Drones": ("Still", "Fifth", "Undulation", "Overtones"),
    "Pads and Duo sounds": ("Velvet", "Octaves", "Shimmer", "Duo"),
    "FM and metallic textures": ("Strike", "Bell", "Ring", "Swell"),
    "Percussion": ("Snap", "Thud", "Click", "Tail"),
    "Experimental": ("Circuit", "Alternation", "Folded", "Drift"),
    "Sound effects": ("Approach", "Fall", "Pulse", "Vapor"),
}

ENVELOPES = {
    "Bass": ((0, 44, 20, 32), (1, 38, 106, 34)),
    "Leads": ((0, 52, 60, 48), (4, 56, 108, 48)),
    "Sequences": ((0, 27, 7, 24), (0, 30, 76, 26)),
    "Arpeggios": ((0, 36, 20, 34), (2, 45, 68, 40)),
    "Drones": ((60, 76, 82, 70), (57, 78, 112, 78)),
    "Pads and Duo sounds": ((46, 64, 62, 65), (43, 73, 100, 74)),
    "FM and metallic textures": ((0, 44, 14, 58), (0, 50, 52, 62)),
    "Percussion": ((0, 26, 0, 24), (0, 34, 0, 34)),
    "Experimental": ((9, 51, 48, 43), (6, 55, 85, 52)),
    "Sound effects": ((32, 63, 26, 63), (25, 65, 50, 64)),
}

# Independently authored eight family motifs. A None is a rest.
MOTIFS = [
    (0, 0, 7, None, 0, 12, 3, None),
    (0, None, 5, 0, 7, None, 2, 0),
    (0, 3, 7, 10, None, 7, 3, 2),
    (0, 12, None, 3, 0, 7, None, 10),
    (0, 5, 7, None, 12, 7, 5, 2),
    (0, None, 0, 3, None, 7, 10, 7),
    (0, 2, 5, 7, 9, None, 5, 2),
    (0, 7, 12, None, 10, 5, None, 3),
]


def bounded(value, lo, hi):
    return max(lo, min(hi, value))


def envelope(params, number, values):
    for field, value in zip(("attack", "decay", "sustain", "release"), values):
        params[f"env{number}.{field}"] = bounded(value, 0, 127)


def mod(source, destination, amount):
    return source, destination, amount


def put_modulations(params, routes):
    if len(routes) > 8:
        raise ValueError("too many creative modulation routes")
    standard = [
        mod(ModSource.ENV2, Destination.VCA, 63),
        mod(ModSource.VELOCITY, Destination.VCA, 16),
        mod(ModSource.BEND, Destination.COARSE_PITCH, 24),
        mod(ModSource.WHEEL, Destination.CUTOFF, 8),
    ]
    for row, (source, destination, amount) in enumerate(
        list(routes) + [(0, 0, 0)] * (8 - len(routes)) + standard, 1
    ):
        params[f"mod.row{row}.source"] = int(source)
        params[f"mod.row{row}.destination"] = int(destination)
        params[f"mod.row{row}.amount"] = amount


def sequence_for(family, treatment):
    notes = MOTIFS[family]
    if treatment == 1:
        notes = (None,) + notes[:-1]
    elif treatment == 2:
        notes = tuple(n if n is None or i % 3 else n + 12 for i, n in enumerate(notes))
    elif treatment == 3:
        notes = notes[:5] + (None,) + tuple(reversed(notes)) + (7, None)
    result = []
    for i, offset in enumerate(notes):
        note = 48 + (0 if offset is None else offset)
        gate = 0 if offset is None else 0x80
        velocity = (0x70, 0x40, 0x60, 0x50)[(i + treatment) % 4]
        controller = (i * 3 + family * 2 + treatment * 5) % 16
        tie = 0x80 if offset is not None and treatment == 3 and i % 5 == 3 else 0
        result.append((note | gate) | ((velocity | controller | tie) << 8))
    return result


def make_preset(category, tone, family, treatment):
    p = {
        "master.level": .58,
        "osc1.shape": int(tone.waves[0]), "osc1.parameter": tone.timbre[0],
        "osc1.range": tone.pitches[0], "osc1.option": int(tone.operator),
        "osc2.shape": int(tone.waves[1]), "osc2.parameter": tone.timbre[1],
        "osc2.range": tone.pitches[1], "osc2.option": 9,
        "mix.balance": tone.balance, "mix.sub": tone.sub, "mix.noise": tone.noise,
        "mix.subShape": tone.sub_shape,
        "filter_cutoff": tone.cutoff, "filter_resonance": tone.resonance,
        "filter_key_tracking": .50, "filter.shruthi_env": 25, "filter.shruthi_lfo": 0,
        "lfo1.waveform": 0, "lfo1.rate": 34 + family * 3, "lfo1.attack": 0,
        "lfo1.retrigger": 0, "lfo2.waveform": 0, "lfo2.rate": 19 + family * 2,
        "lfo2.attack": 0, "lfo2.retrigger": 0,
        "perf.portamento": 0, "perf.legato": 0,
        "dsp.fx": tone.effect, "dsp.param1": 47, "dsp.param2": 14,
        "mix.postMixer": -2.0,
    }
    modulation = []
    seq = []
    a, b = ENVELOPES[category]
    envelope(p, 1, a)
    envelope(p, 2, b)

    if category == "Bass":
        p.update({"filter.shruthi_env": 36, "filter_key_tracking": .38})
        if treatment == 1:
            p.update({"filter_cutoff": round(tone.cutoff * .78), "filter.shruthi_env": 51,
                      "filter_resonance": bounded(tone.resonance + .12, 0, .7)})
            envelope(p, 1, (0, 25, 0, 18))
            envelope(p, 2, (0, 34, 64, 24))
        elif treatment == 2:
            p.update({"mix.sub": bounded(tone.sub + 32, 0, 108), "osc2.range": -12,
                      "mix.balance": 40, "filter_cutoff": round(tone.cutoff * .65)})
            envelope(p, 2, (3, 53, 117, 41))
        elif treatment == 3:
            p.update({"lfo1.waveform": (0, 3, 2)[family % 3], "lfo1.rate": 46 + family * 5,
                      "osc2.parameter": bounded(tone.timbre[1] + 22, 0, 127)})
            modulation += [mod(ModSource.LFO1, Destination.CUTOFF, 21),
                           mod(ModSource.LFO2, Destination.OSC2_TIMBRE, 16)]
    elif category == "Leads":
        p.update({"filter.shruthi_env": 28, "filter_key_tracking": .66})
        if treatment == 1:
            p.update({"perf.portamento": 30 + family * 3, "perf.legato": 1,
                      "osc2.option": 17, "filter_cutoff": round(tone.cutoff * .8)})
            envelope(p, 2, (2, 64, 117, 55))
        elif treatment == 2:
            p.update({"osc2.range": 7 if family % 2 == 0 else 12, "mix.balance": 69,
                      "osc2.option": 3, "filter_cutoff": round(tone.cutoff * 1.28)})
            modulation.append(mod(ModSource.VELOCITY, Destination.OSC2_TIMBRE, 15))
        elif treatment == 3:
            p.update({"lfo1.rate": 59 + family * 2, "lfo1.attack": 25,
                      "dsp.fx": 6, "dsp.param1": 52, "dsp.param2": 12})
            modulation += [mod(ModSource.LFO1, Destination.FINE_PITCH, 8),
                           mod(ModSource.LFO2, Destination.OSC1_TIMBRE, 22)]
    elif category == "Sequences":
        p.update({"seq.mode": 2, "seq.clockMode": 0, "seq.tempo": 106 + family * 5 + treatment * 4,
                  "seq.swing": (0, 31, 8, 24)[treatment], "seq.gate": (61, 43, 80, 38)[treatment],
                  "arp.gate": (7, 7, 5, 8)[treatment], "filter.shruthi_env": 38})
        seq = sequence_for(family, treatment)
        modulation += [mod(ModSource.SEQUENCE, Destination.CUTOFF, 14 + treatment * 3),
                       mod(ModSource.VELOCITY, Destination.OSC2_TIMBRE, 12)]
        if treatment == 2:
            p["osc2.range"] = 12
            p["filter_cutoff"] = round(tone.cutoff * 1.24)
        elif treatment == 3:
            p.update({"dsp.fx": 6, "dsp.param1": 38, "dsp.param2": 11})
    elif category == "Arpeggios":
        p.update({"seq.mode": 1, "seq.clockMode": 0, "seq.tempo": 108 + family * 5 + treatment * 3,
                  "arp.direction": (0, 1, 2, 3)[treatment], "arp.octaves": (1, 2, 2, 3)[treatment],
                  "arp.pattern": (family + 1 + treatment * 3) % 14 + 1,
                  "arp.gate": (7, 5, 7, 8)[treatment], "seq.gate": (58, 46, 75, 54)[treatment]})
        if treatment == 2:
            p.update({"osc2.range": 12, "mix.balance": 65, "filter_cutoff": round(tone.cutoff * 1.2)})
        if treatment == 3:
            modulation.append(mod(ModSource.RANDOM, Destination.OSC1_TIMBRE, 19))
            p.update({"dsp.fx": 6, "dsp.param2": 14})
    elif category == "Drones":
        p.update({"master.level": .55, "filter.shruthi_env": 17,
                  "lfo1.rate": 13 + family * 3, "lfo2.rate": 7 + family * 2})
        modulation.append(mod(ModSource.LFO1, Destination.OSC1_TIMBRE, 21))
        if treatment == 1:
            p.update({"osc2.range": tone.pitches[0] + 7, "osc2.option": 19, "mix.balance": 68})
            modulation.append(mod(ModSource.LFO2, Destination.FINE_PITCH, 7))
        elif treatment == 2:
            p.update({"lfo1.waveform": 3, "filter_cutoff": round(tone.cutoff * .8)})
            modulation += [mod(ModSource.LFO1, Destination.CUTOFF, 23),
                           mod(ModSource.LFO2, Destination.BALANCE, 20)]
        elif treatment == 3:
            p.update({"osc2.range": tone.pitches[0] + 19, "mix.balance": 36,
                      "dsp.fx": 6, "dsp.param1": 71, "dsp.param2": 16})
            modulation.append(mod(ModSource.LFO2, Destination.OSC2_TIMBRE, 26))
    elif category == "Pads and Duo sounds":
        p.update({"master.level": .56, "filter.shruthi_env": 18, "lfo1.rate": 24 + family * 2})
        modulation.append(mod(ModSource.LFO1, Destination.OSC1_TIMBRE, 16))
        if treatment == 1:
            p.update({"osc2.range": 12, "osc2.option": 14, "mix.balance": 62,
                      "filter_cutoff": round(tone.cutoff * .82)})
            envelope(p, 2, (26, 68, 95, 78))
        elif treatment == 2:
            p.update({"dsp.fx": 6, "dsp.param1": 64, "dsp.param2": 18,
                      "filter_cutoff": round(tone.cutoff * 1.23)})
            modulation += [mod(ModSource.LFO2, Destination.OSC2_TIMBRE, 22),
                           mod(ModSource.LFO2, Destination.FINE_PITCH, 8)]
        elif treatment == 3:
            p.update({"osc1.option": int(Mix.DUO), "osc2.range": 7, "osc2.option": 5,
                      "mix.balance": 73, "filter_cutoff": round(tone.cutoff * 1.1)})
            envelope(p, 2, (36, 60, 112, 66))
    elif category == "FM and metallic textures":
        p.update({"master.level": .54, "filter.shruthi_env": 23})
        modulation.append(mod(ModSource.ENV1, Destination.OSC1_TIMBRE, 28))
        if treatment == 1:
            envelope(p, 1, (0, 63, 0, 43))
            envelope(p, 2, (0, 67, 18, 83))
            p["osc2.range"] = 12
        elif treatment == 2:
            p.update({"osc1.option": int(Mix.RING), "osc2.range": 7 + (family % 2) * 5,
                      "mix.balance": 71, "filter_cutoff": round(tone.cutoff * .66)})
            modulation.append(mod(ModSource.VELOCITY, Destination.OSC2_TIMBRE, 21))
        elif treatment == 3:
            envelope(p, 2, (34, 76, 84, 66))
            p.update({"lfo1.rate": 19 + family * 4, "dsp.fx": 6, "dsp.param2": 13})
            modulation.append(mod(ModSource.LFO1, Destination.OSC2_TIMBRE, 24))
    elif category == "Percussion":
        p.update({"master.level": .57, "filter.shruthi_env": 43, "filter_key_tracking": .27})
        modulation.append(mod(ModSource.ENV1, Destination.COARSE_PITCH, 9 + family * 2))
        if treatment == 1:
            p.update({"filter_cutoff": round(tone.cutoff * .57), "mix.sub": bounded(tone.sub + 25, 0, 79)})
            envelope(p, 2, (0, 45, 0, 44))
        elif treatment == 2:
            p.update({"mix.subShape": 6 + family % 5, "mix.sub": bounded(tone.sub + 23, 0, 82),
                      "filter_cutoff": round(tone.cutoff * 1.4)})
            envelope(p, 1, (0, 15, 0, 12))
            envelope(p, 2, (0, 22, 0, 20))
            modulation[0] = mod(ModSource.ENV1, Destination.COARSE_PITCH, 19)
        elif treatment == 3:
            p.update({"mix.noise": bounded(tone.noise + 14, 0, 68), "dsp.fx": 6,
                      "dsp.param1": 41, "dsp.param2": 14})
            envelope(p, 2, (0, 53, 0, 52))
    elif category == "Experimental":
        p.update({"master.level": .49, "filter.shruthi_env": 20, "mix.postMixer": -4.0})
        modulation += [mod(ModSource.LFO1, Destination.OSC1_TIMBRE, 20),
                       mod(ModSource.LFO2, Destination.OSC2_TIMBRE, 23)]
        if treatment == 1:
            p.update({"osc1.option": int(Mix.PING2 if family % 2 == 0 else Mix.PING8),
                      "osc2.range": 12, "lfo1.waveform": 1, "lfo1.rate": 73})
            modulation.append(mod(ModSource.LFO1, Destination.CUTOFF, 18))
        elif treatment == 2:
            p.update({"osc1.option": int(Mix.FOLD), "dsp.fx": 2, "dsp.param1": 41,
                      "dsp.param2": 10, "filter_cutoff": round(tone.cutoff * .77)})
            modulation.append(mod(ModSource.ENV1, Destination.OSC1_TIMBRE, 24))
        elif treatment == 3:
            p.update({"lfo1.waveform": 2, "lfo1.rate": 31 + family * 5, "lfo2.rate": 11,
                      "dsp.fx": 6, "dsp.param2": 15})
            modulation += [mod(ModSource.LFO2, Destination.FINE_PITCH, 12),
                           mod(ModSource.LFO1, Destination.BALANCE, 28)]
    elif category == "Sound effects":
        p.update({"master.level": .51, "filter.shruthi_env": 28, "lfo1.rate": 29 + family * 4})
        modulation.append(mod(ModSource.LFO1, Destination.CUTOFF, 19))
        if treatment == 1:
            envelope(p, 1, (0, 67, 0, 58))
            envelope(p, 2, (0, 70, 10, 75))
            modulation.append(mod(ModSource.ENV1, Destination.COARSE_PITCH, 22))
        elif treatment == 2:
            p.update({"lfo1.waveform": 1, "lfo1.rate": 75, "dsp.fx": 6, "dsp.param2": 19})
            modulation += [mod(ModSource.LFO1, Destination.VCA, 21),
                           mod(ModSource.LFO2, Destination.OSC1_TIMBRE, 31)]
        elif treatment == 3:
            envelope(p, 2, (57, 85, 50, 84))
            p.update({"mix.noise": bounded(tone.noise + 19, 0, 78), "lfo1.waveform": 2,
                      "lfo1.rate": 16, "osc2.range": 19, "dsp.fx": 6, "dsp.param2": 15})
            modulation.append(mod(ModSource.LFO2, Destination.BALANCE, 26))
    else:
        raise ValueError(category)

    put_modulations(p, modulation)
    suffix = TREATMENTS[category][treatment]
    name = f"{tone.name} {suffix}"
    identifier = "original-" + re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    # Identity of the complete authored values and musical pattern.
    fingerprint = hashlib.sha256(json.dumps([p, seq], sort_keys=True).encode()).hexdigest()
    return {"id": identifier, "name": name, "author": "MontroneDSP",
            "category": category, "parameters": p, "sequence": seq,
            "state_sha256": fingerprint}


def generate():
    records = [
        make_preset(category, tone, family, treatment)
        for category, tones in DESIGNS.items()
        for family, tone in enumerate(tones)
        for treatment in range(4)
    ]
    for key in ("id", "name", "state_sha256"):
        if len({record[key] for record in records}) != len(records):
            raise ValueError(f"duplicate {key}")
    return records


def write_header(records, path):
    lines = [
        "// SPDX-FileCopyrightText: 2026 MontroneDSP",
        "// SPDX-License-Identifier: GPL-3.0-or-later",
        "// Generated by Tools/generate_original_factory_presets.py.",
        "#pragma once", "", '#include "Plugin/ApvtsFactoryPresetData.h"',
        "#include <array>", "", "namespace swaraxt {", "",
        "struct OriginalFactoryPreset {",
        "    const char* id;", "    const char* name;", "    const char* category;",
        "    const ApvtsFactoryParam* params;", "    std::size_t paramCount;",
        "    std::array<std::uint16_t, 16> sequence;", "    std::uint8_t sequenceLength;",
        "};", "",
    ]
    for index, record in enumerate(records):
        lines.append(f"inline constexpr ApvtsFactoryParam kOriginalParams{index}[] = {{")
        for key, value in sorted(record["parameters"].items()):
            lines.append(f'    {{ "{key}", {value} }},')
        lines.extend(["};", ""])
    lines.append("inline constexpr OriginalFactoryPreset kOriginalPresets[] = {")
    for index, record in enumerate(records):
        seq = record["sequence"]
        packed = ", ".join(f"0x{value:04x}" for value in seq)
        lines.append(f'    {{ "{record["id"]}", "{record["name"]}", "{record["category"]}",')
        lines.append(f"      kOriginalParams{index}, sizeof(kOriginalParams{index}) / sizeof(ApvtsFactoryParam),")
        lines.append(f"      {{ {packed} }}, {len(seq)} }},")
    lines.extend(["};", "", "inline constexpr std::size_t kOriginalPresetCount =",
                  "    sizeof(kOriginalPresets) / sizeof(OriginalFactoryPreset);", "",
                  "}  // namespace swaraxt", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--header", required=True, type=Path)
    parser.add_argument("--manifest", required=True, type=Path)
    args = parser.parse_args()
    records = generate()
    write_header(records, args.header)
    args.manifest.write_text(json.dumps({
        "author": "MontroneDSP", "license": "GPL-3.0-or-later",
        "method": "independent musical recipes", "presets": records,
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(records)} original presets.")


if __name__ == "__main__":
    main()
