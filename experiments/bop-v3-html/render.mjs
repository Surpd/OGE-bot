import { mkdir, readFile, readdir, writeFile } from "node:fs/promises";
import { join } from "node:path";
import { PngRenderer } from "./renderer.mjs";

const [input, output] = process.argv.slice(2);
if (!input || !output) throw new Error("Usage: node render.mjs INPUT_HTML_DIR OUTPUT_PNG_DIR");
await mkdir(output, { recursive: true });
const files = (await readdir(input)).filter(file => file.endsWith(".html")).sort();
const renderer = new PngRenderer();
try {
  // Keep the command's own batch below the renderer's explicit queue bound.
  for (let index = 0; index < files.length; index += 2) {
    await Promise.all(files.slice(index, index + 2).map(async file => {
      const html = await readFile(join(input, file), "utf-8");
      const png = await renderer.render(html);
      await writeFile(join(output, file.replace(/\.html$/, ".png")), png);
    }));
  }
  console.log("Rendered " + files.length + " PNG files");
} finally {
  await renderer.close();
}
