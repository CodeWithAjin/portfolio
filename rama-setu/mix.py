"""Sound for The Line in the Sea: English narration + score + foley on one 69 s timeline (TREATMENT.md, cue map).

80 bpm, 4/4, one bar = 3 s. Cues come from events.json (exported by the page) and voice/cues.json (narration timing).
Voice compressed, music ~10 dB (RMS) under it, carved at 300 Hz-4 kHz and ducked under each line; two silences (27.0, 55.5).

usage (library root): LIB=<library> .venv/bin/python <project>/mix.py      writes out/mix-full.wav
"""
import json, os, sys, time
_T0 = time.time()
def log(m): print(f'[{time.time() - _T0:6.1f}s] {m}', flush=True)
import numpy as np, soundfile as sf, soxr
LIB = os.environ['LIB']
sys.path.insert(0, LIB)
from core.audio import sampler as S
from core.audio.sfx import SR, bp, lp, hp, add, compress, limit, click, whoosh, thump

HERE = os.path.dirname(os.path.abspath(__file__))
D = json.load(open(os.path.join(HERE, 'events.json')))
FULL = float(D['dur']); EV = D['ev']
CUES = json.load(open(os.path.join(HERE, 'voice', 'cues.json')))
N = int(FULL * SR) + SR
tt = np.arange(N) / SR
rng = np.random.default_rng(23)
BEAT = 60 / 80; BAR = 4 * BEAT
evs = lambda k: [e for e in EV if e['type'] == k]
T = lambda k: evs(k)[0]['t']


def env_lin(points):
    ts, vs = zip(*points); return np.interp(tt, ts, vs)


def st(x): return np.stack([x, np.roll(x, 1733)], 1)


mix = np.zeros((N, 2)); music = np.zeros((N, 2))

# ---------------- ambience ----------------
# thin high air that thickens as the camera comes down; the sea under every low shot; dry wind on the drained strait
air = bp(rng.standard_normal(N), 900, 7000, 2) * env_lin([(0, 0), (.4, .012), (6, .012), (9, .02), (14.6, .02), (16, .008), (27, .006), (30, .016), (46, .016), (49.4, .016), (49.5, .006), (FULL, .006)])
sea = lp(bp(rng.standard_normal(N), 110, 900, 1), 650) * env_lin([(0, 0), (.5, .03), (6.2, .03), (9, .008), (15, .01), (16.6, .045), (26.8, .035), (28.5, .006), (30, 0), (44.5, 0), (46, .008), (49.5, .02), (54, .03), (57.6, .03), (FULL - 1, .026), (FULL, 0)])
swell_m = (.5 + .5 * np.sin(2 * np.pi * tt / 5.3)) ** 2
sea = sea * (.6 + .4 * swell_m)
wind = bp(rng.standard_normal(N), 180, 2400, 2) * env_lin([(0, 0), (34.0, 0), (35.6, .03), (38.6, .03), (40.5, 0), (FULL, 0)])
wind *= .7 + .3 * np.sin(2 * np.pi * tt / 3.7) ** 2
hush = lp(rng.standard_normal(N), 240, 2) * env_lin([(0, 0), (27.0, 0), (27.8, .03), (28.4, .012), (30.0, .012), (31.5, 0), (FULL, 0)])     # the hush before the turn
for x in (air, sea, wind, hush): mix += st(x)

# ---------------- score (D minor, 80 bpm) ----------------
ev = []
CH = {'Dm': [38, 45, 50, 53, 57, 62], 'Bb': [34, 41, 46, 50, 53, 58], 'C': [36, 43, 48, 52, 55, 60], 'F': [41, 48, 53, 57, 60, 65], 'Gm': [43, 50, 55, 58, 62, 67]}
bar = lambda b: (b - 1) * BAR
# A dawn (bars 1-3): low pedal, a high bowed shimmer; the plucked pulse enters on bar 2
ev += [(0.0, 'cellos', 'D2', 9.0, .32, 0, .28), (0.3, 'vibraphone_bowed', 'A5', 5.5, .32, -.3, .24), (3.2, 'vibraphone_bowed', 'E5', 5.5, .3, .3, .2)]
for e in evs('point'): ev.append((e['t'], 'glockenspiel', 'A6' if e['t'] < 10 else 'D6', 1.6, .34, .25, .3))
for e in evs('pin'): ev.append((e['t'], 'hand_chimes', 'A5', 2.4, .48, .3, .5))
PULSE = {2: 'Dm', 3: 'Bb', 4: 'Dm', 5: 'Bb', 6: 'C', 7: 'Dm', 8: 'Bb', 9: 'F', 17: 'Bb', 18: 'C'}
for b, ch in PULSE.items():
    c = CH[ch]
    for q in range(4):
        tq = bar(b) + q * BEAT
        if b == 17 and tq < T('hardcut') - .05: continue          # bar 17: the pulse returns on the hard cut
        ev.append((tq, 'contrabass_pizz', c[0] if q % 2 == 0 else c[1], .55, .5 if q == 0 else .38, -.05, .55))
    if b >= 4: ev.append((bar(b), 'frame_drum', 'large_muted', None, .4, 0, .48))
