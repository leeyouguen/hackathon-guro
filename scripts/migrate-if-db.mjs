// DATABASE_URL이 있을 때만 마이그레이션을 실행한다 (DB 미연결 상태에서도 배포가 되도록).
import { execSync } from "node:child_process";

if (process.env.DATABASE_URL_UNPOOLED || process.env.DATABASE_URL) {
  execSync("prisma migrate deploy", { stdio: "inherit" });
} else {
  console.log("[migrate-if-db] DATABASE_URL이 없어 마이그레이션을 건너뜁니다.");
}
