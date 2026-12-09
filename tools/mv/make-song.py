"""M.O.R.E — 힙합 × 하우스 × EDM 데모 음원 생성기.

반주는 numpy로 직접 합성하고, 보컬은 Windows 한국어 여성 음성(Microsoft Heami)으로
가사를 박자에 맞춰 배치한다. 결과:
  data/song.mp3, data/song.wav  — 음원
  data/lyrics.lrc               — 가사 타이밍 (자동으로 정확히 맞음)
  build/song.json               — 섹션/가사/킥 타이밍 (영상 스크립트가 사용)

실행:  .venv/Scripts/python make-song.py
"""

from __future__ import annotations

import json
import pathlib
import subprocess

import numpy as np
import scipy.io.wavfile as wavfile
import scipy.signal as sg

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = HERE / "build"
VOX = BUILD / "vox"
DATA = ROOT / "data"
FFMPEG = HERE / "node_modules" / "ffmpeg-static" / "ffmpeg.exe"

SR = 44100
BPM = 124
BEAT = 60 / BPM
BAR = 4 * BEAT
S16 = BEAT / 4
rng = np.random.default_rng(7)

# (이름, 마디 수) — 곡 구성
SECTIONS = [
    ("intro", 8),
    ("chorus1", 8),
    ("verse1", 16),
    ("build", 4),
    ("drop1", 16),
    ("verse2", 8),
    ("drop2", 8),
]
SEC_START: dict[str, int] = {}
_b = 0
for _name, _len in SECTIONS:
    SEC_START[_name] = _b
    _b += _len
TOTAL_BARS = _b
TAIL = 4.0
N = int((TOTAL_BARS * BAR + TAIL) * SR)


def bar_t(section: str, bar: float) -> float:
    """섹션 내 마디 위치 → 곡 전체 시간(초)."""
    return (SEC_START[section] + bar) * BAR


def sec_range(section: str) -> tuple[int, int]:
    return SEC_START[section], SEC_START[section] + dict(SECTIONS)[section]


# ---------------------------------------------------------------- 기본 도구
def tt(dur: float) -> np.ndarray:
    return np.arange(int(dur * SR)) / SR


def mtof(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def sos(kind: str, f, order=2):
    return sg.butter(order, f, btype=kind, fs=SR, output="sos")


def filt(x, kind, f, order=2):
    return sg.sosfilt(sos(kind, f, order), x, axis=0)


def noise(dur):
    return rng.standard_normal(int(dur * SR))


def saw(f, dur, phase=0.0):
    t = tt(dur)
    return 2 * ((f * t + phase) % 1.0) - 1


def env_adsr(n, a=0.005, d=0.1, s=0.7, r=0.05):
    e = np.ones(n) * s
    na, nd, nr = int(a * SR), int(d * SR), int(r * SR)
    na = min(na, n)
    e[:na] = np.linspace(0, 1, na, endpoint=False) if na else e[:na]
    nd2 = min(nd, n - na)
    if nd2 > 0:
        e[na : na + nd2] = np.linspace(1, s, nd2)
    nr = min(nr, n)
    if nr:
        e[n - nr :] *= np.linspace(1, 0, nr)
    return e


def pan_st(x, pan=0.0):
    """mono → stereo (pan -1..1, equal power)."""
    a = (pan + 1) * np.pi / 4
    return np.stack([x * np.cos(a), x * np.sin(a)], axis=1)


class Bus:
    def __init__(self):
        self.x = np.zeros((N, 2))

    def add(self, sig, t, gain=1.0, pan=0.0):
        if sig.ndim == 1:
            sig = pan_st(sig, pan)
        i = int(round(t * SR))
        if i >= N:
            return
        j = min(N, i + len(sig))
        self.x[i:j] += sig[: j - i] * gain


# ---------------------------------------------------------------- 드럼
def kick():
    t = tt(0.5)
    f = 46 + 120 * np.exp(-t * 32)
    y = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 6.5)
    click = filt(noise(0.006), "highpass", 2000) * 0.5
    y[: len(click)] += click
    return np.tanh(y * 1.8)


def clap():
    n = noise(0.35)
    e = np.zeros_like(n)
    t = tt(0.35)
    for k, off in enumerate([0, 0.011, 0.022]):
        e += (t >= off) * np.exp(-np.clip(t - off, 0, None) * (90 if k < 2 else 14))
    return filt(n * e, "bandpass", [900, 4200]) * 1.6


