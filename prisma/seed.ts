import "dotenv/config";
import { prisma } from "../src/lib/prisma";

async function main() {
  await prisma.user.upsert({
    where: { email: "demo@example.com" },
    update: {},
    create: {
      email: "demo@example.com",
      name: "Demo User",
      posts: {
        create: [{ title: "Hello Hackathon", content: "첫 번째 게시글", published: true }],
      },
    },
  });
  console.log("🌱 Seed complete");
}

main()
  .catch((e) => {
    console.error(e);
    process.exit(1);
  })
  .finally(() => prisma.$disconnect());
