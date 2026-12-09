"use client";

import { useEffect, useRef } from "react";

/* ------------------------------------------------------------------ *
 * 뮤니의 M.O.R.E — GET OUT!
 * M.O.R.E 곡에 맞춰 떨어지는 플라스틱 쓰레기와 부정적인 생각을
 * 뮤니의 잉크 방울로 터뜨리고, 꽃씨를 받아 '뮤니 하우스' 마을을 만든다.
 * ------------------------------------------------------------------ */

type Section = { name: string; start: number; end: number };
type Lyric = { t: number; end: number; text: string };
type SongMeta = { bpm: number; duration: number; sections: Section[]; lyrics: Lyric[]; beats: number[] };

type Kind = "trash" | "word" | "flower";
type Item = {
  id: number;
  kind: Kind;
  variant: number;
  label?: string;
  x: number;
  hitTime: number; // 땅에 닿는 시각 (= 박자)
  spawnTime: number;
  state: "fall" | "popped" | "landed" | "caught";
  stateAt: number;
  spin: number;
};
type Bubble = { x: number; y: number; r: number; perfect: boolean; born: number; dead: boolean };
type Floater = { x: number; y: number; text: string; color: string; born: number; size: number };
type Flower = { x: number; variant: number; born: number };

const W = 960;
const H = 540;
const GROUND_Y = 468;
const MUNI_Y = 420;
// 단계별 난이도: fall = 화면 위에서 땅까지 걸리는 시간(초), keepEvery = 쓰레기 N개 중 1개만 남김
type Level = { name: string; desc: string; fall: number; keepEvery: number; perfect: number; clear: number };
const LEVELS: Level[] = [
  { name: "초보", desc: "천천히, 적게 떨어져요", fall: 3.8, keepEvery: 2, perfect: 0.14, clear: 0.5 },
  { name: "보통", desc: "조금 빨라지고 많아져요", fall: 3.0, keepEvery: 1, perfect: 0.12, clear: 0.55 },
  { name: "어려움", desc: "원래 속도", fall: 2.3, keepEvery: 1, perfect: 0.1, clear: 0.6 },
  { name: "마스터", desc: "아주 빠르게!", fall: 1.7, keepEvery: 1, perfect: 0.08, clear: 0.7 },
];
const SPAWN_Y = -50;
const NEG_WORDS = ["우울", "포기", "불안", "자책", "걱정", "비교", "못해", "실패", "두려움", "부정"];
const FONT = "'Malgun Gothic','Apple SD Gothic Neo','Noto Sans KR',system-ui,sans-serif";
const MUNI_BLUE = "#2851a8";

