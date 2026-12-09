"""ElevenLabs Music API로 M.O.R.E 음원(여성 보컬)을 생성한다.

make-story-video.py 와 같은 곡 구조(124 BPM, 섹션 길이 동일)로 만들어서,
'탈피' 스토리 영상이 새 곡의 빌드업/드롭에 그대로 맞도록 한다.

준비:
  1) ElevenLabs 유료 플랜(Starter 이상, YouTube 배포는 Creator 이상) API 키 발급
  2) tools/mv/.env 파일에  ELEVENLABS_API_KEY=sk_...  저장 (git 제외됨)

실행:
  .venv/Scripts/python make-song-elevenlabs.py --dry-run   # 요청 내용만 확인 (크레딧 사용 안 함)
  .venv/Scripts/python make-song-elevenlabs.py             # 생성 (약 2,100 크레딧)
  .venv/Scripts/python make-song-elevenlabs.py --reparse   # 저장된 응답으로 후처리만 다시

결과: data/song.mp3, data/song.wav, data/lyrics.lrc, build/song.json
      (이전 데모 음원은 data/demo/ 로 옮겨 둔다)
"""

from __future__ import annotations

import argparse
import email.parser
import email.policy
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.request

import numpy as np
import scipy.io.wavfile as wavfile
import scipy.signal as sg

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
BUILD = HERE / "build"
DATA = ROOT / "data"
FFMPEG = HERE / "node_modules" / "ffmpeg-static" / "ffmpeg.exe"
RAW = BUILD / "elevenlabs_response.bin"
RAW_HDR = BUILD / "elevenlabs_response.headers.json"

BPM = 124
BAR_MS = 4 * 60000 / BPM

GLOBAL_STYLES = [
    "hip-hop house EDM fusion",
    "124 bpm",
    "solo female vocalist",
    "confident female rap and catchy sung chant hook",
    "modern K-pop production",
    "motivational, empowering",
]
NEGATIVE = ["male vocals", "slow ballad", "acoustic", "lo-fi"]

# (섹션 이름, 마디 수, 섹션 스타일, [(표시용 가사, 부를 가사)])
PLAN = [
    ("intro", 8, ["dark atmospheric pads", "filtered build", "whispered female vocal", "no drums at first"],
     [("M. O. R. E", "M. O. R. E")]),
    ("chorus1", 8, ["house groove", "four-on-the-floor kick", "offbeat chord stabs", "female chant hook"],
     [("더 M. O. R. E", "더 M. O. R. E"),
      ("생각해 생각해 생각해", "생각해 생각해 생각해"),
      ("I. CAN. CAN. CAN. CAN. CAN DO IT", "I CAN CAN CAN CAN CAN DO IT"),
      ("더 M. O. R. E", "더 M. O. R. E"),
      ("I. CAN. CAN. CAN. CAN. CAN DO IT", "I CAN CAN CAN CAN CAN DO IT")]),
    ("verse1", 16, ["dark trap beat", "808 bass", "trap hi-hat rolls", "confident female rap verse"],
     [("어두운 내 미래는 썩 GET OUT", "어두운 내 미래는 썩 GET OUT"),
      ("부정적인 생각 . 우울한 생각", "부정적인 생각, 우울한 생각"),
      ("GET OUT OF HERE", "GET OUT OF HERE"),
      ("GET OUT OF HERE", "GET OUT OF HERE"),
      ("내 삶의 주인공은 나 자신", "내 삶의 주인공은 나 자신"),
      ("쓸데없는 부정한 생각은", "쓸데없는 부정한 생각은"),
      ("썩 GET OUT 썩 GET OUT", "썩 GET OUT, 썩 GET OUT")]),
    ("build", 4, ["EDM build-up", "snare roll accelerating", "white noise riser", "rising tension", "vocal chops"],
     [("", "GET OUT, GET OUT, GET OUT")]),
    ("drop1", 16, ["huge EDM drop", "supersaw chords", "sidechained bass", "four-on-the-floor", "female vocal chops", "euphoric"],
     [("M. O. R. E", "M. O. R. E"),
      ("더 M. O. R. E", "더 M. O. R. E"),
      ("생각해 . 생각해 . 생각해", "생각해, 생각해, 생각해"),
      ("I.CAN CAN CAN CAN CAN DO IT", "I CAN CAN CAN CAN CAN DO IT"),
      ("더 M. O. R. E", "더 M. O. R. E"),
      ("I.CAN CAN CAN CAN CAN DO IT", "I CAN CAN CAN CAN CAN DO IT")]),
    ("verse2", 8, ["hip-hop house hybrid", "808 with house hi-hats", "uplifting female rap", "rising energy"],
     [("시간 낭비 하지마 그냥 생각해 뭘", "시간 낭비 하지마 그냥 생각해 뭘"),
      ("내 미래 꿈 왕좌에 앉아 있는 내 모습", "내 미래 꿈 왕좌에 앉아 있는 내 모습"),
      ("내 삶의 주인공은 나 자신", "내 삶의 주인공은 나 자신"),
      ("쓸데없는 부정한 생각은 GET OUT", "쓸데없는 부정한 생각은 GET OUT")]),
    ("drop2", 10, ["final EDM drop", "biggest energy", "supersaw anthem", "ends with a clean final hit and short reverb tail"],
     [("GET OUT OF HERE", "GET OUT OF HERE"),
      ("GET OUT OF HERE", "GET OUT OF HERE")]),
]
TITLES = {"intro": "Intro", "chorus1": "Chorus", "verse1": "Verse 1", "build": "Build-up",
          "drop1": "Drop / Chorus", "verse2": "Verse 2", "drop2": "Final Drop / Outro"}


