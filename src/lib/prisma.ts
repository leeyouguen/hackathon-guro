import { PrismaPg } from "@prisma/adapter-pg";
import { PrismaClient } from "@/generated/prisma/client";

/** DB(DATABASE_URL)가 설정돼 있는지 여부 — 미연결 상태에서도 앱이 뜨도록 분기할 때 사용 */
export const isDatabaseConfigured = Boolean(process.env.DATABASE_URL);

// 개발 중 HMR로 PrismaClient가 여러 번 생성되는 것을 방지
const globalForPrisma = globalThis as unknown as { prisma?: PrismaClient };

/** PrismaClient를 처음 사용할 때 생성한다. DATABASE_URL이 없으면 에러. */
export function getPrisma(): PrismaClient {
  if (globalForPrisma.prisma) return globalForPrisma.prisma;

  const connectionString = process.env.DATABASE_URL;
  if (!connectionString) {
    throw new Error("DATABASE_URL 환경변수가 설정되지 않았습니다.");
  }
  const client = new PrismaClient({ adapter: new PrismaPg({ connectionString }) });
  globalForPrisma.prisma = client;
  return client;
}
