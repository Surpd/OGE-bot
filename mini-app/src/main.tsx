import { createRoot } from "react-dom/client";
import App from "./App";
import { mockRepository, type LearningRepository } from "./store";
import "./styles.css";

function storage() {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

const root = createRoot(document.getElementById("root")!);
async function openApp(repository: LearningRepository) {
  try {
    const initial = await repository.load();
    root.render(<App initial={initial} repository={repository} />);
  } catch {
    root.render(
      <main>
        <h1>Не удалось открыть кабинет</h1>
        <button onClick={() => void openApp(repository)}>
          Попробовать ещё раз
        </button>
      </main>,
    );
  }
}
void openApp(mockRepository(storage()));