def snare():
    t = tt(0.3)
    body = np.sin(2 * np.pi * 185 * t) * np.exp(-t * 28)
    nz = filt(noise(0.3), "bandpass", [1800, 9000]) * np.exp(-t * 16)
    return (body * 0.7 + nz * 1.1) * 0.9


def hat(open_=False):
    d = 0.28 if open_ else 0.045
    t = tt(d)
    return filt(noise(d), "highpass", 7500, 4) * np.exp(-t * (11 if open_ else 95)) * 1.25


def crash():
    t = tt(2.2)
    return filt(noise(2.2), "highpass", 4500) * np.exp(-t * 2.2) * 0.6


def impact():
    t = tt(2.5)
    boom = np.sin(2 * np.pi * (38 + 40 * np.exp(-t * 8)) * t) * np.exp(-t * 2.2)
    nz = filt(noise(2.5), "lowpass", 1200) * np.exp(-t * 3)
    return np.tanh(boom * 1.5 + nz * 0.5)


def riser(dur):
    t = tt(dur)
    n = noise(dur)
    out = np.zeros_like(n)
    hop = int(0.05 * SR)
    for i in range(0, len(n), hop):
        p = i / len(n)
        fc = 300 + 9000 * p**2
        seg = n[i : i + hop * 2]
        out[i : i + len(seg)] += sg.sosfilt(sos("bandpass", [fc * 0.7, min(fc * 1.4, 20000)]), seg) * np.hanning(len(seg))
    sweep = saw(1.0, dur) * 0  # placeholder for clarity
    f = 200 * 2 ** (3 * t / dur)
    sweep = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.15
    return (out * 0.8 + sweep) * (t / dur) ** 1.5


def bass808(m, dur):
    t = tt(dur)
    f = mtof(m) * (1 + 0.6 * np.exp(-t * 40))
    y = np.sin(2 * np.pi * np.cumsum(f) / SR)
    e = np.exp(-t * 1.6) * env_adsr(len(t), 0.002, 0.01, 1, 0.04)
    return np.tanh(y * 2.2) * e * 0.6


# ---------------------------------------------------------------- 신스
def supersaw(notes, dur, cutoff=3500, attack=0.008, release=0.12, voices=7, detune=0.22):
    n = int(dur * SR)
    L = np.zeros(n)
    R = np.zeros(n)
    for m in notes:
        for v in range(voices):
            d = (v - (voices - 1) / 2) / ((voices - 1) / 2) * detune
            s = saw(mtof(m + d), dur, rng.random())
            if v % 2:
                L += s
            else:
                R += s
            if v == voices // 2:
                L += s * 0.5
                R += s * 0.5
    st = np.stack([L, R], 1) / (voices * len(notes)) * 2.2
    st = filt(st, "lowpass", cutoff, 2)
    return st * env_adsr(n, attack, 0.2, 0.85, release)[:, None]


def pluck(m, dur):
    t = tt(dur)
    y = saw(mtof(m), dur) + saw(mtof(m + 0.08), dur, 0.3) + 0.5 * np.sign(np.sin(2 * np.pi * mtof(m - 12) * t))
    # 필터 엔벨로프 대신 두 대역 크로스페이드
    bright = filt(y, "lowpass", 5000)
    dark = filt(y, "lowpass", 900)
    k = np.exp(-t * 18)
    out = bright * k + dark * (1 - k)
    return out * np.exp(-t * 5) * env_adsr(len(t), 0.002, 0.05, 1, 0.03) * 0.35


def bass_saw(m, dur):
    y = saw(mtof(m), dur) + saw(mtof(m) * 1.003, dur, 0.5)
    y = filt(y, "lowpass", 420, 2)
    sub = np.sin(2 * np.pi * mtof(m) * tt(dur))
    return (y * 0.45 + sub * 0.7) * env_adsr(len(y), 0.003, 0.08, 0.8, 0.03)


