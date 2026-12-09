// 완성된 뮤직비디오를 YouTube에 업로드한다 (YouTube Data API v3, OAuth).
//
// 준비: README.md 의 "YouTube 업로드 준비"를 따라 client_secret.json 을 이 폴더에 둔다.
//
// 사용 예:
//   node upload-youtube.mjs --video out/mv.mp4 --title "M.O.R.E (I CAN DO IT)"
//        [--thumbnail out/thumbnail.jpg] [--description-file description.txt]
//        [--privacy private|unlisted|public]   ← 기본값 private (본인만 보기)
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { google } from "googleapis";

const here = path.dirname(fileURLToPath(import.meta.url));
const SECRET = path.join(here, "client_secret.json");
const TOKEN = path.join(here, ".youtube-token.json");
const SCOPES = ["https://www.googleapis.com/auth/youtube.upload"];

const { values: opt } = parseArgs({
  options: {
    video: { type: "string", default: path.join(here, "out", "mv.mp4") },
    thumbnail: { type: "string" },
    title: { type: "string", default: "M.O.R.E (I CAN DO IT)" },
    description: { type: "string", default: "" },
    "description-file": { type: "string" },
    tags: { type: "string", default: "MORE,I CAN DO IT,K-pop,motivation,뮤직비디오" },
    privacy: { type: "string", default: "private" },
    "made-for-kids": { type: "boolean", default: false },
    "no-ai-disclosure": { type: "boolean", default: false },
  },
});

if (!["private", "unlisted", "public"].includes(opt.privacy)) {
  console.error("--privacy 는 private | unlisted | public 중 하나여야 합니다.");
  process.exit(1);
}
if (!fs.existsSync(opt.video)) {
  console.error(`영상 파일이 없습니다: ${opt.video}\n먼저 make-video.mjs 로 영상을 만드세요.`);
  process.exit(1);
}
if (!fs.existsSync(SECRET)) {
  console.error(`client_secret.json 이 없습니다: ${SECRET}\nREADME.md 의 'YouTube 업로드 준비'를 참고하세요.`);
  process.exit(1);
}

/** 브라우저 로그인으로 OAuth 토큰을 받는다 (처음 한 번). 이후에는 저장된 토큰 재사용. */
async function authorize() {
  const raw = JSON.parse(fs.readFileSync(SECRET, "utf8"));
  const cfg = raw.installed ?? raw.web;
  if (!cfg) throw new Error("client_secret.json 형식이 올바르지 않습니다 (데스크톱 앱 유형으로 만드세요).");

  // 로컬 루프백 주소로 인증 코드를 받는다
  const server = http.createServer();
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const redirectUri = `http://127.0.0.1:${server.address().port}`;
  const client = new google.auth.OAuth2(cfg.client_id, cfg.client_secret, redirectUri);

  if (fs.existsSync(TOKEN)) {
    client.setCredentials(JSON.parse(fs.readFileSync(TOKEN, "utf8")));
    server.close();
    return client;
  }

  const url = client.generateAuthUrl({ access_type: "offline", scope: SCOPES, prompt: "consent" });
  console.log("\n🔑 아래 주소를 브라우저에서 열고, 영상을 올릴 YouTube 계정으로 로그인해 허용하세요:\n");
  console.log(url + "\n");

  const code = await new Promise((resolve, reject) => {
    server.on("request", (req, res) => {
      const u = new URL(req.url, redirectUri);
      const c = u.searchParams.get("code");
      const err = u.searchParams.get("error");
      res.writeHead(200, { "Content-Type": "text/html; charset=utf-8" });
      res.end(c ? "<h2>인증 완료! 터미널로 돌아가세요.</h2>" : `<h2>인증 실패: ${err}</h2>`);
      server.close();
      if (c) resolve(c);
      else reject(new Error(`인증 실패: ${err}`));
    });
  });
  const { tokens } = await client.getToken(code);
  client.setCredentials(tokens);
  fs.writeFileSync(TOKEN, JSON.stringify(tokens, null, 2));
  console.log(`토큰 저장: ${TOKEN} (git에 올리지 마세요)`);
  return client;
}

const description =
  opt["description-file"] ? fs.readFileSync(opt["description-file"], "utf8") : opt.description;

const auth = await authorize();
const youtube = google.youtube({ version: "v3", auth });

const size = fs.statSync(opt.video).size;
console.log(`\n⬆️  업로드 시작: ${path.basename(opt.video)} (${(size / 1024 / 1024).toFixed(1)}MB), 공개 상태: ${opt.privacy}`);

const res = await youtube.videos.insert(
  {
    part: ["snippet", "status"],
    requestBody: {
      snippet: {
        title: opt.title,
        description,
        tags: opt.tags.split(",").map((s) => s.trim()).filter(Boolean),
        categoryId: "10", // Music
        defaultLanguage: "ko",
        defaultAudioLanguage: "ko",
      },
      status: {
        privacyStatus: opt.privacy,
        selfDeclaredMadeForKids: opt["made-for-kids"],
        // AI로 만든 음원/영상이면 YouTube 정책상 '변경되거나 합성된 콘텐츠' 공개가 필요할 수 있다
        containsSyntheticMedia: !opt["no-ai-disclosure"],
      },
    },
    media: { body: fs.createReadStream(opt.video) },
  },
  {
    onUploadProgress: (e) => process.stdout.write(`\r   ${((e.bytesRead / size) * 100).toFixed(0)}%`),
  },
);

const id = res.data.id;
console.log(`\n✅ 업로드 완료: https://youtu.be/${id}  (상태: ${res.data.status?.privacyStatus})`);

if (opt.thumbnail) {
  try {
    await youtube.thumbnails.set({ videoId: id, media: { body: fs.createReadStream(opt.thumbnail) } });
    console.log("🖼️  썸네일 적용 완료");
  } catch (e) {
    console.warn(`⚠️  썸네일 적용 실패 (채널 인증이 안 된 경우 흔함): ${e.message}`);
  }
}
if (opt.privacy === "private") {
  console.log("ℹ️  비공개로 올렸습니다. YouTube Studio에서 확인 후 공개로 바꾸세요.");
}