def build_request() -> dict:
    chunks = []
    for name, bars, styles, lines in PLAN:
        text = f"[{TITLES[name]}]\n" + "\n".join(sung for _, sung in lines)
        chunks.append({
            "text": text,
            "duration_ms": int(round(bars * BAR_MS)),
            "positive_styles": GLOBAL_STYLES + styles,
            "negative_styles": NEGATIVE,
        })
    return {"model_id": "music_v2_5", "composition_plan": {"chunks": chunks}, "with_timestamps": True}


def load_key() -> str:
    key = os.environ.get("ELEVENLABS_API_KEY")
    env = HERE / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("ELEVENLABS_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("ELEVENLABS_API_KEY 가 없습니다. tools/mv/.env 에  ELEVENLABS_API_KEY=...  를 넣어주세요.")
    return key


def call_api(body: dict):
    url = "https://api.elevenlabs.io/v1/music/detailed?output_format=mp3_44100_128"
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST", headers={
        "xi-api-key": load_key(), "Content-Type": "application/json", "Accept": "*/*",
    })
    print("🎵 ElevenLabs에 곡 생성 요청 중... (1~3분 걸릴 수 있어요)")
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            data = r.read()
            headers = dict(r.headers.items())
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        sys.exit(f"API 오류 {e.code}: {detail[:1500]}")
    BUILD.mkdir(exist_ok=True)
    RAW.write_bytes(data)
    RAW_HDR.write_text(json.dumps(headers, indent=1), encoding="utf-8")
    return headers, data


def split_response(headers: dict, data: bytes):
    """multipart/mixed(JSON 메타 + 오디오) 또는 오디오 단독 응답을 분리한다."""
    ctype = next((v for k, v in headers.items() if k.lower() == "content-type"), "")
    if "multipart" not in ctype:
        return None, data
    msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
        f"Content-Type: {ctype}\r\n\r\n".encode() + data)
    meta, audio = None, None
    for part in msg.iter_parts():
        pt = part.get_content_type()
        payload = part.get_payload(decode=True)
        if pt == "application/json" or (payload and payload[:1] in (b"{", b"[")):
            meta = json.loads(payload)
        elif payload:
            audio = payload
    return meta, audio


def find_words(obj) -> list[dict]:
    """메타데이터 안에서 단어 타임스탬프 목록을 찾는다 (형식이 문서화되지 않아 유연하게 탐색)."""
    found = []

    def walk(o):
        if isinstance(o, list) and o and all(isinstance(x, dict) for x in o):
            keys = set(o[0].keys())
            tkey = next((k for k in ("word", "text", "token") if k in keys), None)
            skey = next((k for k in ("start", "start_ms", "start_time", "start_s") if k in keys), None)
            if tkey and skey:
                ms = "ms" in skey
                for x in o:
                    t = float(x[skey]) / (1000 if ms else 1)
                    found.append({"w": str(x[tkey]), "t": t})
                return
        if isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    return sorted(found, key=lambda x: x["t"])


