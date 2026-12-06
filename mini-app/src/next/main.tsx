import { applyDeviceTheme, readDevice } from "./device";
import { createRoot } from "react-dom/client";
import { initializeHost, liveMode } from "./api";
import "./next.css";
import "./bop.css";
import "./club.css";
applyDeviceTheme(readDevice().theme);
const root = createRoot(document.getElementById("root")!);
async function start() {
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
