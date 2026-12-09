import type { Metadata } from "next";
import Link from "next/link";
import MmuniGame from "./MmuniGame";

export const metadata: Metadata = {
  title: "뮤니의 M.O.R.E — GET OUT!",
  description: "M.O.R.E에 맞춰 플라스틱 쓰레기와 부정적인 생각을 터뜨리고 뮤니 하우스를 만드는 리듬 게임",
};

export default function GamePage() {
  return (
    <main className="mx-auto flex min-h-screen max-w-5xl flex-col gap-4 px-4 py-8">
      <header className="flex items-baseline justify-between">
        <h1 className="text-2xl font-black tracking-tight">
          뮤니의 M.O.R.E <span className="text-pink-500">GET OUT!</span>
        </h1>
        <Link href="/" className="text-sm text-zinc-500 hover:underline">
          ← 홈
        </Link>
      </header>
      <MmuniGame />
      <p className="text-sm leading-relaxed text-zinc-500">
        MMUNI PROJECT 24S/S <b>“현재에서 미래로”</b> — 플라스틱 쓰레기로 가득한 Picky House의 세상을, 뮤니와 함께
        꽃이 피는 <b>MMUNI HOUSE</b>로 바꿔보세요. 부정적인 생각은 썩 GET OUT, 내 삶의 주인공은 나 자신!
      </p>
    </main>
  );
}