// ---------------------------------------------------------------- 유틸
function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const clamp = (v: number, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const ease = (t: number) => t * t * (3 - 2 * t);
function mixColor(a: [number, number, number], b: [number, number, number], t: number) {
  return `rgb(${lerp(a[0], b[0], t) | 0},${lerp(a[1], b[1], t) | 0},${lerp(a[2], b[2], t) | 0})`;
}

function sectionAt(meta: SongMeta, t: number) {
  return meta.sections.find((s) => t >= s.start && t < s.end)?.name ?? "end";
}

/** 박자 지도로 떨어질 물건 목록을 만든다 (항상 같은 패턴). */
function buildChart(meta: SongMeta, level: Level): Item[] {
  const FALL = level.fall;
  let hazardCount = 0;
  const rnd = mulberry32(2024);
  const items: Item[] = [];
  const lanes = 9;
  let lastLane = 4;
  let id = 0;
  const laneX = (l: number) => 90 + (l * (W - 180)) / (lanes - 1);
  const pickLane = () => {
    let l = lastLane + Math.round((rnd() - 0.5) * 6);
    l = Math.max(0, Math.min(lanes - 1, l));
    if (l === lastLane) l = (l + 3) % lanes;
    lastLane = l;
    return l;
  };
  meta.beats.forEach((tb, i) => {
    if (tb < FALL + 0.3) return;
    const s = sectionAt(meta, tb);
    let kind: Kind | null = null;
    switch (s) {
      case "intro":
        if (i % 4 === 0) kind = "trash";
        break;
      case "chorus1":
        if (i % 2 === 0) kind = "trash";
        break;
      case "verse1":
        if (i % 2 === 0) kind = i % 4 === 0 ? "word" : "trash";
        break;
      case "build":
        kind = i % 2 === 0 ? "word" : "trash";
        break;
      case "drop1":
      case "drop2":
        kind = i % 4 === 1 ? "flower" : "trash";
        break;
      case "verse2":
        if (i % 2 === 0) kind = i % 4 === 0 ? "flower" : "trash";
        break;
    }
    if (!kind) return;
    if (kind !== "flower" && hazardCount++ % level.keepEvery !== 0) return; // 초보 단계는 쓰레기 수를 줄임
    items.push({
      id: id++,
      kind,
      variant: Math.floor(rnd() * 4),
      label: kind === "word" ? NEG_WORDS[Math.floor(rnd() * NEG_WORDS.length)] : undefined,
      x: laneX(pickLane()),
      hitTime: tb,
      spawnTime: tb - FALL,
      state: "fall",
      stateAt: 0,
      spin: (rnd() - 0.5) * 2,
    });
  });
  return items;
}

// ---------------------------------------------------------------- 그리기
/** 크레용처럼 살짝 흔들리는 선 */
function crayonStroke(ctx: CanvasRenderingContext2D, pts: [number, number][], color: string, width: number, seed: number, closed = false) {
  const rnd = mulberry32(seed);
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineCap = "round";
  ctx.lineJoin = "round";
  for (let pass = 0; pass < 2; pass++) {
    ctx.lineWidth = width * (pass ? 0.55 : 1);
    ctx.globalAlpha = pass ? 0.55 : 0.9;
    ctx.beginPath();
    const all = closed ? [...pts, pts[0]] : pts;
    all.forEach(([x, y], i) => {
      const jx = x + (rnd() - 0.5) * width * 0.6;
      const jy = y + (rnd() - 0.5) * width * 0.6;
      if (i === 0) ctx.moveTo(jx, jy);
      else ctx.lineTo(jx, jy);
    });
    ctx.stroke();
  }
  ctx.restore();
}

/** 뮤니 (상표 도형: 둥근 머리, 흘러내리는 몸, 아래쪽 물방울) */
function drawMuni(ctx: CanvasRenderingContext2D, x: number, y: number, s: number, squash: number, blink: boolean, look = 0) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(s * (1 + squash * 0.08), s * (1 - squash * 0.08));
  ctx.translate(-50, -100);
  ctx.fillStyle = MUNI_BLUE;
  ctx.beginPath();
  ctx.moveTo(8, 52);
  ctx.bezierCurveTo(8, 18, 30, 0, 52, 0);
  ctx.bezierCurveTo(76, 0, 94, 20, 94, 48);
  ctx.lineTo(94, 80);
  ctx.bezierCurveTo(95, 92, 80, 93, 79, 82);
  ctx.lineTo(78, 74);
  ctx.bezierCurveTo(75, 62, 63, 60, 57, 67);
  ctx.bezierCurveTo(50, 75, 35, 71, 31, 86);
  ctx.bezierCurveTo(29, 100, 6, 102, 5, 90);
  ctx.closePath();
  ctx.fill();
  ctx.beginPath();
  ctx.arc(88, 100, 5.5, 0, Math.PI * 2);
  ctx.fill();
  ctx.fillStyle = "#fff";
  for (const ex of [40, 62]) {
    ctx.beginPath();
    ctx.ellipse(ex + look * 3, 38, 5, blink ? 1 : 7, 0, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

function drawTrash(ctx: CanvasRenderingContext2D, it: Item, x: number, y: number, rot: number, alpha = 1) {
  ctx.save();
  ctx.translate(x, y);
  ctx.rotate(rot);
  ctx.globalAlpha = alpha;
  ctx.lineWidth = 3;
  ctx.strokeStyle = "#3d3f47";
  switch (it.variant) {
    case 0: // 페트병
      ctx.fillStyle = "rgba(170,210,235,0.85)";
      ctx.beginPath();
      ctx.roundRect(-11, -22, 22, 40, 7);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#e04848";
      ctx.fillRect(-6, -30, 12, 8);
      ctx.fillStyle = "rgba(255,255,255,0.8)";
      ctx.fillRect(-11, -4, 22, 9);
      break;
    case 1: // 비닐봉지
      ctx.fillStyle = "rgba(235,235,240,0.9)";
      ctx.beginPath();
      ctx.moveTo(-18, -10);
      ctx.quadraticCurveTo(-22, 20, 0, 22);
      ctx.quadraticCurveTo(22, 20, 18, -10);
      ctx.lineTo(10, -10);
      ctx.quadraticCurveTo(8, -26, 4, -10);
      ctx.lineTo(-4, -10);
      ctx.quadraticCurveTo(-8, -26, -10, -10);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      break;
    case 2: // 일회용 컵
      ctx.fillStyle = "rgba(255,255,255,0.92)";
      ctx.beginPath();
      ctx.moveTo(-15, -18);
      ctx.lineTo(15, -18);
      ctx.lineTo(10, 20);
      ctx.lineTo(-10, 20);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.strokeStyle = "#e25b9c";
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(4, -18);
      ctx.lineTo(10, -34);
      ctx.stroke();
      ctx.fillStyle = "#7a5a3a";
      ctx.fillRect(-13, -12, 26, 5);
      break;
    default: // 캔
      ctx.fillStyle = "#c9ccd4";
      ctx.beginPath();
      ctx.roundRect(-12, -18, 24, 36, 4);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#ff8a3d";
      ctx.fillRect(-12, -6, 24, 12);
  }
  ctx.restore();
}

function drawWord(ctx: CanvasRenderingContext2D, label: string, x: number, y: number, alpha = 1, scale = 1) {
  ctx.save();
  ctx.translate(x, y);
  ctx.scale(scale, scale);
  ctx.globalAlpha = alpha;
  ctx.fillStyle = "rgba(30,30,40,0.88)";
  ctx.beginPath();
  for (let k = 0; k < 7; k++) {
    const a = (k / 7) * Math.PI * 2;
    ctx.ellipse(Math.cos(a) * 22, Math.sin(a) * 10, 20, 15, 0, 0, Math.PI * 2);
  }
  ctx.fill();
  ctx.fillStyle = "#b9b6c4";
  ctx.font = `bold 17px ${FONT}`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(label, 0, 1);
  ctx.restore();
}

const FLOWER_COLORS = ["#7a3df0", "#ff5aa5", "#ff8a1f", "#35b6ff"];
function drawFlower(ctx: CanvasRenderingContext2D, x: number, y: number, variant: number, size = 1, stem = 0) {
  ctx.save();
  ctx.translate(x, y);
  if (stem > 0) {
    ctx.strokeStyle = "#2e9a4a";
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(0, 0);
    ctx.quadraticCurveTo(4, stem / 2, 0, stem);
    ctx.stroke();
    ctx.fillStyle = "#3dbb5b";
    ctx.beginPath();
    ctx.ellipse(7, stem * 0.6, 8, 4, -0.5, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.scale(size, size);
  ctx.fillStyle = FLOWER_COLORS[variant % 4];
  for (let k = 0; k < 8; k++) {
    ctx.save();
    ctx.rotate((k / 8) * Math.PI * 2);
    ctx.beginPath();
    ctx.ellipse(0, -11, 5.5, 10, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  }
  ctx.fillStyle = "#ff3b3b";
  ctx.beginPath();
  ctx.ellipse(0, 0, 7, 5, 0, 0, Math.PI * 2);
  ctx.fill();
  ctx.restore();
}

function drawMuniHouse(ctx: CanvasRenderingContext2D, x: number, y: number, s: number, alpha: number) {
  if (alpha <= 0.01) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.translate(x, y);
  ctx.scale(s, s);
  ctx.fillStyle = "#ffb3d1";
  ctx.beginPath();
  ctx.moveTo(-60, 0);
  ctx.lineTo(-58, -80);
  ctx.lineTo(0, -135);
  ctx.lineTo(60, -82);
  ctx.lineTo(62, 0);
  ctx.closePath();
  ctx.fill();
  // 지붕 낙서 테두리
  const roof: [number, number][] = [];
  for (let k = 0; k <= 24; k++) {
    const t = k / 24;
    const px = t < 0.5 ? lerp(-64, 0, t * 2) : lerp(0, 66, (t - 0.5) * 2);
    const py = t < 0.5 ? lerp(-80, -140, t * 2) : lerp(-140, -82, (t - 0.5) * 2);
    roof.push([px + Math.sin(k * 2.3) * 4, py + Math.cos(k * 1.7) * 4]);
  }
  crayonStroke(ctx, roof, "#ffa63a", 7, 9);
  // 창문
  ctx.strokeStyle = "#fff3f8";
  ctx.lineWidth = 5;
  ctx.strokeRect(-26, -72, 52, 46);
  ctx.beginPath();
  ctx.moveTo(0, -72);
  ctx.lineTo(0, -26);
  ctx.moveTo(-26, -49);
  ctx.lineTo(26, -49);
  ctx.stroke();
  ctx.fillStyle = "#e0478f";
  ctx.font = `bold 13px ${FONT}`;
  ctx.textAlign = "center";
  ctx.fillText("MMUNI HOUSE", 0, -92);
  ctx.restore();
}

function drawPickyHouse(ctx: CanvasRenderingContext2D, x: number, y: number, alpha: number) {
  if (alpha <= 0.01) return;
  ctx.save();
  ctx.globalAlpha = alpha;
  ctx.fillStyle = "#4a4c55";
  ctx.fillRect(x - 55, y - 150, 110, 150);
  ctx.fillStyle = "#3a3c44";
  ctx.fillRect(x - 70, y - 170, 140, 24);
  ctx.fillStyle = "#6b6e78";
  for (let r = 0; r < 4; r++) for (let c = 0; c < 3; c++) ctx.fillRect(x - 42 + c * 30, y - 135 + r * 32, 18, 18);
  ctx.fillStyle = "#9a9ca6";
  ctx.font = `bold 14px ${FONT}`;
  ctx.textAlign = "center";
  ctx.fillText("PICKY HOUSE", x, y - 176);
  ctx.restore();
}

// ---------------------------------------------------------------- 컴포넌트
export default function MmuniGame() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current!;
    const ctx = canvas.getContext("2d")!;
    let raf = 0;
    let disposed = false;

    // ---- 화면 크기 (고해상도 대응)
    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const rect = canvas.getBoundingClientRect();
      canvas.width = Math.round(rect.width * dpr);
      canvas.height = Math.round(rect.height * dpr);
    };
    resize();
    window.addEventListener("resize", resize);

    // ---- 상태
    const audio = new Audio("/game/song.mp3");
    audio.preload = "auto";
    let meta: SongMeta | null = null;
    // ?demo : 자동 플레이(시연/테스트용), ?demo&t=70 : 70초부터
    const params = new URLSearchParams(window.location.search);
    const demo = params.has("demo");
    const demoStart = Number(params.get("t") || 0);
    let mode: "loading" | "title" | "play" | "pause" | "result" = "loading";
    let items: Item[] = [];
    let bubbles: Bubble[] = [];
    let floaters: Floater[] = [];
    let flowers: Flower[] = [];
    let muniX = W / 2;
    let muniVX = 0;
    let lastShot = -1;
    let score = 0;
    let combo = 0;
    let maxCombo = 0;
    let perfects = 0;
    let popped = 0;
    let missed = 0;
    let caught = 0;
    let flowerTotal = 0;
    let trashTotal = 0;
    let bloom = 0; // 0 = 쓰레기 세상, 1 = 뮤니 하우스 마을
    let shake = 0;
    let flash = 0;
    let dropBlastDone = { drop1: false, drop2: false };
    let unlocked = clamp(Number(localStorage.getItem("mmuni-more-unlocked") || 0), 0, LEVELS.length - 1);
    let level = 0; // 처음엔 항상 초보부터 (시작 화면에서 열린 단계 선택 가능)
    const bestKey = () => `mmuni-more-best-${level}`;
    let best = Number(localStorage.getItem(bestKey()) || 0);
    let cleared = false;
    let FALL = LEVELS[level].fall;
    const setLevel = (l: number) => {
      level = clamp(l, 0, unlocked);
      FALL = LEVELS[level].fall;
      best = Number(localStorage.getItem(bestKey()) || 0);
    };
    if (demo && params.has("stage")) {
      unlocked = LEVELS.length - 1;
      setLevel(Number(params.get("stage")) - 1);
    }
    let resultRank = "";
    let newBest = false;
    const keys = new Set<string>();
    let touchX: number | null = null;

    // 오디오 시계 (currentTime은 갱신이 거칠어서 보간)
    let clockBase = 0;
    let clockStamp = 0;
    const songTime = () => {
      if (audio.paused) return audio.currentTime;
      const now = performance.now();
      const at = audio.currentTime;
      if (Math.abs(at - clockBase) > 0.0001) {
        clockBase = at;
        clockStamp = now;
      }
      return clockBase + Math.min(0.25, (now - clockStamp) / 1000); // 버퍼링 중에는 앞서 나가지 않게
    };

    fetch("/game/song.json")
      .then((r) => r.json())
      .then((m: SongMeta) => {
        meta = m;
        mode = "title";
        if (demo) start();
      });
    audio.addEventListener("ended", () => finish());

    function reset() {
      FALL = LEVELS[level].fall;
      items = buildChart(meta!, LEVELS[level]);
      if (demo && demoStart > 0) items = items.filter((i) => i.spawnTime >= demoStart); // 중간부터 시작하면 지난 물건은 제외
      trashTotal = items.filter((i) => i.kind !== "flower").length;
      flowerTotal = items.filter((i) => i.kind === "flower").length;
      bubbles = [];
      floaters = [];
      flowers = [];
      muniX = W / 2;
      score = combo = maxCombo = perfects = popped = missed = caught = 0;
      bloom = 0;
      lastShot = -1;
      dropBlastDone = { drop1: false, drop2: false };
    }

    function start() {
      if (!meta) return;
      reset();
      audio.currentTime = demo ? demoStart : 0;
      void audio.play().catch(() => {
        mode = "title"; // 자동재생이 막히면 시작 화면으로
      });
      mode = "play";
    }

    /** 달성도 = 정화율 70% + 꽃 받기 30% */
    function achievement() {
      const clean = trashTotal ? popped / trashTotal : 0;
      const fl = flowerTotal ? caught / flowerTotal : 0;
      return clean * 0.7 + fl * 0.3;
    }

    /** 결과 화면에서 계속: 클리어했으면 다음 단계, 아니면 같은 단계 다시 */
    function next() {
      if (cleared && level + 1 < LEVELS.length) setLevel(level + 1);
      start();
    }

    function finish() {
      if (mode !== "play") return;
      const total = achievement();
      resultRank = total >= 0.9 ? "S" : total >= 0.75 ? "A" : total >= 0.55 ? "B" : "C";
      cleared = total >= LEVELS[level].clear;
      if (cleared && !demo && level + 1 > unlocked && level + 1 < LEVELS.length) {
        unlocked = level + 1;
        localStorage.setItem("mmuni-more-unlocked", String(unlocked));
      }
      newBest = !demo && score > 0 && score > best;
      if (newBest) {
        best = score;
        localStorage.setItem(bestKey(), String(best));
      }
      mode = "result";
    }

    function addFloater(x: number, y: number, text: string, color: string, size = 22) {
      floaters.push({ x, y, text, color, born: performance.now() / 1000, size });
    }

    function nearestBeatDelta(t: number) {
      if (!meta) return 9;
      let best = 9;
      for (const b of meta.beats) {
        const d = Math.abs(b - t);
        if (d < best) best = d;
        if (b > t + 1) break;
      }
      return best;
    }

    function shoot() {
      const t = songTime();
      if (t - lastShot < 0.11) return;
      lastShot = t;
      const perfect = nearestBeatDelta(t) < LEVELS[level].perfect;
      bubbles.push({ x: muniX, y: MUNI_Y - 70, r: perfect ? 20 : 12, perfect, born: t, dead: false });
    }

    function popItem(it: Item, t: number, bubble: Bubble | null, auto = false) {
      it.state = "popped";
      it.stateAt = t;
      popped++;
      combo++;
      maxCombo = Math.max(maxCombo, combo);
      const mult = 1 + Math.min(combo, 50) / 10;
      const base = it.kind === "word" ? 150 : 100;
      const perfect = bubble?.perfect ?? false;
      score += Math.round(base * mult * (perfect ? 2 : 1));
      if (perfect) perfects++;
      const y = lerp(SPAWN_Y, GROUND_Y - 20, clamp((t - it.spawnTime) / FALL));
      if (auto) return;
      addFloater(it.x, y - 10, perfect ? "PERFECT!" : it.kind === "word" ? "GET OUT!" : "POP!", perfect ? "#ffd23f" : it.kind === "word" ? "#ff5a7a" : "#ffffff", perfect ? 26 : 20);
    }

    // ---- 입력
    const onKey = (e: KeyboardEvent) => {
      const k = e.key;
      if (["ArrowLeft", "ArrowRight", "ArrowUp", " ", "a", "d", "A", "D"].includes(k)) e.preventDefault();
      if (e.type === "keydown") {
        keys.add(k);
        if (mode === "title" && (k === "ArrowLeft" || k === "a" || k === "A")) setLevel(level - 1);
        if (mode === "title" && (k === "ArrowRight" || k === "d" || k === "D")) setLevel(level + 1);
        if (k === " " || k === "ArrowUp" || k === "j" || k === "J") {
          if (mode === "title") start();
          else if (mode === "result") next();
          else if (mode === "play") shoot();
          else if (mode === "pause") resume();
        }
        if ((k === "Escape" || k === "p" || k === "P") && mode === "play") pause();
        else if ((k === "Escape" || k === "p" || k === "P") && mode === "pause") resume();
        if ((k === "r" || k === "R") && (mode === "result" || mode === "pause")) start();
      } else keys.delete(k);
    };
    const toLogical = (clientX: number) => {
      const rect = canvas.getBoundingClientRect();
      return ((clientX - rect.left) / rect.width) * W;
    };
    const onPointerDown = (e: PointerEvent) => {
      canvas.setPointerCapture(e.pointerId);
      if (mode === "title") {
        // 시작 화면: 왼쪽/오른쪽 끝을 누르면 단계 변경, 가운데를 누르면 시작
        const lx = toLogical(e.clientX);
        if (lx < W * 0.2) return setLevel(level - 1);
        if (lx > W * 0.8) return setLevel(level + 1);
        return start();
      }
      if (mode === "result") return next();
      if (mode === "pause") return resume();
      touchX = toLogical(e.clientX);
      shoot();
    };
    const onPointerMove = (e: PointerEvent) => {
      if (e.buttons || e.pointerType === "touch") touchX = toLogical(e.clientX);
    };
    const onPointerUp = () => {
      touchX = null;
    };
    function pause() {
      audio.pause();
      mode = "pause";
    }
    function resume() {
      void audio.play();
      mode = "play";
    }
    const onVisibility = () => {
      if (document.hidden && mode === "play") pause();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("keyup", onKey);
    canvas.addEventListener("pointerdown", onPointerDown);
    canvas.addEventListener("pointermove", onPointerMove);
    canvas.addEventListener("pointerup", onPointerUp);
    document.addEventListener("visibilitychange", onVisibility);

    // ---- 갱신
    let prev = performance.now();
    function update(dt: number) {
      if (!meta || mode !== "play") return;
      const t = songTime();

      // 이동
      const left = keys.has("ArrowLeft") || keys.has("a") || keys.has("A");
      const right = keys.has("ArrowRight") || keys.has("d") || keys.has("D");
      if (demo) {
        // 가장 먼저 떨어질 물건 쪽으로 이동, 쓰레기는 박자에 맞춰 발사, 꽃씨는 받기
        const next = items.find((it) => it.state === "fall" && t >= it.spawnTime - 0.2 && it.hitTime > t + (it.kind === "flower" ? 0.05 : 0.45));
        if (next) touchX = next.x;
        if (next && next.kind !== "flower" && Math.abs(next.x - muniX) < 22 && t >= next.spawnTime + 0.3) shoot();
      }
      if (touchX !== null) {
        muniVX = clamp((touchX - muniX) * 12, -700, 700);
      } else {
        const target = (right ? 1 : 0) - (left ? 1 : 0);
        muniVX = lerp(muniVX, target * 560, clamp(dt * 14));
      }
      muniX = clamp(muniX + muniVX * dt, 50, W - 50);
      if (keys.has(" ") && t - lastShot > 0.16) shoot(); // 꾹 누르면 연사(퍼펙트는 박자에 맞춰 눌러야)

      // 드롭 순간: 화면의 쓰레기를 한꺼번에 GET OUT!
      for (const d of ["drop1", "drop2"] as const) {
        const sec = meta.sections.find((s) => s.name === d);
        if (sec && !dropBlastDone[d] && t >= sec.start) {
          dropBlastDone[d] = true;
          flash = 1;
          let n = 0;
          for (const it of items) {
            if (it.state === "fall" && it.kind !== "flower" && t >= it.spawnTime) {
              popItem(it, t, null, true);
              n++;
            }
          }
          addFloater(W / 2, 200, "GET OUT!", "#ffffff", 64);
          if (n) addFloater(W / 2, 260, `+${n} 정화`, "#fff6a8", 28);
        }
      }
      const sec = sectionAt(meta, t);
      if (sec === "build") shake = Math.max(shake, 2.5);

      // 방울
      for (const b of bubbles) {
        b.y -= 820 * dt;
        if (b.y < -40) b.dead = true;
      }

      // 물건
      for (const it of items) {
        if (it.state !== "fall" || t < it.spawnTime) continue;
        const p = (t - it.spawnTime) / FALL;
        const y = lerp(SPAWN_Y, GROUND_Y - 20, p);
        // 방울과 충돌
        for (const b of bubbles) {
          if (b.dead) continue;
          const rr = (it.kind === "word" ? 34 : 24) + b.r;
          if ((b.x - it.x) ** 2 + (b.y - y) ** 2 < rr * rr) {
            b.dead = !b.perfect; // 퍼펙트 방울은 관통
            if (it.kind === "flower") {
              it.state = "popped";
              it.stateAt = t;
              combo = 0;
              addFloater(it.x, y, "앗! 꽃씨는 받아요", "#ffb3d1", 18);
            } else popItem(it, t, b);
            break;
          }
        }
        if (it.state !== "fall") continue;
        // 뮤니가 꽃씨 받기 / 쓰레기에 맞기
        if (y > MUNI_Y - 95 && y < MUNI_Y + 10 && Math.abs(it.x - muniX) < 46) {
          if (it.kind === "flower") {
            it.state = "caught";
            it.stateAt = t;
            caught++;
            score += 300;
            flowers.push({ x: clamp(muniX + (Math.random() - 0.5) * 60, 30, W - 30), variant: it.variant, born: t });
            addFloater(muniX, MUNI_Y - 110, "꽃이 피었어요 🌸", "#ff7ab8", 20);
            continue;
          }
        }
        if (p >= 1) {
          it.state = "landed";
          it.stateAt = t;
          if (it.kind !== "flower") {
            missed++;
            combo = 0;
            shake = Math.max(shake, 4);
          }
        }
      }
      bubbles = bubbles.filter((b) => !b.dead);

      // 세상의 밝기 (정화율 × 곡 진행)
      const done = popped + missed;
      const ratio = done ? popped / done : 1;
      const phase = t >= (meta.sections.find((s) => s.name === "drop1")?.start ?? 999) ? 1 : 0.42;
      const target = clamp(ratio * phase + caught * 0.012);
      bloom = lerp(bloom, target, clamp(dt * 1.5));
      shake *= Math.pow(0.02, dt);
      flash *= Math.pow(0.04, dt);
    }

    // ---- 렌더
    function render(now: number) {
      const sx = canvas.width / W;
      const sy = canvas.height / H;
      ctx.setTransform(sx, 0, 0, sy, 0, 0);
      const t = meta && mode !== "title" && mode !== "loading" ? songTime() : now / 1000;
      const sec = meta && mode === "play" ? sectionAt(meta, t) : "intro";
      const b = mode === "title" || mode === "loading" ? 0.65 : bloom;
      // 박자 펄스
      let pulse = 0;
      if (meta && (mode === "play" || mode === "pause")) {
        const d = nearestBeatDelta(t);
        pulse = Math.exp(-d * 18);
      }

      ctx.save();
      if (shake > 0.1) ctx.translate((Math.random() - 0.5) * shake, (Math.random() - 0.5) * shake);

      // 하늘
      const dark = sec === "verse1" || sec === "build" ? 0.25 : 0;
      const sky = ctx.createLinearGradient(0, 0, 0, GROUND_Y);
      sky.addColorStop(0, mixColor([62, 64, 74], [255, 196, 222], b));
      sky.addColorStop(1, mixColor([118, 116, 112], [190, 232, 255], b));
      ctx.fillStyle = sky;
      ctx.fillRect(-10, -10, W + 20, GROUND_Y + 10);
      if (dark) {
        ctx.fillStyle = `rgba(10,8,20,${dark * (1 - b)})`;
        ctx.fillRect(-10, -10, W + 20, GROUND_Y + 10);
      }
      // 해
      if (b > 0.2) {
        ctx.save();
        ctx.globalAlpha = clamp((b - 0.2) * 1.5);
        ctx.fillStyle = "#ffe36b";
        ctx.beginPath();
        ctx.arc(330, 150, 38 + pulse * 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
      // 스모그
      ctx.save();
      ctx.globalAlpha = 0.55 * (1 - b);
      ctx.fillStyle = "#2a2b31";
      for (let k = 0; k < 7; k++) {
        const cx = ((k * 173 + t * 12) % (W + 300)) - 150;
        ctx.beginPath();
        ctx.ellipse(cx, 70 + (k % 3) * 34, 120, 34, 0, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      // 집들
      drawPickyHouse(ctx, 150, GROUND_Y, 1 - ease(clamp(b * 1.4)));
      drawMuniHouse(ctx, 800, GROUND_Y, 0.8 + 0.25 * ease(b), ease(clamp((b - 0.25) * 1.6)));
      // 나무
      for (const [tx, th] of [
        [330, 120],
        [620, 150],
        [930, 100],
      ] as const) {
        const g = ease(clamp((b - 0.35) * 2));
        if (g <= 0) continue;
        ctx.fillStyle = "#8a5a32";
        ctx.fillRect(tx - 6, GROUND_Y - th * g, 12, th * g);
        ctx.fillStyle = tx === 620 ? "#2e9a4a" : "#57c26b";
        ctx.beginPath();
        ctx.arc(tx, GROUND_Y - th * g, 34 * g, 0, Math.PI * 2);
        ctx.fill();
      }

      // 땅: 쓰레기 더미 → 풀밭
      ctx.fillStyle = mixColor([84, 80, 76], [120, 205, 110], b);
      ctx.fillRect(-10, GROUND_Y, W + 20, H - GROUND_Y + 10);
      crayonStroke(
        ctx,
        Array.from({ length: 40 }, (_, k) => [k * 25, GROUND_Y + Math.sin(k * 1.3) * 3] as [number, number]),
        mixColor([60, 58, 55], [60, 160, 70], b),
        6,
        3,
      );
      // 쌓인 쓰레기
      if (meta) {
        for (const it of items) {
          if (it.state !== "landed" || it.kind === "flower") continue;
          const fade = 1 - clamp((b - 0.6) * 2.5); // 마을이 살아나면 치워짐
          if (fade <= 0) continue;
          if (it.kind === "word") drawWord(ctx, it.label!, it.x, GROUND_Y + 8, 0.75 * fade, 0.8);
          else drawTrash(ctx, it, it.x, GROUND_Y + 6, 1.2 + it.spin, fade);
        }
      }
      // 피어난 꽃
      for (const f of flowers) {
        const g = ease(clamp((t - f.born) * 2.5));
        drawFlower(ctx, f.x, GROUND_Y - 30 * g, f.variant, 0.9 * g + pulse * 0.08, 30 * g);
      }

      // 떨어지는 물건
      if (meta && (mode === "play" || mode === "pause")) {
        for (const it of items) {
          if (t < it.spawnTime) continue;
          const p = clamp((t - it.spawnTime) / FALL);
          const y = lerp(SPAWN_Y, GROUND_Y - 20, p);
          if (it.state === "fall") {
            // 박자 가이드: 땅에 닿을 곳 표시
            if (p > 0.55) {
              ctx.save();
              ctx.globalAlpha = (p - 0.55) * 0.9;
              ctx.strokeStyle = it.kind === "flower" ? "#ff7ab8" : "#ffffff";
              ctx.lineWidth = 2;
              ctx.beginPath();
              ctx.ellipse(it.x, GROUND_Y + 4, 22 * (1.6 - p * 0.6), 5, 0, 0, Math.PI * 2);
              ctx.stroke();
              ctx.restore();
            }
            if (it.kind === "trash") drawTrash(ctx, it, it.x, y, it.spin * t);
            else if (it.kind === "word") drawWord(ctx, it.label!, it.x, y, 1, 1 + pulse * 0.06);
            else {
              ctx.save();
              ctx.globalAlpha = 0.35;
              ctx.fillStyle = "#fff";
              ctx.beginPath();
              ctx.arc(it.x, y, 24 + pulse * 4, 0, Math.PI * 2);
              ctx.fill();
              ctx.restore();
              drawFlower(ctx, it.x, y, it.variant, 0.9 + pulse * 0.1);
            }
          } else if (it.state === "popped") {
            const k = (t - it.stateAt) / 0.35;
            if (k < 1 && k >= 0) {
              ctx.save();
              ctx.globalAlpha = 1 - k;
              ctx.strokeStyle = it.kind === "word" ? "#ff5a7a" : MUNI_BLUE;
              ctx.lineWidth = 4;
              for (let s = 0; s < 8; s++) {
                const a = (s / 8) * Math.PI * 2;
                ctx.beginPath();
                ctx.moveTo(it.x + Math.cos(a) * 12 * (1 + k * 2), y + Math.sin(a) * 12 * (1 + k * 2));
                ctx.lineTo(it.x + Math.cos(a) * 22 * (1 + k * 2.4), y + Math.sin(a) * 22 * (1 + k * 2.4));
                ctx.stroke();
              }
              ctx.restore();
            }
          }
        }
      }

      // 잉크 방울
      for (const bb of bubbles) {
        ctx.save();
        ctx.fillStyle = bb.perfect ? "#ffd23f" : MUNI_BLUE;
        ctx.globalAlpha = 0.95;
        ctx.beginPath();
        ctx.arc(bb.x, bb.y, bb.r, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = "rgba(255,255,255,0.7)";
        ctx.beginPath();
        ctx.arc(bb.x - bb.r * 0.35, bb.y - bb.r * 0.35, bb.r * 0.28, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // 뮤니
      if (mode === "play" || mode === "pause" || mode === "result") {
        const blink = Math.sin(now / 900) > 0.985;
        drawMuni(ctx, muniX, MUNI_Y + 8, 0.95, pulse, blink, clamp(muniVX / 400, -1, 1));
      }

      // 섬광
      if (flash > 0.02) {
        ctx.fillStyle = `rgba(255,255,255,${flash * 0.85})`;
        ctx.fillRect(-10, -10, W + 20, H + 20);
      }
      ctx.restore();

      // 떠오르는 글씨
      const nowS = performance.now() / 1000;
      floaters = floaters.filter((f) => nowS - f.born < 0.9);
      for (const f of floaters) {
        const k = (nowS - f.born) / 0.9;
        ctx.save();
        ctx.globalAlpha = 1 - k;
        ctx.font = `900 ${f.size}px ${FONT}`;
        ctx.textAlign = "center";
        ctx.lineWidth = 5;
        ctx.strokeStyle = "rgba(20,20,40,0.6)";
        ctx.strokeText(f.text, f.x, f.y - k * 40);
        ctx.fillStyle = f.color;
        ctx.fillText(f.text, f.x, f.y - k * 40);
        ctx.restore();
      }

      // ---- HUD
      if (meta && (mode === "play" || mode === "pause")) {
        const lyric = meta.lyrics.find((l) => t >= l.t && t < l.end + 0.4);
        if (lyric) {
          ctx.save();
          ctx.font = `900 30px ${FONT}`;
          ctx.textAlign = "center";
          ctx.lineWidth = 7;
          ctx.strokeStyle = b > 0.5 ? "rgba(224,71,143,0.85)" : "rgba(15,15,25,0.85)";
          ctx.strokeText(lyric.text, W / 2, 46);
          ctx.fillStyle = "#fff";
          ctx.fillText(lyric.text, W / 2, 46);
          ctx.restore();
        }
        ctx.save();
        ctx.font = `bold 18px ${FONT}`;
        ctx.fillStyle = "#fff";
        ctx.strokeStyle = "rgba(0,0,0,0.5)";
        ctx.lineWidth = 4;
        ctx.textAlign = "left";
        const hud = [`STAGE ${level + 1} ${LEVELS[level].name}`, `SCORE ${score.toLocaleString()}`, combo > 1 ? `${combo} COMBO` : ""];
        hud.forEach((s, i) => {
          ctx.strokeText(s, 18, 86 + i * 24);
          ctx.fillText(s, 18, 86 + i * 24);
        });
        // 마을 게이지
        ctx.textAlign = "right";
        ctx.strokeText("뮤니 하우스 게이지", W - 18, 86);
        ctx.fillText("뮤니 하우스 게이지", W - 18, 86);
        ctx.fillStyle = "rgba(0,0,0,0.35)";
        ctx.fillRect(W - 218, 96, 200, 12);
        ctx.fillStyle = "#ff7ab8";
        ctx.fillRect(W - 218, 96, 200 * bloom, 12);
        // 곡 진행
        ctx.fillStyle = "rgba(255,255,255,0.35)";
        ctx.fillRect(0, H - 4, W, 4);
        ctx.fillStyle = "#ffd23f";
        ctx.fillRect(0, H - 4, (W * t) / meta.duration, 4);
        ctx.restore();
      }

      // ---- 화면 상태별 오버레이
      ctx.save();
      ctx.textAlign = "center";
      if (mode === "loading" || mode === "title") {
        ctx.fillStyle = "rgba(20,16,40,0.55)";
        ctx.fillRect(0, 0, W, H);
        drawMuni(ctx, W / 2, 292 + Math.sin(now / 300) * 6, 1.45, Math.max(0, Math.sin(now / 240)), false);
        ctx.fillStyle = "#fff";
        ctx.font = `900 54px ${FONT}`;
        ctx.fillText("뮤니의 M.O.R.E", W / 2, 76);
        ctx.font = `bold 20px ${FONT}`;
        ctx.fillStyle = "#ffd6e8";
        ctx.fillText("부정적인 생각과 플라스틱 쓰레기는 썩 GET OUT!", W / 2, 110);
        ctx.font = `16px ${FONT}`;
        ctx.fillStyle = "#e8e6ff";
        const help = [
          "← → (A D) 이동   ·   SPACE 잉크 방울 발사   ·   ESC 일시정지",
          "📱 화면을 누른 채 좌우로 움직이고, 탭해서 발사",
          "박자에 맞춰 쏘면 PERFECT ✨ (관통 + 점수 2배)   ·   🌸 꽃씨는 몸으로 받아요",
        ];
        help.forEach((s, i) => ctx.fillText(s, W / 2, 330 + i * 26));
        // 단계 선택
        const lv = LEVELS[level];
        ctx.font = `900 24px ${FONT}`;
        ctx.fillStyle = "#fff";
        ctx.fillText(`STAGE ${level + 1} · ${lv.name}`, W / 2, 425);
        ctx.font = `15px ${FONT}`;
        ctx.fillStyle = "#cfcfe8";
        ctx.fillText(`${lv.desc}   ·   클리어 조건: 달성도 ${Math.round(lv.clear * 100)}%${best ? `   ·   최고 ${best.toLocaleString()}` : ""}`, W / 2, 448);
        ctx.font = `900 30px ${FONT}`;
        ctx.fillStyle = level > 0 ? "#ffd23f" : "rgba(255,255,255,0.2)";
        ctx.fillText("◀", W / 2 - 190, 427);
        ctx.fillStyle = level < unlocked ? "#ffd23f" : "rgba(255,255,255,0.2)";
        ctx.fillText(level < unlocked ? "▶" : level < LEVELS.length - 1 ? "🔒" : "", W / 2 + 190, 427);
        ctx.font = `900 24px ${FONT}`;
        ctx.fillStyle = mode === "loading" ? "#aaa" : `rgba(255,235,120,${0.6 + 0.4 * Math.sin(now / 250)})`;
        ctx.fillText(mode === "loading" ? "음악 불러오는 중..." : "SPACE 또는 화면을 눌러 시작", W / 2, 495);
      } else if (mode === "pause") {
        ctx.fillStyle = "rgba(10,10,20,0.6)";
        ctx.fillRect(0, 0, W, H);
        ctx.fillStyle = "#fff";
        ctx.font = `900 44px ${FONT}`;
        ctx.fillText("일시정지", W / 2, 240);
        ctx.font = `18px ${FONT}`;
        ctx.fillText("SPACE / 탭: 계속   ·   R: 처음부터", W / 2, 285);
      } else if (mode === "result") {
        ctx.fillStyle = "rgba(255,240,248,0.86)";
        ctx.fillRect(0, 0, W, H);
        const clean = trashTotal ? Math.round((popped / trashTotal) * 100) : 0;
        ctx.fillStyle = "#e0478f";
        ctx.font = `900 120px ${FONT}`;
        ctx.fillText(resultRank, W / 2, 170);
        ctx.font = `bold 18px ${FONT}`;
        ctx.fillStyle = "#7a4a8a";
        ctx.fillText(`STAGE ${level + 1} · ${LEVELS[level].name}`, W / 2, 62);
        ctx.fillStyle = "#3a2350";
        ctx.font = `900 28px ${FONT}`;
        const msg =
          resultRank === "S"
            ? "뮤니 하우스 완성! 내 삶의 주인공은 나 자신 👑"
            : resultRank === "A"
              ? "거의 다 왔어요! 더 M.O.R.E!"
              : resultRank === "B"
                ? "좋아요! 부정적인 생각은 썩 GET OUT!"
                : "괜찮아요, I CAN DO IT! 다시 도전!";
        ctx.fillText(msg, W / 2, 222);
        ctx.font = `bold 20px ${FONT}`;
        const lines = [
          `점수 ${score.toLocaleString()}${newBest ? "  (최고 기록!)" : ""}`,
          `정화율 ${clean}%   ·   피운 꽃 ${caught}/${flowerTotal}`,
          `최대 콤보 ${maxCombo}   ·   PERFECT ${perfects}   ·   달성도 ${Math.round(achievement() * 100)}%`,
        ];
        lines.forEach((s, i) => ctx.fillText(s, W / 2, 275 + i * 32));
        drawMuni(ctx, W / 2, 470, 0.9, Math.max(0, Math.sin(now / 200)), false);
        const lv = LEVELS[level];
        const hasNext = level + 1 < LEVELS.length;
        ctx.font = `900 22px ${FONT}`;
        ctx.fillStyle = cleared ? "#e0478f" : "#7a4a8a";
        ctx.fillText(
          cleared
            ? hasNext
              ? `STAGE ${level + 1} CLEAR! ▶ SPACE/탭: STAGE ${level + 2} ${LEVELS[level + 1].name} (더 빨라져요)`
              : "ALL CLEAR! 마스터 달성 👑   ·   SPACE/탭: 다시 하기"
            : `STAGE ${level + 1} ${lv.name} — 달성도 ${Math.round(lv.clear * 100)}% 이상이면 다음 단계!   ·   SPACE/탭: 다시`,
          W / 2,
          385,
        );
      }
      ctx.restore();
    }

    function loop(now: number) {
      if (disposed) return;
      const dt = Math.min(0.05, (now - prev) / 1000);
      prev = now;
      update(dt);
      render(now);
      raf = requestAnimationFrame(loop);
    }
    raf = requestAnimationFrame(loop);

    return () => {
      disposed = true;
      cancelAnimationFrame(raf);
      audio.pause();
      audio.src = "";
      window.removeEventListener("resize", resize);
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("keyup", onKey);
      canvas.removeEventListener("pointerdown", onPointerDown);
      canvas.removeEventListener("pointermove", onPointerMove);
      canvas.removeEventListener("pointerup", onPointerUp);
      document.removeEventListener("visibilitychange", onVisibility);
    };
  }, []);

  return (
    <canvas
      ref={canvasRef}
      className="block aspect-video w-full touch-none select-none rounded-2xl shadow-2xl"
      aria-label="뮤니의 M.O.R.E 리듬 게임"
    />
  );
}