def norm(s: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", s.lower())


def detect_kicks(x: np.ndarray, sr: int) -> list[float]:
    low = sg.sosfilt(sg.butter(4, 140, "lowpass", fs=sr, output="sos"), x)
    env = np.abs(sg.hilbert(low))
    hop = sr // 200
    env = env[: len(env) // hop * hop].reshape(-1, hop).max(1)
    onset = np.clip(np.diff(env, prepend=env[0]), 0, None)
    peaks, _ = sg.find_peaks(onset, height=onset.max() * 0.18, distance=int(0.3 * 200))
    return [p / 200 for p in peaks]


def postprocess(meta, audio: bytes):
    DATA.mkdir(exist_ok=True)
    # 이전 데모 음원 보관
    demo = DATA / "demo"
    if (DATA / "song.mp3").exists() and not (demo / "song.mp3").exists():
        demo.mkdir(exist_ok=True)
        for f in ("song.mp3", "song.wav", "lyrics.lrc"):
            if (DATA / f).exists():
                shutil.move(str(DATA / f), str(demo / f))
        print(f"ℹ️  이전 데모 음원은 {demo} 로 옮겼습니다.")

    mp3 = DATA / "song.mp3"
    mp3.write_bytes(audio)
    wav = DATA / "song.wav"
    subprocess.run([str(FFMPEG), "-y", "-hide_banner", "-loglevel", "error", "-i", str(mp3), "-ar", "44100", "-ac", "2", str(wav)], check=True)
    sr, x = wavfile.read(wav)
    xm = x.astype(np.float64).mean(1) / 32768
    duration = len(xm) / sr

    # 섹션 경계 (요청한 길이대로 생성되므로 그대로 사용)
    sections, t = [], 0.0
    for name, bars, _, _ in PLAN:
        sections.append({"name": name, "start": t, "end": t + bars * BAR_MS / 1000})
        t += bars * BAR_MS / 1000
    sections[-1]["end"] = min(sections[-1]["end"], duration)

    # 가사 타이밍: 단어 타임스탬프가 있으면 사용, 없으면 섹션 안에 고르게 배치
    words = find_words(meta) if meta else []
    print(f"⏱️  단어 타임스탬프 {len(words)}개")
    lyrics = []
    wi = 0
    for (name, bars, _, lines), sec in zip(PLAN, sections):
        shown = [(d, s) for d, s in lines if d]
        span = sec["end"] - sec["start"]
        for i, (disp, sung) in enumerate(shown):
            guess = sec["start"] + span * (0.04 + 0.92 * i / max(len(shown), 1))
            t0 = guess
            if words:
                first = norm(sung.split()[0])
                cands = [j for j in range(wi, len(words))
                         if norm(words[j]["w"]).startswith(first[:2]) and sec["start"] - 1 <= words[j]["t"] < sec["end"]]
                if cands:
                    wi = cands[0] + 1
                    t0 = words[cands[0]]["t"]
            lyrics.append({"t": round(t0, 3), "text": disp})
    lyrics.sort(key=lambda e: e["t"])
    for i, e in enumerate(lyrics):
        nxt = lyrics[i + 1]["t"] if i + 1 < len(lyrics) else duration
        e["end"] = round(min(nxt - 0.1, e["t"] + 6), 3)

    kicks = detect_kicks(xm, sr)
    meta_out = {
        "bpm": BPM, "duration": duration, "sections": sections, "lyrics": lyrics, "kicks": kicks,
        "beats": [i * 60 / BPM for i in range(int(duration * BPM / 60))],
        "source": "elevenlabs music_v2_5",
    }
    BUILD.mkdir(exist_ok=True)
    (BUILD / "song.json").write_text(json.dumps(meta_out, ensure_ascii=False, indent=1), encoding="utf-8")
    if meta:
        (BUILD / "elevenlabs_meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1)[:2_000_000], encoding="utf-8")

    def fmt(s):
        return f"{int(s // 60):02d}:{s % 60:05.2f}"

    (DATA / "lyrics.lrc").write_text("\n".join(f"[{fmt(e['t'])}]{e['text']}" for e in lyrics) + f"\n[{fmt(duration)}]\n", encoding="utf-8")
    print(f"✅ 완료: {mp3} ({duration:.1f}초), 킥 {len(kicks)}개 감지, 가사 {len(lyrics)}줄")
    if not words:
        print("⚠️  단어 타임스탬프가 없어 가사를 섹션 안에 고르게 배치했습니다. 정확히 맞추려면 sync.html 을 쓰세요.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="요청 내용만 출력 (API 호출 안 함)")
    ap.add_argument("--reparse", action="store_true", help="저장된 응답으로 후처리만 다시 실행")
    a = ap.parse_args()

    body = build_request()
    total = sum(c["duration_ms"] for c in body["composition_plan"]["chunks"]) / 1000
    if a.dry_run:
        print(json.dumps(body, ensure_ascii=False, indent=1))
        print(f"\n총 길이 {total:.1f}초, 섹션 {len(body['composition_plan']['chunks'])}개 (예상 크레딧 약 {int(total / 60 * 900)})")
        return
    if a.reparse:
        headers = json.loads(RAW_HDR.read_text(encoding="utf-8"))
        data = RAW.read_bytes()
    else:
        headers, data = call_api(body)
    meta, audio = split_response(headers, data)
    if not audio:
        sys.exit(f"응답에서 오디오를 찾지 못했습니다. {RAW} 를 확인하세요.")
    postprocess(meta, audio)


if __name__ == "__main__":
    main()
