import { copyFile, cp } from "node:fs/promises";

const dist = new URL("../dist-pilot/", import.meta.url);

await Promise.all([
  copyFile(new URL("next.html", dist), new URL("index.html", dist)),
  ...["bop", "club", "licenses"].map((directory) =>
    cp(new URL(`../public/${directory}`, import.meta.url), new URL(directory, dist), {
      recursive: true,
    }),
  ),
]);
