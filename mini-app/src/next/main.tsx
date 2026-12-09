import { applyDeviceTheme, readDevice } from "./device";
import { createRoot } from "react-dom/client";
import { companionEntry, hasTelegramSession, initializeHost, liveMode } from "./api";
import "./next.css";
import "./bop.css";
import "./club.css";
import "./candidate.css";
applyDeviceTheme(readDevice().theme);
const root = createRoot(document.getElementById("root")!);
// A hash-only link from the existing app must also enter (or leave) the gallery.
addEventListener("hashchange", (event) => {
  if (import.meta.env.MODE === "pilot") return;
  const gallery = (url: string) => {
    const hash = new URL(url).hash;
    return ["#home-art", "#home-final-studio"].includes(hash) ? hash : "";
  };
  if (gallery(event.oldURL) !== gallery(event.newURL)) location.reload();
});
async function start() {
  if (import.meta.env.MODE === "pilot") {
    await initializeHost();
    if (!hasTelegramSession()) {
      root.render(
        <main className="nx-main">
          <h1>Открой bop Math в Telegram</h1>
          {companionEntry ? (
            <>
              <p>В тестовом боте выбери «Как ученик» и нажми «Открыть bop Math».</p>
              <a href="https://t.me/Ogtestbotbot">Перейти к тестовому боту</a>
            </>
          ) : (
            <p>В главном меню бота подготовки к ОГЭ нажми «Открыть bop Math».</p>
          )}
        </main>,
      );
      return;
    }
    const { default: LiveApp } = await import("./LiveApp");
    root.render(<LiveApp />);
    return;
  }
  if (location.hash === "#home-final-studio") {
    const { default: Studio } = await import("./HybridStudio");
    root.render(<Studio />);
    return;
  }
  if (location.hash === "#home-art") {
    const { default: Gallery } = await import("./HomeArtGallery");
    root.render(<Gallery />);
    return;
  }
  if (liveMode) await initializeHost();
  const { default: App } = liveMode
    ? await import("./LiveApp")
    : await import("./App");
  root.render(<App />);
}
root.render(
  <p className="nx-loading" role="status">
    Открываем bop Math…
  </p>,
);
void start().catch(() =>
  root.render(
    <main className="nx-main">
      <h1>Не удалось открыть приложение</h1>
      <button onClick={() => location.reload()}>Повторить</button>
    </main>,
  ),
);
