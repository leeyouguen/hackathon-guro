"""M.O.R.E 스토리 뮤직비디오 — '부정적인 나에게서 벗어나기(탈피)'.

make-song.py 가 만든 build/song.json(섹션·가사·킥 타이밍)과 data/song.wav 를 읽어
음악에 반응하는 모션그래픽 영상을 만든다.

  어둠(인트로·벌스1) → 균열(빌드업) → 탈피(드롭) → 일출·왕관(벌스2) → 해방(피날레)

실행:  .venv/Scripts/python make-story-video.py [--preview 초] [--start 초]
결과:  out/mv.mp4 (1920x1080 30fps), out/thumbnail.jpg
"""

from __future__ import annotations

import argparse
import json
import pathlib
import shutil
import subprocess
import tempfile
import time

import numpy as np
from scipy.ndimage import gaussian_filter, zoom

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
FFMPEG = HERE / "node_modules" / "ffmpeg-static" / "ffmpeg.exe"
FONT = pathlib.Path("C:/Windows/Fonts/malgunbd.ttf")

W, H, FPS = 960, 540, 30  # 내부 렌더 해상도 (ffmpeg에서 1080p로 업스케일 후 자막을 선명하게 입힘)
rng = np.random.default_rng(11)

ap = argparse.ArgumentParser()
ap.add_argument("--preview", type=float, help="이 길이(초)만 렌더링")
ap.add_argument("--start", type=float, default=0.0, help="미리보기 시작 지점(초)")
ap.add_argument("--title", default="M.O.R.E")
ap.add_argument("--subtitle", default="I CAN DO IT")
ap.add_argument("--out", default=str(HERE / "out" / "mv.mp4"))
ap.add_argument("--stills", help="쉼표로 구분한 시각(초)의 장면만 이미지로 저장 (자막 제외)")
args = ap.parse_args()

meta = json.loads((HERE / "build" / "song.json").read_text(encoding="utf-8"))
SONG = ROOT / "data" / "song.wav"
DUR = meta["duration"]
SEC = {s["name"]: (s["start"], s["end"]) for s in meta["sections"]}
KICKS = np.array(meta["kicks"])
LYR = meta["lyrics"]
T_DROP1 = SEC["drop1"][0]
T_BUILD = SEC["build"][0]
T_V2 = SEC["verse2"][0]
T_DROP2 = SEC["drop2"][0]
T_END = SEC["drop2"][1]
T_THRONE = next(e["t"] for e in LYR if "왕좌" in e["text"])
GETOUT_TIMES = [e["t"] for e in LYR if "GET OUT" in e["text"]]


