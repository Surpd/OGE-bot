import { cp, readFile, writeFile } from "node:fs/promises";

const dist = new URL("../dist-pilot/", import.meta.url);

const companion = await readFile(new URL("next.html", dist), "utf8");
const primary = companion.replace('data-mini-app="companion"', 'data-mini-app="primary"');
if (primary === companion) throw new Error("Missing Mini App entry marker.");

await Promise.all([
  writeFile(new URL("index.html", dist), companion),
  writeFile(new URL("public.html", dist), primary),
  ...["bop", "club", "licenses"].map((directory) =>
    cp(new URL(`../public/${directory}`, import.meta.url), new URL(directory, dist), {
      recursive: true,
    }),
  ),
]);
