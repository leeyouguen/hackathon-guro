# 🎬 M.O.R.E 뮤직비디오 제작 도구

가사(`data/.가사.xlsx`) → **음원** → **뮤직비디오** → **YouTube 업로드**

```bash
cd tools/mv
npm install                                   # 처음 한 번 (ffmpeg 포함)
python -m venv .venv && .venv/Scripts/python -m pip install numpy scipy   # 처음 한 번
```

## ⚡ 빠른 경로: 데모 음원 + 스토리 뮤직비디오 자동 생성

음악 AI 없이 이 폴더 안에서 전부 만듭니다. 결과물은 **데모 수준**입니다.

```bash
.venv/Scripts/python make-song.py            # data/song.mp3, data/lyrics.lrc 생성 (약 1분)
.venv/Scripts/python make-story-video.py     # out/mv.mp4, out/thumbnail.jpg 생성 (약 15분)
```

- **음원** (`make-song.py`): 힙합(트랩), 하우스(정박 킥, 오프비트 베이스), EDM(빌드업, 드롭, 슈퍼소우)을 섞은 124 BPM 곡입니다. 반주는 코드로 직접 합성합니다.
- **보컬**: Windows 한국어 여성 음성(Microsoft Heami)을 박자에 맞춰 배치하고 보컬 찹·더블링·리버브를 입힙니다. **실제 가수의 노래가 아니라 기계 음성 랩·챈트**입니다.
- **영상** (`make-story-video.py`): '부정적인 나에게서 벗어나기'를 주제로 한 모션그래픽입니다. 어둠 → 균열 → 탈피(드롭) → 일출·왕관 → 해방 순서로 흐르고, 화면이 킥 드럼에 반응합니다.
  - `--start 60 --preview 20`: 일부 구간만 빠르게 확인합니다.
  - `--stills 10,70,107`: 해당 시각의 장면을 이미지로 저장합니다(`build/stills.png`).
- 상업용 품질이 필요하면 아래 1~3단계처럼 실제 음원(음악 AI 유료 플랜 또는 가수 녹음)으로 바꾸세요. `make-video.mjs`는 어떤 음원이든 가사 영상으로 만들어 줍니다.

## 1단계. 음원 만들기 (직접)

1. `data/suno-prompt.md`의 **스타일**, **제목**, **가사**를 음악 AI(Suno 등)에 붙여넣어 곡을 생성합니다.
2. 상업적으로 쓰려면 **유료 플랜에서 생성**해야 합니다(약관 확인).
3. 마음에 드는 버전을 `data/song.mp3`로 저장합니다.
4. (선택) 배경으로 쓸 이미지(앨범 커버 등)를 `data/cover.jpg`로 저장합니다.

## 2단계. 가사 타이밍 맞추기

1. `tools/mv/sync.html`을 브라우저로 엽니다(더블클릭).
2. `data/song.mp3`를 고르고, 재생하면서 각 줄이 시작될 때 <kbd>Space</kbd>를 누릅니다.
   - <kbd>Backspace</kbd>는 마지막 표시 취소, <kbd>←</kbd>는 3초 뒤로 갑니다.
   - 곡에서 반복되는 부분이 가사 목록과 다르면 화면의 가사 칸을 실제 곡 순서대로 고친 뒤 **가사 적용**을 누르세요.
3. **LRC 저장**을 누르면 `lyrics.lrc`가 내려받아집니다. 이 파일을 `data/lyrics.lrc`로 옮깁니다.

## 3단계. 뮤직비디오 만들기

```bash
# 앞 30초만 빠르게 미리보기
node make-video.mjs --audio ../../data/song.mp3 --lrc ../../data/lyrics.lrc --title "M.O.R.E" --artist "아티스트명" --preview 30

# 전체 렌더링 (곡 길이의 2배 정도 시간이 걸립니다)
node make-video.mjs --audio ../../data/song.mp3 --lrc ../../data/lyrics.lrc --title "M.O.R.E" --artist "아티스트명" --bg ../../data/cover.jpg
```

결과물은 `out/mv.mp4`(1920×1080, 30fps, H.264/AAC, YouTube 권장 규격)와 `out/thumbnail.jpg`(1280×720)입니다.

| 옵션 | 설명 |
| --- | --- |
| `--audio` | 곡 파일 (필수) |
| `--lrc` | 가사 타이밍. 없으면 `lyrics.txt`를 곡 길이에 고르게 배치합니다(임시용). |
| `--bg` | 배경 이미지. 없으면 움직이는 그라데이션을 씁니다. |
| `--title`, `--artist` | 타이틀 카드와 우상단 표시 문구 |
| `--preview N` | 앞 N초만 빠르게 렌더링 |
| `--out` | 출력 경로 (기본 `out/mv.mp4`) |

## 4단계. YouTube 업로드

### 업로드 준비 (처음 한 번)

1. [Google Cloud Console](https://console.cloud.google.com/)에서 프로젝트를 만듭니다.
2. **API 및 서비스 → 라이브러리**에서 **YouTube Data API v3**를 사용 설정합니다.
3. **OAuth 동의 화면**을 설정합니다. 유형은 '외부'로 하고, **테스트 사용자**에 업로드할 Google 계정을 추가합니다.
4. **사용자 인증 정보 → OAuth 클라이언트 ID 만들기**에서 유형을 **데스크톱 앱**으로 고릅니다.
5. JSON을 내려받아 `tools/mv/client_secret.json`으로 저장합니다. 이 파일은 git에서 제외됩니다.

### 업로드

```bash
# 기본: 비공개(private) 업로드 → YouTube Studio에서 확인한 뒤 공개로 전환
node upload-youtube.mjs --video out/mv.mp4 --thumbnail out/thumbnail.jpg \
  --title "M.O.R.E (I CAN DO IT)" --description-file description.txt

# 바로 공개하려면
node upload-youtube.mjs ... --privacy public
```

- 처음 실행하면 브라우저 로그인 주소가 나옵니다. 허용하면 토큰이 `.youtube-token.json`에 저장되고, 이 파일도 git에서 제외됩니다.
- 'AI로 만든 콘텐츠' 공개(`containsSyntheticMedia`)는 기본으로 켜져 있습니다. 끄려면 `--no-ai-disclosure`를 붙입니다.
- 썸네일을 직접 지정하려면 YouTube 채널이 전화번호로 인증되어 있어야 합니다.
- 인증받지 않은(검수 전) Google Cloud 앱으로 올린 영상은 YouTube가 **비공개로 잠글 수 있습니다**. 공개 업로드가 막히면 YouTube Studio에서 직접 올리는 편이 가장 빠릅니다.
