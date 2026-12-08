import { useState } from "react";
import { ProductIcon, iconNames } from "./icons";
export const artFamilies = {
  math: "Математика",
  streak: "Серия дней",
  independent: "Самостоятельность",
  recovery: "Исправление ошибок",
  challenge: "Испытания",
  exam: "Пробники",
  league: "Лиги",
  season: "Сезоны",
};
export type ArtFamily = keyof typeof artFamilies;
export function ClubMedal({
  family,
  tier,
  title = "",
  collectible,
}: {
  family: ArtFamily;
  tier: number;
  title?: string;
  collectible?: string;
}) {
  return (
    <span className="club-medal nx-aw-art" data-master={!collectible && tier === 5}>
      <img
        alt={title}
        loading="lazy"
        src={collectible ? `./club/awards/${collectible}.webp` :
          "./club/awards/" +
          family +
          "-" +
          Math.min(4, Math.max(1, tier)) +
          ".webp"
        }
      />
    </span>
  );
}
const labels = [
  "Главная",
  "Практика",
  "Арена",
  "Профиль",
  "Опыт",
  "Серия",
  "Прогресс",
  "Персональная",
  "Ошибки",
  "Смешанная",
  "Своя",
  "Пробник",
  "Подсказка",
  "Вызов дня",
  "Испытания",
  "Лига",
  "Сезон",
  "Награды",
  "Геометрия",
  "Алгебра",
];
export default function ClubGallery() {
  const [size, setSize] = useState(32),
    [active, setActive] = useState(true),
    [tier, setTier] = useState(1);
  return (
    <section className="club-asset-gallery" id="club-gallery">
      <h2>Предметная система</h2>
      <div className="club-toolbox">
        <fieldset className="nx-goal-choices">
          <legend>Размер иконок</legend>
          {[24, 28, 32, 48, 64].map((n) => (
            <button
              key={n}
              aria-pressed={size === n}
              onClick={() => setSize(n)}
            >
              {n}
            </button>
          ))}
        </fieldset>
        <button
          className="nx-inline"
          aria-pressed={active}
          onClick={() => setActive(!active)}
        >
          {active ? "Активное состояние" : "Неактивное состояние"}
        </button>
      </div>
      <div className="club-art">
        {iconNames.map((name, i) => (
          <figure key={name}>
            <div className="club-icon-sample">
              <ProductIcon name={name} size={size} active={active} />
            </div>
            <figcaption>{labels[i]}</figcaption>
          </figure>
        ))}
      </div>
      <h2>Состояния маршрута</h2>
      <div className="club-stage-list">
        {["Не начато", "В работе", "Закреплено", "Персональная"].map((s) => (
          <span key={s}>
            <i />
            {s}
          </span>
        ))}
      </div>
      <h2>Семейства наград</h2>
      <fieldset className="nx-goal-choices">
        <legend>Ступень</legend>
        {[1, 2, 3, 4, 5].map((n) => (
          <button key={n} aria-pressed={tier === n} onClick={() => setTier(n)}>
            {n}
          </button>
        ))}
      </fieldset>
      <div className="club-award-grid">
        {Object.entries(artFamilies).map(([k, label]) => (
          <figure key={k}>
            <ClubMedal family={k as ArtFamily} tier={tier} />
            <figcaption>{label}</figcaption>
          </figure>
        ))}
      </div>
      <h2>Новые позы Бопа</h2>
      <p>Кандидаты на художественную приёмку.</p>
      <div className="club-poses">
        {[
          "walk",
          "point",
          "sit",
          "lean",
          "map",
          "drawing",
          "notebook",
          "think",
          "wait",
          "approve",
          "support",
          "mastery",
          "trophy",
          "promote",
          "season",
        ].map((p, i) => (
          <figure key={p}>
            <img loading="lazy" src={"./club/poses/" + p + ".webp"} alt="" />
            <figcaption>
              {
                [
                  "В пути",
                  "Направление",
                  "Привал",
                  "Указатель",
                  "Карта",
                  "Чертёж",
                  "Тетрадь",
                  "Размышление",
                  "Ожидание",
                  "Одобрение",
                  "Поддержка",
                  "Закрепление",
                  "Трофей",
                  "Повышение",
                  "Сезон",
                ][i]
              }
            </figcaption>
          </figure>
        ))}
      </div>
    </section>
  );
}
