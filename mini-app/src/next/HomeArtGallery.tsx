import { useState, type MouseEvent } from "react";
import { directions, scenes, type Scene, type Direction } from "./art-scenes";
import { ProductIcon } from "./icons";
import "./home-art-gallery.css";

const names = { sport: "Sport", adventure: "Adventure", club: "Club" };
const poses = {
  point: "Предлагает тренировку",
  map: "Выбирает маршрут",
  lean: "Встречает в клубе",
  notebook: "Продолжает работу",
  think: "Обдумывает задачу",
  approve: "Отмечает цель",
  trophy: "Показывает награду",
};
export default function HomeArtGallery({ onOpenLegacy }: { onOpenLegacy?: (event: MouseEvent<HTMLAnchorElement>) => void }) {
  const [direction, select] = useState<Direction>("sport");
  const [scene, setScene] = useState<Scene>("streak");
  const [theme, setTheme] = useState("light");
  return (
    <main className="art-gallery">
      <header>
        <img src="./bop/wordmark.png" alt="bop Math" width="95" />
        <a href="./next-docs/home-art/index.html">Снимки и видео ↗</a>
      </header>
      <h1>Три главные</h1>
      <section className="art-toolbar" aria-label="Параметры сравнения">
        <label>
          Состояние ученика
          <select
            value={scene}
            onChange={(e) => setScene(e.target.value as Scene)}
          >
            {Object.entries(scenes).map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Оформление
          <select value={theme} onChange={(e) => setTheme(e.target.value)}>
            <option value="light">Светлое</option>
            <option value="dark">Тёмное</option>
          </select>
        </label>
      </section>
      <div className="art-tabs">
        {directions.map((d) => (
          <button
            key={d}
            aria-pressed={direction === d}
            onClick={() => select(d)}
          >
            {names[d]}
          </button>
        ))}
      </div>
      <div className="art-frames">
        {directions.map((d) => {
          const url =
            "./next.html?art=" +
            d +
            "&scene=" +
            scene +
            "&theme=" +
            theme +
            "#home";
          return (
            <section key={d} data-selected={direction === d}>
              <div>
                <h2>{names[d]}</h2>
                <a href={url}>Открыть отдельно ↗</a>
              </div>
              <iframe
                key={url}
                src={url}
                title={names[d] + " · " + scenes[scene]}
              />
            </section>
          );
        })}
      </div>
      <h2>Материалы системы</h2>
      <div className="art-spec">
        <section>
          <h3>Типографика</h3>
          <strong>Сегодня</strong>
          <p>Onest · заголовки и действия</p>
          <b>12 / 15</b>
          <p>Oswald · числовой акцент</p>
        </section>
        <section>
          <h3>Палитра</h3>
          {[
            ["#ff8248", "Действие"],
            ["#202226", "Графит"],
            ["#f7f4ef", "Фон"],
            ["#1f7144", "Закрепление"],
          ].map(([color, label]) => (
            <p key={color}>
              <i style={{ background: color }} />
              {label}
            </p>
          ))}
        </section>
        <section>
          <h3>Навигация</h3>
          <p className="art-icon-strip">
            {(["home", "practice", "arena", "profile"] as const).map((icon) => (
              <ProductIcon key={icon} name={icon} />
            ))}
          </p>
          <a href="./next.html#studio">Иконки и состояния ↗</a>
        </section>
      </div>
      <h2>Боп в действии</h2>
      <p>Эскизы из студии, использованные для примерки на главной.</p>
      <div className="art-poses">
        {Object.entries(poses).map(([file, label]) => (
          <figure key={file}>
            <img loading="lazy" src={"./club/poses/" + file + ".webp"} alt="" />
            <figcaption>{label}</figcaption>
          </figure>
        ))}
      </div>
      <footer>
        <a href="./next.html#studio">15 эскизов поз ↗</a>
        <a href="./next.html?home=legacy#home" onClick={onOpenLegacy}>Исходная главная ↗</a>
      </footer>
    </main>
  );
}
