import { useState } from "react";
import { Tabs } from "@base-ui/react/tabs";
import { ArrowUpRight, ArrowLeft } from "lucide-react";
import {
  concepts,
  names,
  screens,
  titles,
  type Concept,
  type Screen,
} from "./model";

const captions = {
  arcade: "Короткие раунды, Боп и коллекционные билеты.",
  sport: "Тренировочный план, личные результаты и недельная лига.",
  smart: "Математика на первом плане, интерактивный график и разбор.",
};
export default function Gallery({ initial = "home" }: { initial?: Screen }) {
  const [screen, setScreen] = useState<Screen>(initial);
  const [preview, setPreview] = useState<Concept>("arcade");
  return (
    <main className="gallery">
      <header>
        <a
          className="gal-brand"
          href="./index.html"
          aria-label="Открыть исходный прототип"
        >
          <img alt="bop Math" src="./bop/wordmark.png" />
        </a>
        <a href="./next.html">Открыть новую версию ↗</a>
      </header>
      <section className="gal-intro">
        <div>
          <p>Telegram Mini App</p>
          <h1>Три взгляда на bop Math</h1>
        </div>
        <p>
          Выбери экран для сравнения. Открой любую версию, чтобы решить задачу и
          посмотреть, как изменится результат.
        </p>
      </section>
      <Tabs.Root
        value={screen}
        onValueChange={(v) => {
          const s = v as Screen;
          setScreen(s);
          history.replaceState(null, "", "#compare/" + s);
        }}
      >
        <Tabs.List className="gal-tabs" aria-label="Экран для сравнения">
          {screens.slice(0, 6).map((s) => (
            <Tabs.Tab value={s} key={s}>
              {titles[s]}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        <div
          className="gal-picker"
          role="group"
          aria-label="Концепция для просмотра"
        >
          {concepts.map((c) => (
            <button
              type="button"
              aria-pressed={preview === c}
              key={c}
              onClick={() => setPreview(c)}
            >
              {names[c]}
            </button>
          ))}
        </div>
        <Tabs.Panel value={screen} className="gal-grid">
          {concepts.map((c) => (
            <article
              key={c}
              data-preview={c === preview}
              className={"gal-column gal-" + c}
            >
              <div>
                <h2>{names[c]}</h2>
                <a
                  href={"#" + c + "/" + screen}
                  aria-label={"Открыть " + names[c] + " · " + titles[screen]}
                >
                  <ArrowUpRight size={22} />
                </a>
              </div>
              <p>{captions[c]}</p>
              <a className="gal-shot" href={"#" + c + "/" + screen}>
                <img
                  width={390}
                  height={844}
                  alt={
                    names[c] +
                    " · " +
                    titles[screen] +
                    ". Открыть интерактивный экран"
                  }
                  src={"./concepts/" + c + "-" + screen + ".png"}
                />
              </a>
            </article>
          ))}
        </Tabs.Panel>
      </Tabs.Root>
      <footer>
        <a href="./index.html">
          <ArrowLeft size={16} /> Исходный прототип
        </a>
        <a href="https://github.com/Surpd/OGE-bot/tree/codex/bop-math-mini-app/mini-app/concepts">
          Источники и решения <ArrowUpRight size={16} />
        </a>
      </footer>
    </main>
  );
}
