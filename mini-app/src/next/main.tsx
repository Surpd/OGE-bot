import type { MouseEvent } from "react";
import { applyDeviceTheme, readDevice } from "./device";
import { TrainingStatus } from "./TrainingStatus";
import { createRoot } from "react-dom/client";
import { companionEntry, hasTelegramSession, initializeHost, liveMode } from "./api";
import "./next.css";
import "./bop.css";
import "./club.css";
import "./candidate.css";
applyDeviceTheme(readDevice().theme);
const root = createRoot(document.getElementById("root")!);
async function start() {
  if (import.meta.env.MODE === "pilot") {
    // When Telegram already supplied initData, fetch the app while its SDK initializes.
    const [, preloadedApp] = await Promise.all([
      initializeHost(),
      hasTelegramSession() ? import("./LiveApp") : undefined,
    ]);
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
    const { default: LiveApp } = preloadedApp ?? await import("./LiveApp");
    root.render(<LiveApp />);
    return;
  }
  const galleryHash = () =>
    ["#home-art", "#home-final-studio"].includes(location.hash) ? location.hash : "";
  let entry: string | undefined;
  let revision = 0;

  const openLegacy = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.defaultPrevented || event.button !== 0 ||
        event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    // In WebKit, unloading the preview frames can cancel the new document's shared bundles.
    history.pushState(null, "", event.currentTarget.href);
    void update();
  };

  const update = async () => {
    const gallery = galleryHash();
    const nextEntry = location.search + gallery;
    if (entry === nextEntry) return;
    entry = nextEntry;
    const requested = ++revision;
    try {
      if (gallery === "#home-final-studio") {
        const { default: Studio } = await import("./HybridStudio");
        if (requested === revision) root.render(<Studio />);
      } else if (gallery === "#home-art") {
        const { default: Gallery } = await import("./HomeArtGallery");
        if (requested === revision) root.render(<Gallery onOpenLegacy={liveMode ? undefined : openLegacy} />);
      } else {
        if (liveMode) await initializeHost();
        const { default: App } = liveMode ? await import("./LiveApp") : await import("./App");
        if (requested === revision) {
          // Telegram launch normalization can rewrite the query without a navigation event.
          entry = location.search;
          applyDeviceTheme(readDevice().theme);
          root.render(<App key={entry} />);
        }
      }
    } catch {
      if (requested === revision) showStartupError();
    }
  };

  const onNavigation = () => void update();
  addEventListener("hashchange", onNavigation);
  addEventListener("popstate", onNavigation);
  await update();
}
root.render(
  <TrainingStatus title="Открываем bop Math…" />,
);
function showStartupError() {
  root.render(
    <main className="nx-main">
      <TrainingStatus kind="error" title="Не удалось открыть приложение" onRetry={() => location.reload()} />
    </main>,
  );
}

void start().catch(showStartupError);
