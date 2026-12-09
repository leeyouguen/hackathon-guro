// DB 주소가 있을 때만 마이그레이션을 실행한다.
// DB가 없거나 연결에 실패해도 배포(빌드)는 계속 진행되도록 경고만 남긴다.
import { execSync } from "node:child_process";

if (process.env.DIRECT_URL || process.env.DATABASE_URL_UNPOOLED || process.env.DATABASE_URL) {
  try {
    execSync("prisma migrate deploy", { stdio: "inherit" });
  } catch {
    console.warn(
      "\n[migrate-if-db] ⚠️ 마이그레이션 실패 — DB 연결 정보를 확인하세요. 빌드는 계속 진행합니다.\n",
    );
  }
} else {
  console.log("[migrate-if-db] DATABASE_URL이 없어 마이그레이션을 건너뜁니다.");
}
