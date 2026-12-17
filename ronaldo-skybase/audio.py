import json, wave, sys, numpy as np, os
SR = 44100
D = os.path.dirname(os.path.abspath(__file__)) + "/../tts/"

def readwav(p):
    w = wave.open(p)
    sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
    a = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768
    if ch == 2: a = a.reshape(-1, 2).mean(1)
    if sr != SR:
        x = np.arange(int(len(a) * SR / sr)) * sr / SR
        a = np.interp(x, np.arange(len(a)), a)
    # trim silence
    idx = np.where(np.abs(a) > 0.01)[0]
    return a[max(0, idx[0] - 300): idx[-1] + 1500]

lines = open(D + "lines.txt").read().strip().split("\n")
files = [f"l{i}.wav" for i in range(8)] + ["l8s.wav"]
gaps = [0.25, 0.06, 0.18, 0.18, 0.18, 0.18, 0.04, 0.35, 0.55]
t = 0; tl = []; clips = []
for i, f in enumerate(files):
    a = readwav(D + f)
    t += gaps[i]
    tl.append({"i": i, "text": lines[i], "start": round(t, 3), "end": round(t + len(a) / SR, 3)})
    clips.append((t, a)); t += len(a) / SR
total = t + 1.6
N = int(total * SR)
voice = np.zeros(N, np.float32)
for st, a in clips:
    s = int(st * SR); voice[s:s + len(a)] += a

T = np.arange(N) / SR
def env(n, a=0.002, d=0.2):
    x = np.arange(n) / SR
    return np.minimum(x / a, 1) * np.exp(-x / d)

# ---------- music (original loop, 120 bpm) ----------
bpm = 120; beat = 60 / bpm
music = np.zeros(N, np.float32)
def add(buf, st, sig, g=1.0):
    s = int(st * SR)
    if s >= N: return
    e = min(N, s + len(sig)); buf[s:e] += sig[:e - s] * g
kick_n = int(0.25 * SR); x = np.arange(kick_n) / SR
kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-x * 30)) * x) * np.exp(-x * 12)
hat = np.random.default_rng(1).normal(0, 1, int(0.05 * SR)) * env(int(0.05 * SR), 0.001, 0.012)
hat = np.diff(hat, prepend=0)
prog = [48, 43, 45, 41]  # C G Am F (midi bass)
def note(m, dur, kind="bass"):
    n = int(dur * SR); x = np.arange(n) / SR; f = 440 * 2 ** ((m - 69) / 12)
    if kind == "bass":
        s = np.sign(np.sin(2 * np.pi * f * x)) * 0.5 + np.sin(2 * np.pi * f * x) * 0.5
        return s * env(n, 0.005, 0.18)
    s = (2 * ((f * x) % 1) - 1) * 0.4 + np.sin(2 * np.pi * f * 2 * x) * 0.3
    return s * env(n, 0.004, 0.09)
end_music = tl[-1]["start"] - 0.05
nb = int(end_music / beat) + 1
mel = [72, 76, 79, 76, 74, 71, 74, 79, 72, 76, 81, 76, 77, 72, 77, 81]
for b in range(nb):
    st = b * beat
    add(music, st, kick, 0.55)
    add(music, st + beat / 2, hat, 0.18)
    ch = prog[(b // 4) % 4]
    add(music, st, note(ch, beat * 0.45), 0.16)
    add(music, st + beat / 2, note(ch + 12, beat * 0.4), 0.10)
    for k in range(2):
        add(music, st + k * beat / 2, note(mel[(b * 2 + k) % 16], beat * 0.4, "lead"), 0.045)
# fade music out before the shout
fade = np.clip((end_music - T) / 0.25, 0, 1)
music *= fade
# final hit chord
siu = tl[-1]["start"]
for m in [48, 55, 60, 64, 67, 72]:
    n = int(2.0 * SR); x = np.arange(n) / SR; f = 440 * 2 ** ((m - 69) / 12)
    add(music, siu + 0.35, (np.sin(2*np.pi*f*x) + 0.3*np.sign(np.sin(2*np.pi*f*x))) * np.exp(-x * 1.5), 0.06)
add(music, siu + 0.35, kick, 1.0)

# ---------- sfx ----------
sfx = np.zeros(N, np.float32); rng = np.random.default_rng(7)
def noise(d): return rng.normal(0, 1, int(d * SR)).astype(np.float32)
def lowpass(s, k):
    return np.convolve(s, np.ones(k) / k, mode="same")
def whoosh(st, d=0.35, g=0.25):
    n = int(d * SR); x = np.linspace(0, 1, n)
    add(sfx, st, lowpass(noise(d), 30) * np.sin(np.pi * x) ** 2 * 3, g)
def thunk(st, f=180, g=0.5):
    n = int(0.12 * SR); x = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * x * (1 - x * 2)) * np.exp(-x * 40) + lowpass(noise(0.12), 6) * np.exp(-x * 60) * 0.6
    add(sfx, st, s, g)
def chop(st, g=0.45):
    n = int(0.15 * SR); x = np.arange(n) / SR
    s = np.sin(2 * np.pi * 900 * x) * np.exp(-x * 60) * 0.5 + lowpass(noise(0.15), 3) * np.exp(-x * 45)
    add(sfx, st, s, g)
def thunder(st, g=0.5):
    d = 2.2; n = int(d * SR); x = np.arange(n) / SR
    s = lowpass(noise(d), 120) * 8 * (np.exp(-x * 1.6) * (0.6 + 0.4 * np.sin(x * 23) ** 2))
    add(sfx, st, s, g)

L = {d["i"]: d for d in tl}
ev = {"lines": tl, "total": round(total, 3)}
# scene cuts
cuts = [L[2]["start"] - 0.1, L[3]["start"] - 0.1, L[4]["start"] - 0.1, L[5]["start"] - 0.1, L[7]["start"] - 0.15]
for c in cuts: whoosh(c - 0.1)
# landing thumps (scene C)
for k in range(4): thunk(L[3]["start"] + 0.45 + k * 0.09, 90, 0.5)
# pickaxe chops
chops = []
t0 = L[4]["start"] - 0.05
while t0 < L[4]["end"] + 0.1:
    chop(t0); chops.append(round(t0, 3)); t0 += 0.3
ev["chops"] = chops
# builds
builds = []
t0 = L[5]["start"]
while t0 < L[6]["end"] + 0.05:
    thunk(t0, 220 + rng.uniform(-30, 30), 0.28); builds.append(round(t0, 3)); t0 += 0.13
ev["builds"] = builds
# storm
ev["storm"] = round(L[6]["start"] + 0.35, 3)
thunder(ev["storm"])
add(sfx, ev["storm"], lowpass(noise(total - ev["storm"]), 200) * 4, 0.12)
# siu jump
whoosh(siu - 0.25, 0.5, 0.35)
ev["siuLand"] = round(siu + 0.35, 3)
thunk(ev["siuLand"], 70, 1.0)

mix = voice * 1.0 + music * 0.8 + sfx * 0.8
mix = np.tanh(mix * 1.1) * 0.9
out = (np.clip(mix, -1, 1) * 32767).astype(np.int16)
w = wave.open(sys.argv[1], "w"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
w.writeframes(out.tobytes()); w.close()
json.dump(ev, open(sys.argv[2], "w"), indent=1)
print(json.dumps(ev)[:600])