# Am – F – C – G
CHORDS = [[57, 60, 64, 69], [53, 57, 60, 65], [55, 60, 64, 67], [55, 59, 62, 67]]
ROOTS = [33, 29, 36, 31]  # A1 F1 C2 G1
# 드롭 훅 멜로디 (16분 위치, midi, 길이16)
HOOK = [
    [(0, 76, 2), (2, 76, 2), (4, 79, 2), (6, 76, 2), (8, 74, 2), (10, 72, 4), (14, 74, 2)],
    [(0, 72, 2), (2, 72, 2), (4, 74, 2), (6, 72, 2), (8, 69, 4), (12, 67, 2), (14, 69, 2)],
    [(0, 76, 2), (2, 76, 2), (4, 79, 2), (6, 76, 2), (8, 74, 2), (10, 72, 4), (14, 74, 2)],
    [(0, 72, 2), (2, 74, 2), (4, 76, 4), (8, 79, 4), (12, 81, 4)],
]


# ---------------------------------------------------------------- 보컬 (TTS)
def tts_batch(items: dict[str, tuple[int, str]]):
    """items: id -> (rate, text). 이미 있는 파일은 건너뛴다."""
    VOX.mkdir(parents=True, exist_ok=True)
    todo = {k: v for k, v in items.items() if not (VOX / f"{k}.wav").exists()}
    if not todo:
        return
    lst = BUILD / "tts.tsv"
    lst.write_text("\n".join(f"{k}\t{r}\t{txt}" for k, (r, txt) in todo.items()), encoding="utf-8")
    subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(HERE / "tts.ps1"), str(lst), str(VOX)],
        check=True,
    )


def load_vox(k: str) -> np.ndarray:
    sr, x = wavfile.read(VOX / f"{k}.wav")
    x = x.astype(np.float64) / 32768
    # 앞뒤 무음 제거
    a = np.abs(x)
    idx = np.where(a > 0.02)[0]
    if len(idx):
        x = x[max(0, idx[0] - 200) : idx[-1] + 800]
    return x


def pitch(x, semis):
    """리샘플로 음높이 변경 (보컬 찹용, 길이도 같이 변함)."""
    if semis == 0:
        return x
    r = 2 ** (semis / 12)
    n = int(len(x) / r)
    return np.interp(np.arange(n) * r, np.arange(len(x)), x)


def vocal_fx(x):
    x = filt(x, "highpass", 130)
    pres = filt(x, "bandpass", [2800, 7000])
    x = x + pres * 0.6
    x = np.tanh(x * 3.0) / np.tanh(3.0)
    return x


WORDS = {
    "w_m": (0, "엠"), "w_o": (0, "오"), "w_r": (0, "알"), "w_e": (0, "이"),
    "w_deo": (0, "더"), "w_i": (0, "아이"), "w_can": (2, "캔"), "w_doit": (1, "두 잇!"),
    "w_think": (3, "생각해"), "w_ssuk": (0, "썩!"), "w_getout": (2, "겟 아웃!"),
    "w_yeah": (0, "예!"), "w_go": (0, "렛츠 고!"),
}
# 벌스 한 줄 가사: id -> (발음용 텍스트)
LINES_TTS = {
    "l_dark": "어두운 내 미래는, 썩 겟 아웃!",
    "l_neg": "부정적인 생각, 우울한 생각",
    "l_goh": "겟 아웃 오브 히어!",
    "l_hero": "내 삶의 주인공은, 나 자신",
    "l_useless": "쓸데없는 부정한 생각은",
    "l_time": "시간 낭비 하지마, 그냥 생각해 뭘",
    "l_throne": "내 미래 꿈, 왕좌에 앉아 있는 내 모습",
    "l_useless_go": "쓸데없는 부정한 생각은, 겟 아웃!",
}


