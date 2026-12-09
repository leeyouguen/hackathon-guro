import { NextResponse } from "next/server";
import { getPrisma, isDatabaseConfigured } from "@/lib/prisma";

const dbNotConfigured = () =>
  NextResponse.json({ error: "Database is not configured" }, { status: 503 });

export async function GET() {
  if (!isDatabaseConfigured) return dbNotConfigured();
  const users = await getPrisma().user.findMany({ include: { posts: true } });
  return NextResponse.json(users);
}

export async function POST(request: Request) {
  if (!isDatabaseConfigured) return dbNotConfigured();
  const { email, name } = (await request.json()) as { email?: string; name?: string };
  if (!email) {
    return NextResponse.json({ error: "email is required" }, { status: 400 });
  }
  const user = await getPrisma().user.create({ data: { email, name } });
  return NextResponse.json(user, { status: 201 });
}
