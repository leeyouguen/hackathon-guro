import { NextResponse } from "next/server";
import { getPrisma, isDatabaseConfigured } from "@/lib/prisma";

const dbNotConfigured = () =>
  NextResponse.json({ error: "Database is not configured" }, { status: 503 });

const dbError = (error: unknown) => {
  console.error("[api/users] DB 오류:", error);
  return NextResponse.json({ error: "Database error" }, { status: 503 });
};

export async function GET() {
  if (!isDatabaseConfigured) return dbNotConfigured();
  try {
    const users = await getPrisma().user.findMany({ include: { posts: true } });
    return NextResponse.json(users);
  } catch (error) {
    return dbError(error);
  }
}

export async function POST(request: Request) {
  if (!isDatabaseConfigured) return dbNotConfigured();
  const { email, name } = (await request.json()) as { email?: string; name?: string };
  if (!email) {
    return NextResponse.json({ error: "email is required" }, { status: 400 });
  }
  try {
    const user = await getPrisma().user.create({ data: { email, name } });
    return NextResponse.json(user, { status: 201 });
  } catch (error) {
    return dbError(error);
  }
}