def main():
    BUILD.mkdir(exist_ok=True)
    DATA.mkdir(exist_ok=True)

    # ---- 보컬 소스 생성 (한 줄 가사는 빠르기 3단계로 만들어 두고 자리에 맞는 것을 고름)
    items = dict(WORDS)
    for k, txt in LINES_TTS.items():
        for r in (1, 3, 5):
            items[f"{k}_r{r}"] = (r, txt)
    print("🎤 보컬 합성 중 (Microsoft Heami)...")
    tts_batch(items)
    W = {k: vocal_fx(load_vox(k)) for k in WORDS}

    def line_vox(k, slot):
        for r in (1, 3, 5):
            x = load_vox(f"{k}_r{r}")
            if len(x) / SR <= slot * 0.95:
                return vocal_fx(x)
        x = load_vox(f"{k}_r5")
        return vocal_fx(pitch(x, 12 * np.log2(len(x) / SR / (slot * 0.95))))  # 마지막 수단: 빠르게

    drums, bass, synth, lead, vox, fx, vbus_send = Bus(), Bus(), Bus(), Bus(), Bus(), Bus(), Bus()
    kick_times: list[float] = []
    lyric_events: list[dict] = []  # 가사 표시용 {t, end, text}

    def lyric(t, text, dur):
        lyric_events.append({"t": round(t, 3), "end": round(t + dur, 3), "text": text})

    def put_v(x, t, gain=1.0, pan=0.0, send=0.25, double=False):
        vox.add(x, t, gain, pan)
        vbus_send.add(x, t, gain * send, pan)
        if double:
            d = pitch(x, 0.12)
            vox.add(d, t + 0.016, gain * 0.45, -0.6)
            vox.add(pitch(x, -0.12), t + 0.022, gain * 0.45, 0.6)

    # 챈트 패턴 -------------------------------------------------------
    def chant_more(t, with_deo=False):
        if with_deo:
            put_v(W["w_deo"], t - BEAT * 0.5, 0.9)
        for i, k in enumerate(["w_m", "w_o", "w_r", "w_e"]):
            put_v(W[k], t + i * BEAT, 1.0, double=True)
        return BAR

    def chant_ican(t):
        put_v(W["w_i"], t, 1.0, double=True)
        for j, s16 in enumerate([4, 6, 8, 10, 12]):
            put_v(pitch(W["w_can"], [0, 0, 2, 3, 5][j]), t + s16 * S16, 0.95, pan=[-0.3, 0.3, -0.2, 0.2, 0][j], double=True)
        put_v(W["w_doit"], t + 14 * S16, 1.0, double=True)
        return BAR + BEAT

    def chant_think(t):
        for i, b in enumerate([0, 1.5, 3]):
            put_v(pitch(W["w_think"], [0, 1, 3][i]), t + b * BEAT, 0.95, double=True)
        return BAR

    def chant_ssuk_getout(t):
        for b in (0, 4):
            put_v(W["w_ssuk"], t + b * BEAT, 1.0, double=True)
            put_v(W["w_getout"], t + (b + 1) * BEAT, 1.0, double=True)
        return 2 * BAR

    def sing_line(k, t, slot_bars=2, gain=1.0):
        x = line_vox(k, slot_bars * BAR)
        put_v(x, t, gain * 1.3, send=0.2, double=True)
        return len(x) / SR

    # ---- 섹션별 편곡 ----------------------------------------------------
    def chord_bar(b):
        return CHORDS[b % 4], ROOTS[b % 4]

    # INTRO: 어두운 패드 + 필터 + 'M.O.R.E'
    s0, s1 = sec_range("intro")
    for b in range(s0, s1, 2):
        ch, _ = chord_bar((b - s0) // 2)
        p = supersaw([m - 12 for m in ch], 2 * BAR, cutoff=500 + 220 * (b - s0), attack=0.6, release=0.8)
        synth.add(p, b * BAR, 0.55)
    for b in range(s0 + 4, s1):  # 멀리서 들리는 킥
        for k in range(4):
            drums.add(filt(kick(), "lowpass", 300), b * BAR + k * BEAT, 0.5)
    fx.add(riser(2 * BAR), bar_t("intro", 6), 0.5)
    t = bar_t("intro", 4)
    lyric(t, "M. O. R. E", chant_more(t))

    # 하우스 그루브 공통
    def house_groove(b0, b1, full=False):
        for b in range(b0, b1):
            for k in range(4):
                tk = b * BAR + k * BEAT
                drums.add(kick(), tk, 1.0)
                kick_times.append(tk)
                drums.add(hat(True), tk + BEAT / 2, 0.35, 0.2)
                if full:
                    drums.add(hat(), tk + BEAT / 4, 0.25, -0.3)
                    drums.add(hat(), tk + 3 * BEAT / 4, 0.25, 0.3)
            drums.add(clap(), b * BAR + BEAT, 0.8)
            drums.add(clap(), b * BAR + 3 * BEAT, 0.8)
            ch, root = chord_bar(b)
            for k in range(4):  # 오프비트 베이스
                bass.add(bass_saw(root + 12, BEAT / 2 * 0.9), b * BAR + k * BEAT + BEAT / 2, 0.9)

    # CHORUS1: 하우스 그루브 + 오프비트 코드 스탭
    s0, s1 = sec_range("chorus1")
    house_groove(s0, s1)
    for b in range(s0, s1):
        ch, _ = chord_bar(b)
        for s16 in (2, 6, 10, 14):
            synth.add(supersaw(ch, S16 * 1.6, cutoff=2600, release=0.05), b * BAR + s16 * S16, 0.45)
    t = bar_t("chorus1", 0); lyric(t - BEAT * 0.5, "더 M. O. R. E", chant_more(t, True) + BEAT * 0.5)
    t = bar_t("chorus1", 2); lyric(t, "생각해 생각해 생각해", chant_think(t))
    t = bar_t("chorus1", 4); lyric(t, "I. CAN. CAN. CAN. CAN. CAN DO IT", chant_ican(t))
    t = bar_t("chorus1", 6); lyric(t - BEAT * 0.5, "더 M. O. R. E", chant_more(t, True) + BEAT * 0.5)
    t = bar_t("chorus1", 7); lyric(t + BEAT * 0.01, "I. CAN. CAN. CAN. CAN. CAN DO IT", chant_ican(t + BAR * 0.0))

    # 힙합(트랩) 그루브 공통 — 하프타임
    def trap_groove(b0, b1, house_hats=False):
        for b in range(b0, b1):
            ch, root = chord_bar((b - b0) // 2)
            tb = b * BAR
            kicks16 = [0, 10] if b % 2 == 0 else [0, 3, 10, 13]
            for s16 in kicks16:
                drums.add(kick(), tb + s16 * S16, 0.95)
                bass.add(bass808(root + 12 + (7 if s16 == 13 else 0), 0.9), tb + s16 * S16, 0.85)
            drums.add(snare(), tb + 8 * S16, 0.75)
            drums.add(clap(), tb + 8 * S16, 0.5)
            # 하이햇: 8분 기본, 홀수 마디 끝에 롤
            for s16 in range(0, 16, 2):
                drums.add(hat(), tb + s16 * S16, 0.32, 0.25)
            if b % 2 == 1:
                for k in range(6):  # 셋잇단 롤
                    drums.add(hat(), tb + 12 * S16 + k * (4 * S16 / 6), 0.25, 0.25)
            if house_hats:
                for k in range(4):
                    drums.add(hat(True), tb + k * BEAT + BEAT / 2, 0.2, -0.2)
            if (b - b0) % 2 == 0:
                synth.add(supersaw([m - 12 for m in ch], 2 * BAR, cutoff=1100, attack=0.3, release=0.5), tb, 0.35)

    # VERSE1: 어두운 트랩
    s0, s1 = sec_range("verse1")
    trap_groove(s0, s1)
    for bb, k, text in [
        (0, "l_dark", "어두운 내 미래는 썩 GET OUT"),
        (2, "l_neg", "부정적인 생각 . 우울한 생각"),
        (4, "l_goh", "GET OUT OF HERE"),
        (6, "l_goh", "GET OUT OF HERE"),
        (8, "l_hero", "내 삶의 주인공은 나 자신"),
        (10, "l_useless", "쓸데없는 부정한 생각은"),
    ]:
        t = bar_t("verse1", bb)
        d = sing_line(k, t)
        lyric(t, text, d)
    t = bar_t("verse1", 12); lyric(t, "썩 GET OUT 썩 GET OUT", chant_ssuk_getout(t))
    for k in range(4):  # 애드리브
        put_v(pitch(W["w_getout"], -3 + k), bar_t("verse1", 14) + k * BEAT * 2, 0.6, pan=(-1) ** k * 0.5, send=0.5)

    # BUILD: 스네어 롤 + 라이저 + 가속하는 'GET OUT'
    s0, s1 = sec_range("build")
    fx.add(riser(4 * BAR), bar_t("build", 0), 0.9)
    for b in range(s0, s1):
        step = [4, 2, 1, 0.5][b - s0]  # 4분 → 8분 → 16분 → 32분
        k = 0
        while k * step < 4:
            tb = b * BAR + k * step * BEAT
            drums.add(snare(), tb, 0.35 + 0.5 * (b - s0) / 4 + 0.1 * k * step / 4)
            k += 1
        ch, _ = chord_bar(b)
        synth.add(supersaw(ch, BAR, cutoff=800 + 1500 * (b - s0)), b * BAR, 0.4)
    for i, (b, beat) in enumerate([(0, 0), (1, 0), (2, 0), (2, 2), (3, 0), (3, 1), (3, 2), (3, 3)]):
        put_v(pitch(W["w_getout"], i * 0.7), bar_t("build", b) + beat * BEAT, 0.8, send=0.4)
    put_v(W["w_go"], bar_t("build", 3) + 3.5 * BEAT, 1.0, double=True)

    # DROP 공통: 풀 EDM
    def edm_drop(b0, b1):
        house_groove(b0, b1, full=True)
        drums.add(crash(), b0 * BAR, 0.7)
        fx.add(impact(), b0 * BAR, 0.8)
        for b in range(b0, b1):
            ch, root = chord_bar(b)
            synth.add(supersaw(ch + [ch[0] + 12], BAR, cutoff=5200, release=0.08), b * BAR, 0.5)
            for k in range(8):  # 서브 베이스 8분 (사이드체인으로 펌핑)
                bass.add(bass_saw(root + 12, BEAT / 2 * 0.95), b * BAR + k * BEAT / 2, 0.55)
            for s16, m, ln in HOOK[(b - b0) % 4]:
                lead.add(pluck(m, ln * S16 * 1.3), b * BAR + s16 * S16, 0.9, pan=0.15 * np.sin(s16))

    s0, s1 = sec_range("drop1")
    edm_drop(s0, s1)
    t = bar_t("drop1", 0); lyric(t, "M. O. R. E", chant_more(t))
    t = bar_t("drop1", 2); lyric(t - BEAT * 0.5, "더 M. O. R. E", chant_more(t, True) + BEAT * 0.5)
    t = bar_t("drop1", 4); lyric(t, "생각해 . 생각해 . 생각해", chant_think(t))
    t = bar_t("drop1", 6); lyric(t, "I.CAN CAN CAN CAN CAN DO IT", chant_ican(t))
    t = bar_t("drop1", 8); lyric(t - BEAT * 0.5, "더 M. O. R. E", chant_more(t, True) + BEAT * 0.5)
    t = bar_t("drop1", 10); lyric(t, "I.CAN CAN CAN CAN CAN DO IT", chant_ican(t))
    # 보컬 찹 멜로디 ('캔'으로 훅 연주)
    for b in range(s0 + 12, s1):
        for s16, m, ln in HOOK[(b - s0) % 4]:
            put_v(pitch(W["w_can"], m - 72 + 3), b * BAR + s16 * S16, 0.55, pan=0.3 * np.sin(s16 * 1.7), send=0.35)

    # VERSE2: 트랩 + 하우스 햇 (상승)
    s0, s1 = sec_range("verse2")
    trap_groove(s0, s1, house_hats=True)
    for bb, k, text in [
        (0, "l_time", "시간 낭비 하지마 그냥 생각해 뭘"),
        (2, "l_throne", "내 미래 꿈 왕좌에 앉아 있는 내 모습"),
        (4, "l_hero", "내 삶의 주인공은 나 자신"),
        (6, "l_useless_go", "쓸데없는 부정한 생각은 GET OUT"),
    ]:
        t = bar_t("verse2", bb)
        lyric(t, text, sing_line(k, t))
    fx.add(riser(2 * BAR), bar_t("verse2", 6), 0.7)

    # DROP2 (피날레)
    s0, s1 = sec_range("drop2")
    edm_drop(s0, s1)
    for bb in (0, 4):
        t = bar_t("drop2", bb)
        put_v(line_vox("l_goh", 2 * BAR), t, 1.0, double=True, send=0.3)
        lyric(t, "GET OUT OF HERE", 2 * BAR * 0.9)
        for k in range(4):
            put_v(pitch(W["w_can"], [3, 5, 7, 10][k]), t + 2 * BAR + k * BEAT, 0.55, pan=(-1) ** k * 0.4, send=0.4)
    put_v(W["w_yeah"], bar_t("drop2", 8), 0.9, send=0.8)
    synth.add(supersaw(CHORDS[0], 3.5, cutoff=2500, attack=0.01, release=3.0), bar_t("drop2", 8), 0.45)
    drums.add(crash(), bar_t("drop2", 8), 0.6)
    drums.add(kick(), bar_t("drop2", 8), 1.0)

    # ---- 믹스 -----------------------------------------------------------
    print("🎚️  믹싱 중...")
    # 사이드체인 (킥에 맞춰 신스/베이스가 숨 쉬듯 펌핑)
    sc = np.ones(N)
    rel = np.exp(-np.arange(int(0.22 * SR)) / SR / 0.075)
    for tk in kick_times:
        i = int(tk * SR)
        j = min(N, i + len(rel))
        sc[i:j] = np.minimum(sc[i:j], 1 - 0.75 * rel[: j - i])
    sc = sc[:, None]

    # 리버브 (합성 IR)
    ir_t = tt(2.4)
    ir = np.stack([noise(2.4), noise(2.4)], 1) * np.exp(-ir_t * 2.6)[:, None]
    ir = filt(ir, "lowpass", 6000)
    ir /= np.sqrt((ir**2).sum(0))

    def reverb(x, wet=1.0):
        return np.stack([sg.oaconvolve(x[:, c], ir[:, c])[:N] for c in range(2)], 1) * wet

    # 보컬 딜레이 (점8분 핑퐁)
    dly = int(0.75 * BEAT * SR)
    vdel = np.zeros((N, 2))
    src = vbus_send.x.copy()
    for k in range(1, 4):
        g = 0.35**k
        ch = k % 2
        vdel[k * dly :, ch] += src[: N - k * dly].mean(1) * g
    vdel = filt(vdel, "bandpass", [500, 5000])

    synth_x = synth.x * sc
    bass_x = filt(bass.x * sc, "lowpass", 2500)
    lead_x = lead.x * (0.5 + 0.5 * sc)
    mix = (
        drums.x * 0.85
        + bass_x * 0.6
        + synth_x * 0.55
        + lead_x * 0.6
        + vox.x * 1.7
        + fx.x * 0.6
        + reverb(synth.x * 0.25 + lead.x * 0.3 + drums.x * 0.05 + fx.x * 0.3, 0.5) * sc
        + reverb(vbus_send.x, 0.9)
        + vdel * 0.8
    )
    mix = filt(mix, "highpass", 28)
    # 마스터: 글루 컴프 비슷한 소프트 클립 + 정규화
    mix /= np.max(np.abs(mix)) + 1e-9
    mix = np.tanh(mix * 2.2) / np.tanh(2.2)
    fade = int(2.5 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)[:, None] ** 2
    mix *= 0.97 / np.max(np.abs(mix))

    wav = DATA / "song.wav"
    wavfile.write(wav, SR, (mix * 32767).astype(np.int16))
    mp3 = DATA / "song.mp3"
    subprocess.run([str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav),
                    "-c:a", "libmp3lame", "-b:a", "320k",
                    "-metadata", "title=M.O.R.E (I CAN DO IT)", str(mp3)], check=True)

    # ---- 가사/구성 정보 저장 ----------------------------------------------
    lyric_events.sort(key=lambda e: e["t"])

    def fmt(s):
        return f"{int(s // 60):02d}:{s % 60:05.2f}"

    lrc = [f"[{fmt(e['t'])}]{e['text']}" for e in lyric_events]
    (DATA / "lyrics.lrc").write_text("\n".join(lrc) + f"\n[{fmt(N / SR)}]\n", encoding="utf-8")
    meta = {
        "bpm": BPM,
        "duration": N / SR,
        "sections": [{"name": n, "start": SEC_START[n] * BAR, "end": (SEC_START[n] + ln) * BAR} for n, ln in SECTIONS],
        "lyrics": lyric_events,
        "kicks": sorted(kick_times),
        "beats": [i * BEAT for i in range(int(TOTAL_BARS * 4))],
    }
    (BUILD / "song.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"✅ 완료: {mp3} ({N / SR:.1f}초), 가사 {len(lyric_events)}줄 → {DATA / 'lyrics.lrc'}")


if __name__ == "__main__":
    main()