# C the crossing (bars 6-9): cello spiccato eighths under the low flight
for b in (6, 7, 8, 9):
    c = CH[PULSE[b]]
    pat = [2, 3, 2, 4, 2, 3, 2, 3] if b % 2 else [2, 3, 4, 3, 2, 3, 2, 4]
    for i, k in enumerate(pat): ev.append((bar(b) + i * BEAT / 2, 'cellos_spic', c[k] + 12 if c[k] < 50 else c[k], .25, .3 + .1 * (i % 2 == 0), .25, .46))
# B the ignition (9.0): bowed basses, a climbing glockenspiel, a frame-drum hit
ig = T('ignite')
ev += [(ig, 'contrabass', 'D2', 2.8, .5, 0, .4), (ig, 'cellos', 'A2', 2.8, .42, -.2, .34), (ig, 'vibraphone_bowed', 'A4', 2.8, .36, -.3, .24), (ig, 'frame_drum', 'large', None, .6, 0, .72)]
for i, p in enumerate([74, 77, 81, 84, 86]): ev.append((ig + i * BEAT / 2, 'glockenspiel', p, .9, .28 + .04 * i, .35 - .17 * i, .32))
ev += [(bar(5), 'harp', 'D3', 2.0, .38, -.2, .36), (bar(5) + BEAT, 'harp', 'A3', 2.0, .34, 0, .3)]
for e in evs('harp'):                                             # the tradition caption: a rising harp figure
    for i, p in enumerate([62, 65, 69, 74, 77]): ev.append((e['t'] + i * .09, 'harp', p, 2.2, .42, -.3 + .15 * i, .45))
# D the turn: half a bar of near-silence (27.0), then the sea drains (30.0): the music is a pedal and slow bowed notes
ev += [(27.0, 'contrabass', 'D1', 3.0, .34, 0, .3)]
dr = T('drain')
ev += [(dr, 'contrabass', 'D1', 6.0, .44, 0, .4), (dr, 'cellos', 'D2', 6.0, .32, 0, .26), (dr + 1.5, 'vibraphone_bowed', 'F5', 4.5, .3, .3, .2),
       (dr + 3.0, 'vibraphone_bowed', 'C5', 3.0, .3, -.3, .18), (dr + 4.5, 'vibraphone_bowed', 'A4', 3.0, .3, 0, .18)]
hn = T('horn')                                                    # dry land: a horn swell under the bare strait
ev += [(hn, 'horn', 'F3', 3.0, .42, -.1, .32), (hn, 'horn', 'A#3', 3.0, .38, .1, .28), (hn, 'cellos', 'A#1', 3.0, .34, 0, .26)]
for e in evs('dry'): ev.append((e['t'], 'glockenspiel', 'D6', 1.6, .3, .3, .26))
rt = T('return')                                                  # the sea returns: strings rise bar by bar
for i, (ch, p) in enumerate([('C', 'C3'), ('Dm', 'D3'), ('F', 'F3')]):
    c = CH[ch]; t0 = rt + i * BAR
    ev += [(t0, 'cellos', p, 3.0, .34 + .05 * i, -.2, .3), (t0, 'contrabass', c[0], 3.0, .36, 0, .3), (t0, 'vibraphone_bowed', c[4] + 12, 3.0, .26 + .03 * i, .3, .18)]
    for j, k in enumerate([1, 2, 3, 4, 3, 2]): ev.append((t0 + j * BEAT / 2, 'harp', c[k] + 12, 1.2, .26 + .03 * i, -.2 + .08 * j, .3))
