import ClubGallery from "./ClubGallery";
import { useState } from "react";
import {
  ArrowRight,
  BookOpen,
  Check,
  ChevronLeft,
  House,
  Trophy,
  UserRound,
  X,
} from "./icons";
import { LEAGUES } from "../rewards";
import { BopBeat } from "./BopBeat";
import { Action, LinkRow, Sheet } from "./controls";
import { LeagueInsignia, StudioAward, type AwardFamily } from "./Insignia";
import { Tabbar } from "./vendor/Tabbar";
import "./learning.css";
import "./studio.css";

const awardFamilies: { id: AwardFamily; title: string; caption: string }[] = [
  { id: "algebra", title: "Алгебра", caption: "График параболы" },
  { id: "geometry", title: "Геометрия", caption: "Угольник и циркуль" },
  { id: "streak", title: "Серия", caption: "Секундомер и дорожка" },
  { id: "season", title: "Кубок", caption: "Кубок с гравировкой Σ" },
];

const gallerySections = [
  { id: "studio-awards", label: "Награды" },
  { id: "studio-leagues", label: "Лиги" },
  { id: "studio-bop", label: "Боп" },
  { id: "studio-controls", label: "Компоненты" },
];

const productTabs = [
  { label: "Главная", Icon: House },
  { label: "Практика", Icon: BookOpen },
  { label: "Арена", Icon: Trophy },
  { label: "Профиль", Icon: UserRound },
];

const bopEvents = [
  { event: "return", label: "Возвращение" },
  { event: "difficulty", label: "Поддержка" },
  { event: "strong", label: "Сильный результат" },
] as const;

export default function Studio() {
  const [level, setLevel] = useState(4);
  const [tab, setTab] = useState("Главная");
  const [sheet, setSheet] = useState(false);
  const [answer, setAnswer] = useState("");
  const [result, setResult] = useState<boolean | null>(null);
  const [scene, setScene] = useState<{
    event: (typeof bopEvents)[number]["event"];
    play: number;
  }>({
    event: "return",
    play: 0,
  });

  return (
    <div className="studio">
      <a className="studio-back" href="#home">
        <ChevronLeft size={18} strokeWidth={1.8} /> На главную
      </a>

      <header className="studio-hero">
        <div className="studio-hero-copy">
          <h1>Студия Бопа</h1>
        </div>
        <div className="studio-hero-art" aria-hidden="true">
          <StudioAward family="geometry" level={3} decorative />
          <LeagueInsignia league="Золотая лига" decorative />
          <StudioAward family="streak" level={4} decorative />
        </div>
      </header>

      <ClubGallery/>
      <nav className="studio-jumps" aria-label="Разделы студии">
        {gallerySections.map(({ id, label }) => (
          <button
            key={id}
            type="button"
            onClick={() => {
              const section = document.getElementById(id);
              section?.focus({ preventScroll: true });
              section?.scrollIntoView({ block: "start" });
            }}
          >
            {label}
          </button>
        ))}
      </nav>

      <section
        tabIndex={-1}
        id="studio-awards"
        aria-labelledby="studio-award-title"
      >
        <div className="studio-heading">
          <h2 id="studio-award-title">Награды</h2>
          <div
            className="studio-options"
            role="group"
            aria-label="Вариант рисунка"
          >
            {[1, 2, 3, 4].map((value) => (
              <button
                type="button"
                key={value}
                aria-label={`Вариант ${value}`}
                aria-pressed={level === value}
                onClick={() => setLevel(value)}
              >
                {value}
              </button>
            ))}
          </div>
        </div>
        <div className="studio-specimens">
          {awardFamilies.map(({ id, title, caption }) => (
            <figure
              className={`studio-specimen studio-specimen--${id}`}
              key={id}
            >
              <StudioAward family={id} level={level} decorative />
              <figcaption>
                <strong>{title}</strong>
                <span>{caption}</span>
              </figcaption>
            </figure>
          ))}
        </div>
      </section>

      <section
        tabIndex={-1}
        id="studio-leagues"
        aria-labelledby="studio-league-title"
      >
        <h2 id="studio-league-title">Лиги</h2>
        <div className="studio-insignia">
          {LEAGUES.map(({ title }) => (
            <figure key={title}>
              <LeagueInsignia league={title} decorative />
              <figcaption>{title}</figcaption>
            </figure>
          ))}
        </div>
      </section>

      <section tabIndex={-1} id="studio-bop" aria-labelledby="studio-bop-title">
        <h2 id="studio-bop-title">Боп на тренировке</h2>
        <div className="studio-scenes">
          <div className="studio-scene">
            <BopBeat key={scene.play} event={scene.event} />
          </div>
          <div
            className="studio-options studio-scene-options"
            role="group"
            aria-label="Сцена Бопа"
          >
            {bopEvents.map(({ event, label }) => (
              <button
                type="button"
                key={event}
                aria-pressed={scene.event === event}
                onClick={() =>
                  setScene(({ play }) => ({ event, play: play + 1 }))
                }
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </section>

      <section
        tabIndex={-1}
        id="studio-controls"
        aria-labelledby="studio-control-title"
      >
        <h2 id="studio-control-title">Компоненты</h2>
        <div className="studio-components">
          <div className="studio-sample">
            <h3>Действия</h3>
            <div className="studio-actions">
              <Action onPress={() => setSheet(true)}>
                Открыть <ArrowRight size={17} strokeWidth={1.8} />
              </Action>
              <Action isDisabled>Недоступно</Action>
            </div>
            <LinkRow
              title="Правила тренировки"
              onClick={() => setSheet(true)}
            />
          </div>
          <form
            className="studio-sample ln-screen"
            onSubmit={(event) => {
              event.preventDefault();
              if (answer.trim())
                setResult(/^\+?12(?:[.,]0+)?$/.test(answer.trim()));
            }}
          >
            <label htmlFor="studio-answer">Сколько будет 3 × 4?</label>
            <div className="studio-answer">
              <input
                id="studio-answer"
                className="ln-answer-input"
                inputMode="decimal"
                placeholder="Ответ"
                value={answer}
                onChange={(event) => {
                  setAnswer(event.currentTarget.value);
                  setResult(null);
                }}
                aria-describedby={
                  result === null ? undefined : "studio-feedback"
                }
                aria-invalid={result === false}
              />
              <Action type="submit" isDisabled={!answer.trim()}>
                Проверить
              </Action>
            </div>
            <p className="studio-feedback" id="studio-feedback" role="status">
              {result === true && (
                <>
                  <Check size={18} strokeWidth={1.8} /> Верно
                </>
              )}
              {result === false && (
                <>
                  <X size={18} strokeWidth={1.8} /> Попробуй ещё раз
                </>
              )}
            </p>
          </form>
          <div className="studio-sample studio-navbar">
            <h3>Нижняя навигация</h3>
            <Tabbar label="Образец нижней навигации">
              {productTabs.map(({ label, Icon }) => (
                <Tabbar.Item
                  key={label}
                  selected={label === tab}
                  text={label}
                  onClick={() => setTab(label)}
                >
                  <Icon size={22} strokeWidth={1.8} />
                </Tabbar.Item>
              ))}
            </Tabbar>
          </div>
        </div>
      </section>
      <Sheet title="Правила тренировки" open={sheet} onOpenChange={setSheet}>
        <p>
          Реши пример и проверь ответ. После ошибки можно попробовать снова.
        </p>
        <Action onPress={() => setSheet(false)}>Понятно</Action>
      </Sheet>
    </div>
  );
}
