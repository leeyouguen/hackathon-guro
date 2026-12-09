import { Suspense } from "react";
import { connection } from "next/server";
import { getPrisma, isDatabaseConfigured } from "@/lib/prisma";

async function UserList() {
  await connection(); // 요청 시점에 DB를 조회하도록 동적 렌더링

  if (!isDatabaseConfigured) {
    return (
      <p className="text-zinc-500">
        데이터베이스가 아직 연결되지 않았습니다. <code className="font-mono">DATABASE_URL</code>을
        설정하면 데이터가 표시됩니다.
      </p>
    );
  }

  let users;
  try {
    users = await getPrisma().user.findMany({
      include: { posts: true },
      orderBy: { createdAt: "desc" },
    });
  } catch (error) {
    // DB 연결 실패(잘못된 주소, 테이블 없음 등)여도 페이지는 열리도록 처리
    console.error("[UserList] DB 조회 실패:", error);
    return (
      <p className="text-red-500">
        데이터베이스에 연결할 수 없습니다. <code className="font-mono">DATABASE_URL</code> 설정을
        확인하세요.
      </p>
    );
  }

  if (users.length === 0) {
    return (
      <p className="text-zinc-500">
        데이터가 없습니다. <code className="font-mono">npm run db:seed</code>를 실행하세요.
      </p>
    );
  }

  return (
    <ul className="space-y-3">
      {users.map((user) => (
        <li key={user.id}>
          <p className="font-medium">
            {user.name ?? "(no name)"}{" "}
            <span className="text-sm text-zinc-500">{user.email}</span>
          </p>
          <ul className="ml-4 list-disc text-sm text-zinc-600 dark:text-zinc-400">
            {user.posts.map((post) => (
              <li key={post.id}>{post.title}</li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}

export default function Home() {
  return (
    <main className="mx-auto flex min-h-screen max-w-3xl flex-col gap-8 px-6 py-16">
      <header>
        <h1 className="text-3xl font-bold tracking-tight">Hackathon Starter</h1>
        <p className="mt-2 text-zinc-500">
          Next.js · TypeScript · Tailwind CSS · Prisma (SQLite)
        </p>
      </header>

      <section className="rounded-xl border border-zinc-200 p-6 dark:border-zinc-800">
        <h2 className="mb-4 text-lg font-semibold">Users</h2>
        <Suspense fallback={<p className="text-zinc-500">Loading…</p>}>
          <UserList />
        </Suspense>
      </section>
    </main>
  );
}
