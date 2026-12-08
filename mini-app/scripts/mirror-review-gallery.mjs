import { access, copyFile, cp, mkdir } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { join } from "node:path";

const root = fileURLToPath(new URL("../", import.meta.url));
const build = join(root, "dist");
const source = join(root, "next-docs");
const destination = join(build, "next-docs");

try {
  await access(join(build, "next.html"));
} catch {
  throw new Error("Сначала выполни npm run build.");
}
await mkdir(join(destination, "polish"), { recursive: true });
await Promise.all([
  cp(join(source, "pilot"), join(destination, "pilot"), { recursive: true }),
  cp(join(source, "integration"), join(destination, "integration"), { recursive: true }),
  cp(join(source, "candidate"), join(destination, "candidate"), { recursive: true }),
  cp(join(source, "home-final"), join(destination, "home-final"), { recursive: true }),
  cp(join(source, "home-art"), join(destination, "home-art"), { recursive: true }),
  cp(join(source, "club"), join(destination, "club"), { recursive: true }),
  ...["home.png", "catalog.png"].map((file) =>
    copyFile(join(source, "polish", file), join(destination, "polish", file)),
  ),
]);
console.log("Галерея приёмки доступна по /next-docs/integration/.");
