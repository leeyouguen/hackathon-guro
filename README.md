# hacthon-guro

Next.js (App Router) · TypeScript · Tailwind CSS v4 · Prisma 7 (PostgreSQL)

## 시작하기

```bash
npm install            # postinstall에서 prisma generate 자동 실행
npx vercel env pull .env   # Vercel에 연결된 DB 주소를 .env로 받아오기 (또는 .env.example 참고해 직접 작성)
npm run db:migrate     # DB 생성 + 마이그레이션 적용
npm run db:seed        # 샘플 데이터
npm run dev            # http://localhost:3000
```

## 스크립트

| 명령 | 설명 |
| --- | --- |
| `npm run dev` | 개발 서버 |
| `npm run build` / `npm start` | 프로덕션 빌드 / 실행 |
| `npm run lint` | ESLint |
| `npm run db:migrate` | 스키마 변경 → 마이그레이션 생성·적용 |
| `npm run db:generate` | Prisma Client 재생성 (migrate 후 필요) |
| `npm run db:push` | 마이그레이션 없이 스키마 바로 반영 (프로토타이핑용) |
| `npm run db:seed` | `prisma/seed.ts` 실행 |
| `npm run db:studio` | Prisma Studio (DB GUI) |
| `npm run db:reset` | DB 초기화 후 재마이그레이션 |

## 구조

```
prisma/
  schema.prisma     # 데이터 모델
  seed.ts           # 시드 데이터
  migrations/
prisma.config.ts    # Prisma CLI 설정 (DATABASE_URL 등)
src/
  app/
    page.tsx        # DB 조회 예시 페이지
    api/users/route.ts  # GET/POST API 예시
  lib/prisma.ts     # PrismaClient 싱글턴 (pg 어댑터)
  generated/prisma/ # 생성된 Prisma Client (git 제외)
```

## 참고

- 스키마 수정 후: `npm run db:migrate` → `npm run db:generate`
- 로컬 DB 없이 개발하려면 `npx prisma dev`로 로컬 Postgres를 띄우고, 출력된 URL을 `.env`의 `DATABASE_URL`에 넣으세요.

## 배포 (Vercel)

1. Vercel 대시보드 → 프로젝트 → **Storage** → Postgres(Neon 또는 Prisma Postgres) 생성 후 프로젝트에 연결
   → `DATABASE_URL` 환경변수가 자동 등록됩니다.
2. 재배포하면 `vercel-build` 스크립트가 `prisma migrate deploy`로 테이블을 만든 뒤 빌드합니다.
3. 샘플 데이터가 필요하면 로컬에서 `npx vercel env pull .env` 후 `npm run db:seed`.