rg = T('reglow')                                                  # the shoals come back: a chime run along the line
for i, p in enumerate([86, 84, 81, 77, 74]): ev.append((rg + i * .32, 'hand_chimes', p, 1.8, .36, .4 - .2 * i, .36))
# E the hard cut (49.5): a low hit, the pulse returns; one tick per channel; a low note on 1480
hc = T('hardcut')
ev += [(hc, 'frame_drum', 'large', None, .62, 0, .75), (hc, 'timpani', 'D3', 1.6, .44, 0, .48)]
yr = T('year'); ev += [(yr, 'contrabass_pizz', 'D2', 1.5, .58, 0, .62), (yr, 'vibraphone_bowed', 'D5', 3.0, .26, -.2, .16)]
# F the held number (56.25) after a silence (55.5): horn and pedal, a harp chord, then the line fades to its point
fn = T('final')
for i, p in enumerate([38, 50, 57, 62, 65, 69, 74]): ev.append((fn + i * .035, 'harp', p, 3.6, .48, -.3 + i * .1, .5))
ev += [(fn, 'horn', 'D3', 4.5, .42, -.1, .32), (fn, 'horn', 'A3', 4.5, .38, .1, .28), (fn, 'cellos', 'D2', 6.0, .34, 0, .28), (fn, 'vibraphone_bowed', 'E5', 4.0, .3, .2, .2)]
for b, ch in [(20, 'Bb'), (21, 'F'), (22, 'Dm')]:
    c = CH[ch]; t0 = bar(b) + .75
    for i, k in enumerate([1, 2, 3, 4, 3, 2, 3, 4]): ev.append((t0 + i * BEAT / 2, 'harp', c[k] + 12, 1.4, .28, -.25 + .07 * i, .34))
    ev.append((t0, 'contrabass', c[0], 3.0, .34, 0, .28))
lt = T('last'); ev += [(lt, 'vibraphone_bowed', 'D5', FULL - lt, .3, -.2, .2), (lt, 'vibraphone_bowed', 'A5', FULL - lt, .26, .2, .16),
                       (lt, 'cellos', 'D2', FULL - lt, .3, 0, .22), (lt, 'glockenspiel', 'A6', 2.4, .3, .3, .28)]
log(f'score: {len(ev)} notes'); S.seed(5)
sc = S.render(ev, dur=FULL + 1, master=False)[:N]; log('score rendered')
f0 = 36.71                                                        # low D sine pedal with 2nd and 3rd harmonics
drone = np.sin(2 * np.pi * f0 * tt) + .45 * np.sin(4 * np.pi * f0 * tt) + .22 * np.sin(6 * np.pi * f0 * tt)
drone *= env_lin([(0, 0), (.6, .02), (8.8, .026), (9.0, .045), (15, .03), (27, .03), (27.2, .036), (30, .04), (44.5, .04), (49.4, .03), (55.4, .03), (55.5, .0), (56.2, 0), (56.3, .04), (FULL, .02)])
sc += st(drone)
sw = bp(rng.standard_normal(N), 300, 3000, 1); swell = np.zeros(N)
for a, b in [(7.6, 9.0), (28.6, 30.0), (48.4, 49.5)]: swell += np.clip((tt - a) / (b - a), 0, 1) ** 3 * (tt < b)
sc += st(sw * swell * .045)
sc *= env_lin([(0, 1), (27.0, 1), (27.05, .35), (29.6, .35), (30.0, 1), (55.45, 1), (55.5, .0), (56.2, 0), (56.25, 1), (FULL, 1)])[:, None]
sc = np.stack([hp(sc[:, c], 32, 2) for c in range(2)], 1)
sc = S.room(sc, size=.6, mix=.24)
music += sc; log('room done')

# ---------------- foley tied to the picture ----------------
for e in EV:
    k, t = e['type'], e['t']
    if k == 'crane' or k == 'whoosh' or k == 'glide': add(mix, lp(whoosh(1.8, 1.0), 1700) * .07, t, 1, 0)
    elif k == 'low': add(mix, lp(whoosh(1.5, .9), 1200) * .06, t, 1, -.2)
    elif k == 'ignite':                                           # sub thump + electric shimmer
        add(mix, thump(1.0, 50) * .24, t, 1, 0)
        n = int(2.6 * SR); x = np.arange(n) / SR
        buzz = bp(np.sin(2 * np.pi * 110 * x) + .5 * np.sin(2 * np.pi * 220.7 * x) + .3 * rng.standard_normal(n), 150, 2600, 1) * np.exp(-x / .9) * np.minimum(1, x / .05)
        add(mix, buzz * .032, t, 1, .15)
    elif k == 'ruler':
        for i in range(6): add(mix, hp(click(pitch=1.1 + .08 * i, v=1.0), 1800) * .04, t + i * .12, 1, -.25 + .1 * i)
    elif k == 'tick':
        for d in (0, .07): add(mix, hp(click(pitch=.95, v=1.0), 1300) * .07, t + d, 1, .25 - .1 * e.get('i', 0))
    elif k == 'drain':                                            # the water pulls away: a long low tearing sweep
        n = int(5.5 * SR); x = np.arange(n) / SR
        tear = bp(rng.standard_normal(n), 60, 700, 2) * np.sin(np.pi * np.clip(x / 5.5, 0, 1)) ** 1.2
        add(mix, tear * .12, t, 1, 0); add(mix, thump(.9, 40) * .16, t, 1, 0)
    elif k == 'return':                                           # the sea comes back in: a rising wash
        n = int(5.5 * SR); x = np.arange(n) / SR
        wash = lp(bp(rng.standard_normal(n), 120, 1800, 1), 1400) * np.clip(x / 5.0, 0, 1) ** 1.6 * np.exp(-np.clip(x - 5.0, 0, 9) / .3)
        add(mix, wash * .1, t, 1, 0)
    elif k == 'reglow':
        n = int(2.4 * SR); x = np.arange(n) / SR
        sh = bp(np.sin(2 * np.pi * 220 * x) + .3 * rng.standard_normal(n), 300, 3000, 1) * np.sin(np.pi * np.clip(x / 2.4, 0, 1)) ** 2
        add(mix, sh * .018, t, 1, -.1)
    elif k == 'hardcut': add(mix, lp(whoosh(.5, 1.0), 3000) * .08, t - .02, 1, 0)

