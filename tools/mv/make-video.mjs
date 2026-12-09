// 곡(mp3/wav) + 가사 타이밍(LRC)으로 1080p 뮤직비디오(가사 영상)를 만든다.
//
// 사용 예:
//   node make-video.mjs --audio ../../data/song.mp3 --lrc ../../data/lyrics.lrc \
//        --title "M.O.R.E" --artist "이유근" [--bg ../../data/cover.jpg] [--preview 30]
//
// --lrc 가 없으면 lyrics.txt 를 곡 길이에 고르게 나눠 배치한다(임시용).
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import ffmpegPath from "ffmpeg-static";
import ffprobe from "ffprobe-static";

const here = path.dirname(fileURLToPath(import.meta.url));

const { values: opt } = parseArgs({
  options: {
    audio: { type: "string" },
    lrc: { type: "string" },
    lyrics: { type: "string", default: path.join(here, "lyrics.txt") },
    bg: { type: "string" },
    title: { type: "string", default: "M.O.R.E" },
    artist: { type: "string", default: "" },
    out: { type: "string", default: path.join(here, "out", "mv.mp4") },
    font: { type: "string", default: "C:/Windows/Fonts/malgunbd.ttf" },
    preview: { type: "string" }, // 앞부분 N초만 빠르게 렌더링
  },
});

if (!opt.audio) {
  console.error("사용법: node make-video.mjs --audio <곡 파일> [--lrc <lyrics.lrc>] [--bg <배경 이미지>] [--title ..] [--artist ..]");
  process.exit(1);
}
for (const [k, p] of [["audio", opt.audio], ["lrc", opt.lrc], ["bg", opt.bg], ["font", opt.font]]) {
  if (p && !fs.existsSync(p)) { console.error(`파일을 찾을 수 없습니다 (--${k}): ${p}`); process.exit(1); }
}

const W = 1920, H = 1080, FPS = 30;
const audio = path.resolve(opt.audio);
const out = path.resolve(opt.out);
const preview = opt.preview ? Number(opt.preview) : null;

// ---- 1. 곡 길이 ----
const duration = Number(
  execFileSync(ffprobe.path, ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", audio]).toString().trim(),
);
const total = preview ? Math.min(preview, duration) : duration;
console.log(`🎵 곡 길이 ${duration.toFixed(1)}초${preview ? ` (미리보기 ${total}초)` : ""}`);

// ---- 2. 가사 타이밍 ----
/** @type {{t:number, text:string}[]} */
let cues;
if (opt.lrc) {
  cues = [];
  for (const line of fs.readFileSync(opt.lrc, "utf8").split(/\r?\n/)) {
    const tags = [...line.matchAll(/\[(\d+):(\d+(?:\.\d+)?)\]/g)];
    const text = line.replace(/\[[^\]]*\]/g, "").trim();
    for (const m of tags) cues.push({ t: Number(m[1]) * 60 + Number(m[2]), text });
  }
  cues.sort((a, b) => a.t - b.t);
} else {
  const lines = fs.readFileSync(opt.lyrics, "utf8").split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
  const start = Math.min(8, duration * 0.08), end = duration - Math.min(6, duration * 0.05);
  const step = (end - start) / lines.length;
  cues = lines.map((text, i) => ({ t: start + i * step, text }));
  cues.push({ t: end, text: "" });
  console.warn("⚠️  --lrc 가 없어 가사를 곡 길이에 고르게 배치했습니다. 실제 박자와 맞추려면 sync.html로 LRC를 만드세요.");
}
const sung = cues.filter((c) => c.text);
console.log(`📝 가사 ${sung.length}줄`);

// ---- 3. ASS 자막 ----
const ts = (s) => {
  s = Math.max(0, s);
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
  return `${h}:${String(m).padStart(2, "0")}:${sec.toFixed(2).padStart(5, "0")}`;
};
const esc = (s) => s.replace(/\\/g, "\\\\").replace(/\{/g, "(").replace(/\}/g, ")");
const fontName = "Malgun Gothic";

const events = [];
// 타이틀 카드: 첫 가사 전까지 (최대 6초)
const titleEnd = Math.max(2.5, Math.min(6, (sung[0]?.t ?? 6) - 0.2));
events.push(`Dialogue: 1,${ts(0.3)},${ts(titleEnd)},Title,,0,0,0,,{\\fad(600,500)\\blur2}${esc(opt.title)}`);
if (opt.artist) events.push(`Dialogue: 1,${ts(0.8)},${ts(titleEnd)},Artist,,0,0,0,,{\\fad(600,500)}${esc(opt.artist)}`);
// 우상단 작은 타이틀 (타이틀 카드 이후 계속)
events.push(`Dialogue: 0,${ts(titleEnd)},${ts(total)},Corner,,0,0,0,,{\\fad(800,0)}${esc(opt.title)}${opt.artist ? "  ·  " + esc(opt.artist) : ""}`);