def smooth(a, b, x):
    x = np.clip((x - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


# ------------------------------------------------------------ 정적 레이어 준비
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
CX = W / 2


def capsule(ax, ay, bx, by, r):
    px, py = X - ax, Y - ay
    dx, dy = bx - ax, by - ay
    h = np.clip((px * dx + py * dy) / (dx * dx + dy * dy), 0, 1)
    return (np.hypot(px - dx * h, py - dy * h) <= r).astype(np.float32)


def ellipse(cx, cy, rx, ry):
    return (((X - cx) / rx) ** 2 + ((Y - cy) / ry) ** 2 <= 1).astype(np.float32)


# 사람 실루엣
HEAD_Y = 212
body = ellipse(CX, HEAD_Y, 29, 35)
body = np.maximum(body, capsule(CX, HEAD_Y + 30, CX, HEAD_Y + 55, 11))
torso_w = np.interp(Y, [262, 300, 395], [128, 112, 86])
body = np.maximum(body, ((np.abs(X - CX) <= torso_w / 2) & (Y >= 262) & (Y <= 398)).astype(np.float32))
body = np.maximum(body, ellipse(CX, 272, 66, 20))
body = np.maximum(body, capsule(CX - 60, 274, CX - 78, 400, 15))
body = np.maximum(body, capsule(CX + 60, 274, CX + 78, 400, 15))
body = np.maximum(body, capsule(CX - 25, 392, CX - 32, 530, 20))
body = np.maximum(body, capsule(CX + 25, 392, CX + 32, 530, 20))
BODY = gaussian_filter(body, 1.2)
GLOW_S = gaussian_filter(body, 10)
GLOW_L = gaussian_filter(body, 40)
GLOW_L /= GLOW_L.max()
GLOW_S /= GLOW_S.max()

# 왕관
crown = ((np.abs(X - CX) <= 34) & (Y >= HEAD_Y - 58) & (Y <= HEAD_Y - 44)).astype(np.float32)
for dx_, hh in [(-24, 22), (0, 30), (24, 22)]:
    cxp = CX + dx_
    tip = HEAD_Y - 58 - hh
    crown = np.maximum(crown, ((np.abs(X - cxp) <= 12) & (Y <= HEAD_Y - 56) & (Y >= tip + np.abs(X - cxp) / 12 * hh)).astype(np.float32))
CROWN = gaussian_filter(crown, 0.8)
CROWN_GLOW = gaussian_filter(crown, 12)
CROWN_GLOW /= CROWN_GLOW.max()

# 빛의 균열: 몸 중심에서 뻗어나가는 랜덤 워크, 픽셀마다 '나타나는 순서' 저장
CRACK = np.zeros((H, W), np.float32)
for _ in range(26):
    x, y = CX + rng.normal(0, 8), 300 + rng.normal(0, 25)
    ang = rng.uniform(0, 2 * np.pi)
    L = rng.integers(60, 260)
    for k in range(L):
        ang += rng.normal(0, 0.2)
        x += np.cos(ang) * 2.8
        y += np.sin(ang) * 2.8
        xi, yi = int(x), int(y)
        if 1 <= xi < W - 1 and 1 <= yi < H - 1:
            o = 0.02 + 0.98 * k / 260
            CRACK[yi - 1 : yi + 1, xi - 1 : xi + 1] = np.where(
                CRACK[yi - 1 : yi + 1, xi - 1 : xi + 1] > 0, np.minimum(CRACK[yi - 1 : yi + 1, xi - 1 : xi + 1], o), o
            )

# 연기 텍스처 (타일링되는 저주파 노이즈)
def smoke_tex(scale, seed):
    r = np.random.default_rng(seed).standard_normal((H, W * 2)).astype(np.float32)
    s = gaussian_filter(r, scale, mode="wrap")
    s = (s - s.min()) / (s.max() - s.min())
    return s


SMOKE1 = smoke_tex(28, 1)
SMOKE2 = smoke_tex(12, 2)
DISSOLVE = gaussian_filter(rng.random((H, W)).astype(np.float32), 2.5)
DISSOLVE = (DISSOLVE - DISSOLVE.min()) / (DISSOLVE.max() - DISSOLVE.min())
VIGNETTE = 1 - 0.75 * smooth(0.35, 1.05, np.hypot((X - CX) / W, (Y - H / 2) / H) * 1.6)
ANG = np.arctan2(Y - HEAD_Y, X - CX)
RAD = np.hypot(X - CX, Y - HEAD_Y)
GRAD_Y = Y / H

# ---- 렌더 해상도로 축소 (속도)
RW, RH = 640, 360
S = RW / W


def down(a, order=1):
    return zoom(a, (RH / a.shape[0], RW * a.shape[1] / W / a.shape[1]), order=order).astype(np.float32)


BODY, GLOW_S, GLOW_L, CROWN, CROWN_GLOW, DISSOLVE = map(down, (BODY, GLOW_S, GLOW_L, CROWN, CROWN_GLOW, DISSOLVE))
CRACK = down(CRACK, 0)
SMOKE1 = zoom(SMOKE1, (RH / H, RW / W), order=1).astype(np.float32)
SMOKE2 = zoom(SMOKE2, (RH / H, RW / W), order=1).astype(np.float32)
W, H = RW, RH
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
CX = W / 2
HEAD_Y *= S
VIGNETTE = 1 - 0.75 * smooth(0.35, 1.05, np.hypot((X - CX) / W, (Y - H / 2) / H) * 1.6)
ANG = np.arctan2(Y - HEAD_Y, X - CX)
RAD = np.hypot(X - CX, Y - HEAD_Y)
GRAD_Y = Y / H
RAY_S, RAY_C = np.sin(ANG * 14).astype(np.float32), np.cos(ANG * 14).astype(np.float32)
RAY_FALL = np.exp(-RAD / (380 * S)).astype(np.float32)
_G = GRAD_Y * 2.2 + (X / W) * 1.4
BG_S, BG_C = np.sin(_G).astype(np.float32), np.cos(_G).astype(np.float32)
G3 = GRAD_Y[..., None]

# 입자
NP = 520
P_X = rng.uniform(0, W, NP)
P_Y = rng.uniform(0, H, NP)
P_SPD = rng.uniform(0.4, 1.6, NP)
P_SIZE = rng.integers(1, 3, NP)


def col(c):
    return np.array(c, np.float32) / 255


PAL_DARK = (col((8, 9, 16)), col((26, 28, 40)))
PAL_NEON = (col((40, 8, 70)), col((255, 46, 120)), col((10, 210, 230)))
PAL_SUN = (col((60, 20, 90)), col((255, 120, 60)), col((255, 210, 120)))


def kick_env(t):
    d = t - KICKS[KICKS <= t][-1:] if np.any(KICKS <= t) else np.array([9.0])
    return float(np.exp(-d[0] / 0.11)) if len(d) else 0.0


def lightness(t):
    """0 = 부정(어둠) … 1 = 해방(빛)"""
    if t < T_BUILD:
        return 0.06 + 0.08 * smooth(SEC["verse1"][0], T_BUILD, t)
    if t < T_DROP1:
        return 0.15 + 0.35 * smooth(T_BUILD, T_DROP1, t)
    return 1.0


def frame(t: float) -> np.ndarray:
    L = lightness(t)
    k = kick_env(t)
    in_drop = (SEC["drop1"][0] <= t < SEC["drop1"][1]) or (T_DROP2 <= t < T_END + 0.5)
    sunrise = smooth(T_V2 - 0.5, T_V2 + 2, t) * (1 - smooth(T_DROP2 - 0.3, T_DROP2 + 0.3, t))

    # ---- 배경
    g = G3
    img = 0
    if L < 1:
        img = (PAL_DARK[0] * (1 - g) + PAL_DARK[1] * g) * (1 - L)
    if L > 0:
        bright_bg = 0
        if sunrise < 1:
            ph = t * 0.15
            mixc = (0.5 + 0.5 * (BG_S * np.cos(ph) + BG_C * np.sin(ph)))[..., None]
            bright_bg = (PAL_NEON[0] * (1 - mixc) + (PAL_NEON[1] * (1 - g) + PAL_NEON[2] * g) * mixc) * (1 - sunrise)
        if sunrise > 0:
            bright_bg = bright_bg + (PAL_SUN[0] * (1 - g) ** 1.5 + PAL_SUN[1] * (g * (1 - g) * 4) * 0.8 + PAL_SUN[2] * g**3) * sunrise
        img = img + bright_bg * L

    # 빛줄기 (드롭/벌스2)
    if L > 0.5:
        a = t * 0.6
        rays = ((RAY_S * np.cos(a) + RAY_C * np.sin(a)) * 0.5 + 0.5) ** 6 * RAY_FALL
        img += (rays * (0.25 + 0.35 * k) * (L - 0.5) * 2)[..., None] * np.array([1, 0.95, 0.9], np.float32)
        img += (GLOW_L * (0.35 + 0.4 * k))[..., None] * (col((255, 230, 255)) if sunrise < 0.5 else col((255, 220, 150)))

    # ---- 연기 (부정)
    smoke_amt = (1 - L) * 0.9
    if smoke_amt > 0.02:
        o1 = int(t * 18) % W
        o2 = int(t * 41) % W
        sm = SMOKE1[:, o1 : o1 + W] * 0.6 + SMOKE2[:, o2 : o2 + W] * 0.4
        sm = smooth(0.45, 0.85, sm) * (0.35 + 0.65 * GRAD_Y)
        img = img * (1 - sm[..., None] * smoke_amt * 0.6) + sm[..., None] * smoke_amt * col((70, 74, 92)) * 0.9

    # ---- 인물
    if t < T_DROP1:
        # 부정적인 나: 어두운 그림자 + 붉은 테두리, 빌드업에서 균열
        rim = np.clip(GLOW_S - BODY, 0, 1)
        img = img * (1 - BODY[..., None] * 0.92) + BODY[..., None] * col((14, 14, 20))
        img += (rim * (0.25 + 0.3 * k * (t > SEC["chorus1"][0])))[..., None] * col((190, 30, 60))
        p = smooth(T_BUILD - 2, T_DROP1, t)
        if p > 0:
            cr = ((CRACK > 0) & (CRACK <= p)).astype(np.float32)
            crg = gaussian_filter(cr, 2) * 3
            img += (np.clip(cr + crg, 0, 1.5) * (0.6 + 0.6 * k))[..., None] * col((255, 240, 200))
            img += (GLOW_L * p * 0.6)[..., None] * col((255, 220, 180))
    else:
        # 탈피: 빛나는 나 + 벗겨져 흩어지는 어두운 껍질
        core = BODY * (0.85 + 0.15 * k)
        img = img * (1 - core[..., None]) + core[..., None] * col((255, 252, 255))
        img += (GLOW_S * (0.6 + 0.5 * k))[..., None] * col((255, 200, 255))
        dt = t - T_DROP1
        if dt < 3.5:
            prog = dt / 3.5
            dx, dy = int(-140 * S * prog**0.7), int(60 * S * prog)
            shell = np.roll(np.roll(BODY, dy, 0), dx, 1)
            shell *= (DISSOLVE > prog**0.8).astype(np.float32) * (1 - prog)
            img = img * (1 - shell[..., None] * 0.95) + shell[..., None] * col((10, 10, 16))

    # 왕관
    if t >= T_THRONE - 0.2:
        a = smooth(T_THRONE - 0.2, T_THRONE + 0.6, t)
        img = img * (1 - CROWN[..., None] * a) + CROWN[..., None] * a * col((255, 205, 80))
        img += (CROWN_GLOW * a * (0.5 + 0.5 * k))[..., None] * col((255, 190, 60))

    # ---- 입자: 어둠에서는 떨어지는 재, 빛에서는 떠오르는 빛
    layer = np.zeros((H, W), np.float32)
    if L < 0.5:
        py = (P_Y + t * 14 * S * P_SPD) % H
        px = (P_X + np.sin(t * 0.7 + P_Y) * 12 * S) % W
        bright = 0.35
    else:
        py = (P_Y - t * (40 + 30 * k) * S * P_SPD) % H
        px = (P_X + np.sin(t * 1.3 + P_X) * 18 * S) % W
        bright = 0.9 + 0.6 * k
    xi, yi = px.astype(int), py.astype(int)
    for s in (0, 1):
        m = P_SIZE > s
        np.add.at(layer, (np.clip(yi[m] + s, 0, H - 1), np.clip(xi[m], 0, W - 1)), bright)
        np.add.at(layer, (np.clip(yi[m], 0, H - 1), np.clip(xi[m] + s, 0, W - 1)), bright)
    pcol = col((150, 150, 165)) if L < 0.5 else (col((255, 235, 200)) if sunrise > 0.5 else col((200, 255, 255)))
    img += np.clip(layer, 0, 1.5)[..., None] * pcol

    # ---- 킥 펄스 / 비네팅
    img *= (1 + 0.12 * k * L)
    img *= (VIGNETTE * (1 - 0.4 * L) + 0.4 * L)[..., None]

    # ---- 드롭 순간 섬광, 엔딩 화이트아웃
    for td in (T_DROP1, T_DROP2):
        if td <= t < td + 1.0:
            img += (1 - (t - td)) ** 2 * 0.9
    if t > T_END:
        img = img * (1 - smooth(T_END, T_END + 1.5, t)) + smooth(T_END, T_END + 1.5, t) * col((250, 246, 255))

    out = np.clip(img, 0, 1)

    # ---- 글리치 (어둠 구간, 'GET OUT' 순간과 일부 박자)
    glitch = 0.0
    for tg in GETOUT_TIMES:
        if tg <= t < tg + 0.35 and tg < T_DROP1:
            glitch = 1 - (t - tg) / 0.35
    if t < T_DROP1 and k > 0.8 and int(t * 4) % 7 == 0:
        glitch = max(glitch, 0.5)
    if T_BUILD <= t < T_DROP1:
        glitch = max(glitch, 0.25 * smooth(T_BUILD, T_DROP1, t) * k)
    if glitch > 0:
        r = np.random.default_rng(int(t * FPS))
        for _ in range(int(3 + 8 * glitch)):
            y0 = r.integers(0, H - 20)
            hh = r.integers(4, 30)
            out[y0 : y0 + hh] = np.roll(out[y0 : y0 + hh], int(r.integers(-28, 28) * glitch), axis=1)
        sh = int(4 * glitch)
        out[..., 0] = np.roll(out[..., 0], sh, 1)
        out[..., 2] = np.roll(out[..., 2], -sh, 1)

    return (out * 255).astype(np.uint8)


# ------------------------------------------------------------ 자막 (ASS)
def ts(s):
    s = max(0, s)
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


NEG_WORDS = ["부정", "우울", "불안", "두려움", "못해", "포기", "실패", "걱정", "비교", "자책"]
POS_WORDS = ["I CAN", "더 MORE", "용기", "자신감", "꿈", "나 자신", "도전", "할 수 있어", "빛", "GO"]


def build_ass() -> str:
    ev = []
    title_end = LYR[0]["t"] - 0.4
    ev.append(f"Dialogue: 5,{ts(0.4)},{ts(title_end)},Title,,0,0,0,,{{\\fad(900,600)\\blur1}}{args.title}")
    ev.append(f"Dialogue: 5,{ts(1.2)},{ts(title_end)},Sub,,0,0,0,,{{\\fad(900,600)}}{args.subtitle}")

    for i, e in enumerate(LYR):
        t0 = e["t"]
        nxt = LYR[i + 1]["t"] if i + 1 < len(LYR) else DUR
        t1 = min(max(e["end"] + 0.5, t0 + 1.2), nxt - 0.05)
        txt = e["text"].replace("{", "(").replace("}", ")")
        big = any(w in txt for w in ("M. O. R. E", "CAN", "GET OUT OF HERE"))
        if t0 < T_DROP1:
            style = "DarkBig" if big else "Dark"
            # 어둠 구간: 붉은/청록 잔상(글리치) 레이어
            ev.append(f"Dialogue: 3,{ts(t0)},{ts(t1)},{style},,0,0,0,,{{\\fad(80,200)\\1a&HB0&\\3a&HFF&\\4a&HFF&\\1c&H3C3CFF&\\pos(964,{900 if big else 930})}}{txt}")
            ev.append(f"Dialogue: 3,{ts(t0)},{ts(t1)},{style},,0,0,0,,{{\\fad(80,200)\\1a&HB0&\\3a&HFF&\\4a&HFF&\\1c&HFFE000&\\pos(956,{900 if big else 930})}}{txt}")
            ev.append(f"Dialogue: 4,{ts(t0)},{ts(t1)},{style},,0,0,0,,{{\\fad(80,200)\\pos(960,{900 if big else 930})}}{txt}")
        else:
            style = "LightBig" if big else "Light"
            ev.append(f"Dialogue: 4,{ts(t0)},{ts(t1)},{style},,0,0,0,,{{\\fad(60,220)\\fscx80\\fscy80\\t(0,140,\\fscx104\\fscy104)\\t(140,260,\\fscx100\\fscy100)\\pos(960,{905 if big else 935})}}{txt}")

    # 떠다니는 부정 단어 (어둠 구간) → 'GET OUT'에서 산산조각
    t = 2.0
    j = 0
    while t < T_DROP1 - 1:
        w = NEG_WORDS[j % len(NEG_WORDS)]
        x0, y0 = rng.integers(150, 1770), rng.integers(120, 700)
        life = rng.uniform(4, 7)
        end = min(t + life, T_DROP1)
        hit = next((g for g in GETOUT_TIMES if t + 0.8 < g < end), None)
        if hit:  # GET OUT 순간 폭발하듯 흩어짐
            ev.append(f"Dialogue: 1,{ts(t)},{ts(hit)},Neg,,0,0,0,,{{\\move({x0},{y0},{x0 + rng.integers(-60, 60)},{y0 - 40})\\fad(900,0)}}{w}")
            ev.append(f"Dialogue: 1,{ts(hit)},{ts(hit + 0.45)},Neg,,0,0,0,,{{\\pos({x0},{y0 - 40})\\t(0,450,\\fscx260\\fscy260\\blur18\\alpha&HFF&)\\1c&H4040FF&}}{w}")
        else:
            ev.append(f"Dialogue: 1,{ts(t)},{ts(end)},Neg,,0,0,0,,{{\\move({x0},{y0},{x0 + rng.integers(-80, 80)},{y0 - 60})\\fad(1000,1000)}}{w}")
        t += rng.uniform(0.9, 1.6) if t > SEC["verse1"][0] else rng.uniform(1.6, 2.6)
        j += 1

    # 드롭: 남은 부정 단어가 한꺼번에 날아감
    for i, w in enumerate(NEG_WORDS):
        a = i / len(NEG_WORDS) * 2 * np.pi
        ev.append(f"Dialogue: 1,{ts(T_DROP1)},{ts(T_DROP1 + 0.9)},Neg,,0,0,0,,{{\\move(960,520,{int(960 + np.cos(a) * 1100)},{int(520 + np.sin(a) * 700)})\\t(0,900,\\fscx200\\fscy200\\blur10\\alpha&HFF&)}}{w}")

    # 빛 구간: 떠오르는 긍정 단어
    for start, end in [(T_DROP1 + 1, SEC["drop1"][1]), (T_V2, T_DROP2), (T_DROP2, T_END)]:
        t = start
        j = 0
        while t < end - 1:
            w = POS_WORDS[j % len(POS_WORDS)]
            x0 = int(rng.choice([rng.integers(120, 700), rng.integers(1220, 1800)]))
            ev.append(f"Dialogue: 1,{ts(t)},{ts(t + 4)},Pos,,0,0,0,,{{\\move({x0},880,{x0 + rng.integers(-60, 60)},140)\\fad(600,900)}}{w}")
            t += rng.uniform(0.7, 1.3)
            j += 1

    # 엔딩 타이틀
    ev.append(f"Dialogue: 5,{ts(T_END + 0.8)},{ts(DUR)},EndTitle,,0,0,0,,{{\\fad(700,0)}}{args.title}")
    ev.append(f"Dialogue: 5,{ts(T_END + 1.3)},{ts(DUR)},EndSub,,0,0,0,,{{\\fad(700,0)}}내 삶의 주인공은 나 자신")

    styles = """Style: Title,Malgun Gothic,170,&H00FFFFFF,&H00FFFFFF,&H003C1EB4,&H96000000,-1,0,0,0,100,100,10,0,1,5,6,5,60,60,0,1
Style: Sub,Malgun Gothic,54,&H30E0E0FF,&H30FFFFFF,&H00000000,&H00000000,-1,0,0,0,100,100,12,0,1,0,0,8,60,60,640,1
Style: Dark,Malgun Gothic,66,&H00D8D8DC,&H00FFFFFF,&H00100A14,&H96000000,-1,0,0,0,100,100,2,0,1,4,3,5,80,80,0,1
Style: DarkBig,Malgun Gothic,96,&H00E6E6EA,&H00FFFFFF,&H00100A14,&H96000000,-1,0,0,0,100,100,6,0,1,5,4,5,80,80,0,1
Style: Light,Malgun Gothic,70,&H00FFFFFF,&H00FFFFFF,&H00B42E8C,&H64FF2E78,-1,0,0,0,100,100,2,0,1,5,0,5,80,80,0,1
Style: LightBig,Malgun Gothic,108,&H00FFFFFF,&H00FFFFFF,&H00C81EA0,&H64FF2E78,-1,0,0,0,100,100,8,0,1,6,0,5,80,80,0,1
Style: Neg,Malgun Gothic,58,&H9C9A96A0,&H00FFFFFF,&HC8000000,&H00000000,-1,0,0,0,100,100,4,0,1,1,0,5,0,0,0,1
Style: Pos,Malgun Gothic,50,&H50FFFFFF,&H00FFFFFF,&H90B4329C,&H00000000,-1,0,0,0,100,100,4,0,1,2,0,5,0,0,0,1
Style: EndTitle,Malgun Gothic,190,&H00602070,&H00FFFFFF,&H00FFFFFF,&H00000000,-1,0,0,0,100,100,12,0,1,0,0,5,60,60,0,1
Style: EndSub,Malgun Gothic,58,&H00805090,&H00FFFFFF,&H00FFFFFF,&H00000000,-1,0,0,0,100,100,6,0,1,0,0,8,60,60,700,1"""
    return f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1920
PlayResY: 1080
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" + "\n".join(ev) + "\n"


# ------------------------------------------------------------ 렌더링
def stills():
    times = [float(v) for v in args.stills.split(",")]
    st = time.time()
    frames = [frame(t) for t in times]
    print(f"프레임당 {(time.time() - st) / len(times) * 1000:.0f}ms")
    cols = 2
    rows = (len(frames) + cols - 1) // cols
    sheet = np.zeros((rows * H, cols * W, 3), np.uint8)
    for i, f in enumerate(frames):
        sheet[(i // cols) * H : (i // cols + 1) * H, (i % cols) * W : (i % cols + 1) * W] = f
    path = HERE / "build" / "stills.ppm"
    with open(path, "wb") as fh:
        fh.write(f"P6 {sheet.shape[1]} {sheet.shape[0]} 255\n".encode() + sheet.tobytes())
    png = HERE / "build" / "stills.png"
    subprocess.run([str(FFMPEG), "-y", "-loglevel", "error", "-i", str(path), "-vf", "scale=iw/2:-1", str(png)], check=True)
    print(png)


def main():
    if args.stills:
        return stills()
    out = pathlib.Path(args.out).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    t0 = args.start
    t1 = min(DUR, t0 + args.preview) if args.preview else DUR
    nframes = int((t1 - t0) * FPS)

    work = pathlib.Path(tempfile.mkdtemp(prefix="mv-", dir=out.parent))
    try:
        (work / "story.ass").write_text("\ufeff" + build_ass(), encoding="utf-8")
        (work / "fonts").mkdir()
        shutil.copy(FONT, work / "fonts" / FONT.name)
        cmd = [
            str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-ss", str(t0), "-t", str(t1 - t0), "-i", str(SONG),
            "-filter_complex",
            f"[0:v]scale=1920:1080:flags=lanczos,setpts=PTS+{t0}/TB,subtitles=story.ass:fontsdir=fonts,setpts=PTS-STARTPTS,format=yuv420p[v]",
            "-map", "[v]", "-map", "1:a",
            "-c:v", "libx264", "-preset", "veryfast" if args.preview else "medium", "-crf", "18", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart", "-shortest",
            str(out),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, cwd=work)
        st = time.time()
        for i in range(nframes):
            proc.stdin.write(frame(t0 + i / FPS).tobytes())
            if i % (FPS * 5) == 0:
                el = time.time() - st
                eta = el / max(i, 1) * (nframes - i)
                print(f"\r🎬 {i / FPS + t0:6.1f}s / {t1:.1f}s  (남은 시간 약 {eta / 60:.1f}분)", end="", flush=True)
        proc.stdin.close()
        if proc.wait() != 0:
            raise SystemExit("ffmpeg 실패")
        print()
        thumb = out.parent / "thumbnail.jpg"
        tt = min(max(T_DROP1 + 1.6 - t0, 0), (t1 - t0) - 0.1)
        subprocess.run([str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{tt:.2f}", "-i", str(out),
                        "-frames:v", "1", "-vf", "scale=1280:720", "-q:v", "2", str(thumb)], check=True)
        print(f"✅ 완료\n   영상:   {out}\n   썸네일: {thumb}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