log('foley done')
# carve the voice band out of the music, then duck it under every line
mid = np.stack([bp(music[:, c], 300, 4000, 2) for c in range(2)], 1)
music = music - mid * (1 - 10 ** (-4 / 20))

# ---------------- narration ----------------
voice = np.zeros(N); active = np.zeros(N)
for c in CUES:
    x, sr = sf.read(os.path.join(HERE, 'out', 'voice', c['id'] + '.wav'), dtype='float64')
    if x.ndim > 1: x = x.mean(1)
    if sr != SR: x = soxr.resample(x, sr, SR)
    i = int(c['t0'] * SR); j = min(N, i + len(x)); voice[i:j] += x[:j - i]; active[i:j] = 1
voice = hp(voice, 80, 2)
voice = compress(voice, thr=.18, ratio=3.0); log('voice compressed')
from scipy.ndimage import uniform_filter1d
duck = uniform_filter1d(active, int(.25 * SR), mode='constant')
duck = 1 - .45 * np.clip(duck * 1.4, 0, 1)
music = music * duck[:, None]
mix = mix * (1 - .4 * np.clip(uniform_filter1d(active, int(.3 * SR), mode='constant') * 1.4, 0, 1))[:, None]   # ambience and foley step back ~4.5 dB under every line
vr = np.sqrt((voice[active > 0] ** 2).mean()); voice *= .16 / vr
mr = np.sqrt((music[active > 0] ** 2).mean()); music *= (.16 * 10 ** (-10 / 20)) / mr
fx_r = np.sqrt((mix[active > 0] ** 2).mean()); mix *= min(1.0, (.16 * 10 ** (-12 / 20)) / max(fx_r, 1e-9))
mix += music + np.stack([voice, voice], 1)

out = mix[:int(FULL * SR)].copy()
nf = int(1.2 * SR); out[-nf:] *= np.linspace(1, 0, nf)[:, None] ** 1.5
out = np.stack([compress(out[:, 0], thr=.35, ratio=2.0), compress(out[:, 1], thr=.35, ratio=2.0)], 1)
log('master compressed')
out = np.stack([limit(out[:, 0]), limit(out[:, 1])], 1)
os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
sf.write(os.path.join(HERE, 'out', 'mix-full.wav'), out.astype(np.float32), SR)
used = ['vibraphone_bowed', 'contrabass_pizz', 'cellos_spic', 'contrabass', 'cellos', 'glockenspiel', 'harp', 'hand_chimes', 'frame_drum', 'timpani', 'horn']
cr = S.credits(used)
open(os.path.join(HERE, 'out', 'instruments.txt'), 'w').write('\n'.join(cr) if isinstance(cr, list) else str(cr))
vo_db = 20 * np.log10(np.sqrt((voice[active > 0] ** 2).mean())); mu_db = 20 * np.log10(np.sqrt((music[active > 0] ** 2).mean()))
lowb = lp(out[:, 0], 120, 4); restb = hp(out[:, 0], 120, 4)
print(f'mix 0-{FULL}s peak {np.abs(out).max():.3f}  voice {vo_db:.1f} dB  music under voice {mu_db:.1f} dB (gap {vo_db - mu_db:.1f} dB)  low/rest {20*np.log10(np.std(lowb)/np.std(restb)):.1f} dB')