for (let i = 0; i < cues.length; i++) {
  const c = cues[i];
  if (!c.text) continue;
  const next = cues[i + 1];
  const end = Math.min(next ? next.t : total, c.t + 8); // 한 줄이 너무 오래 남지 않게
  if (c.t >= total) break;
  // 현재 줄: 살짝 작게 시작해 튀어나오는 효과
  events.push(`Dialogue: 2,${ts(c.t)},${ts(end - 0.05)},Lyric,,0,0,0,,{\\fad(120,180)\\fscx88\\fscy88\\t(0,160,\\fscx100\\fscy100)}${esc(c.text)}`);
  // 다음 줄 미리보기
  if (next?.text && next.t - c.t < 9) {
    events.push(`Dialogue: 1,${ts(c.t)},${ts(end - 0.05)},Next,,0,0,0,,{\\fad(200,150)}${esc(next.text)}`);
  }
}

const ass = `[Script Info]
ScriptType: v4.00+
PlayResX: ${W}
PlayResY: ${H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyric,${fontName},92,&H00FFFFFF,&H00FFFFFF,&H00301040,&H96000000,-1,0,0,0,100,100,2,0,1,5,4,5,120,120,0,1
Style: Next,${fontName},46,&H50FFFFFF,&H50FFFFFF,&H64000000,&H00000000,-1,0,0,0,100,100,1,0,1,2,0,8,120,120,640,1
Style: Title,${fontName},150,&H00FFFFFF,&H00FFFFFF,&H00602080,&H96000000,-1,0,0,0,100,100,8,0,1,6,6,5,80,80,0,1
Style: Artist,${fontName},56,&H20FFFFFF,&H20FFFFFF,&H00301040,&H00000000,-1,0,0,0,100,100,4,0,1,3,0,8,80,80,650,1
Style: Corner,${fontName},34,&H40FFFFFF,&H40FFFFFF,&H80000000,&H00000000,-1,0,0,0,100,100,2,0,1,2,0,9,50,50,40,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
${events.join("\n")}
`;

// ---- 4. ffmpeg 렌더링 ----
// 자막 필터의 Windows 경로 이스케이프를 피하려고 작업 폴더에서 상대 경로로 실행한다.
fs.mkdirSync(path.dirname(out), { recursive: true });
const work = fs.mkdtempSync(path.join(path.dirname(out), ".mv-work-"));
fs.writeFileSync(path.join(work, "lyrics.ass"), "\ufeff" + ass, "utf8");
fs.mkdirSync(path.join(work, "fonts"));
fs.copyFileSync(opt.font, path.join(work, "fonts", path.basename(opt.font)));

const inputs = [];
let bgChain;
if (opt.bg) {
  inputs.push("-loop", "1", "-framerate", String(FPS), "-t", String(total), "-i", path.resolve(opt.bg));
  // 화면을 꽉 채우고 아주 천천히 확대(켄 번즈), 글자가 잘 보이게 조금 어둡게
  bgChain =
    `[0:v]scale=${W * 1.25}:${H * 1.25}:force_original_aspect_ratio=increase,crop=${W * 1.25}:${H * 1.25},` +
    `zoompan=z='min(1+on/(${FPS}*${Math.max(total, 1)})*0.2,1.2)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s=${W}x${H}:fps=${FPS},` +
    `eq=brightness=-0.12:saturation=1.1,format=yuv420p[bg]`;
} else {
  inputs.push("-f", "lavfi", "-t", String(total), "-i",
    `gradients=s=${W}x${H}:r=${FPS}:c0=0x1b0a3c:c1=0x7a1fa2:c2=0xff2e63:c3=0x0f3460:nb_colors=4:speed=0.012:seed=7`);
  bgChain = `[0:v]format=yuv420p[bg]`;
}
inputs.push("-i", audio);

const filter = [
  bgChain,
  // 음악에 반응하는 파형 (하단)
  `[1:a]atrim=0:${total},showwaves=s=${W}x220:mode=cline:rate=${FPS}:colors=0xFFFFFF@0.55:scale=sqrt,format=rgba[wave]`,
  `[bg][wave]overlay=0:${H - 240}:format=auto[v1]`,
  `[v1]subtitles=lyrics.ass:fontsdir=fonts,format=yuv420p[v]`,
].join(";");

const args = [
  "-y", "-hide_banner", "-loglevel", "error", "-stats",
  ...inputs,
  "-filter_complex", filter,
  "-map", "[v]", "-map", "1:a",
  "-t", String(total),
  "-c:v", "libx264", "-preset", preview ? "veryfast" : "medium", "-crf", "18", "-r", String(FPS), "-pix_fmt", "yuv420p",
  "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
  "-movflags", "+faststart",
  out,
];

console.log("🎬 렌더링 중... (곡 길이에 따라 몇 분 걸릴 수 있어요)");
try {
  execFileSync(ffmpegPath, args, { cwd: work, stdio: "inherit" });

  // ---- 5. 썸네일 (타이틀 카드 장면) ----
  const thumb = path.join(path.dirname(out), "thumbnail.jpg");
  execFileSync(ffmpegPath, ["-y", "-hide_banner", "-loglevel", "error", "-ss", String(Math.min(titleEnd / 2 + 0.5, total / 2)), "-i", out,
    "-frames:v", "1", "-vf", "scale=1280:720", "-q:v", "2", thumb]);
  console.log(`\n✅ 완료\n   영상:   ${out}\n   썸네일: ${thumb}`);
} finally {
  fs.rmSync(work, { recursive: true, force: true });
}
