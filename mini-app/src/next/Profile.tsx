import { DeviceSettings } from "./DeviceSettings";
import type { useDevice } from "./device";
import { useState } from "react";
import { Switch } from "@astryxdesign/core/Switch";
import { ArrowRight, Settings2, Bookmark } from "./icons";
import { AwardArt } from "./awardArt";
import { Progress } from "./vendor/progress";
import CountUp from "./vendor/CountUp";
import type { AppState, Preferences } from "../store";
import type { AwardProgress } from "../rewards";
import type { NextScreen } from "./model";
import { LinkRow, Sheet } from "./controls";
import { useReducedMotion } from "motion/react";
export default function Profile({
  state,
  awards,
  favorites,
  go,
  update,
  device,
}: {
  device: ReturnType<typeof useDevice>;
  state: AppState;
  awards: AwardProgress[];
  favorites: string[];
  go: (s: NextScreen) => void;
  update: (p: Partial<Preferences>) => void;
}) {
  const [settings, setSettings] = useState(false),
    reduced = useReducedMotion();
  const pins = favorites.flatMap(
    (id) => awards.find((a) => a.id === id && a.earned) ?? [],
  );
  const level = 1 + Math.floor(state.xp / 150),
    earned = awards.filter((a) => a.earned);
  return (
    <div className="nx-profile">
      <header className="nx-pageheading">
        <h1>Профиль</h1>
        <button
          className="nx-round"
          onClick={() => setSettings(true)}
          aria-label="Настройки профиля"
        >
          <Settings2 size={21} />
        </button>
      </header>
      <section className="nx-profile-lead">
        <img
          src={"./bop/" + state.prefs.avatar + ".webp"}
          width="108"
          height="116"
          alt=""
        />
        <div>
          <p>Уровень {level}</p>
          <h2>{state.prefs.title || "Участник клуба"}</h2>
          <strong>
            {reduced || !state.prefs.motion ? (
              state.xp
            ) : (
              <CountUp
                from={Math.max(0, state.xp - (state.history[0]?.xp ?? 0))}
                to={state.xp}
                duration={0.6}
              />
            )}{" "}
            XP
          </strong>
        </div>
        <div className="nx-level">
          <Progress
            value={state.xp % 150}
            max={150}
            aria-label="Опыт текущего уровня"
          />
          <small>
            До уровня {level + 1} · {150 - (state.xp % 150)} XP
          </small>
        </div>
      </section>
      <section className="nx-pins">
        <header>
          <h2>Любимые награды</h2>
          <Bookmark size={19} />
        </header>
        {pins.length ? (
          <div className="nx-pin-grid">
            {pins.map((a) => (
              <button key={a.id} onClick={() => go("awards")}>
                <AwardArt award={a} />
                <b>{a.title}</b>
              </button>
            ))}
          </div>
        ) : (
          <p>
            Выбери в коллекции до трёх полученных наград для своего профиля.
          </p>
        )}
        <button className="nx-inline" onClick={() => go("awards")}>
          В коллекцию · {earned.length} / {awards.length}{" "}
          <ArrowRight size={17} />
        </button>
      </section>
      <LinkRow
        title="Последняя тренировка"
        note={state.history[0]?.title}
        onClick={() => go("result")}
      />
      <LinkRow
        title="Учебный прогресс"
        note="Самостоятельные решения и история активности"
        onClick={() => go("progress")}
      />
      <LinkRow
        title="Пробники"
        note="Баллы за экзамены и новый вариант"
        onClick={() => go("exam")}
      />
      <Sheet
        open={settings}
        onOpenChange={setSettings}
        title="Настройки профиля"
      >
        <fieldset className="nx-goal-choices">
          <legend>Задач в день</legend>
          {[3, 5, 10, 15].map((n) => (
            <button
              type="button"
              key={n}
              aria-pressed={n === state.prefs.goal}
              onClick={() => update({ goal: n })}
            >
              {n}
            </button>
          ))}
        </fieldset>
        <div className="nx-motion-setting">
          <Switch
            label="Анимации"
            labelPosition="start"
            value={state.prefs.motion}
            onChange={(motion) => update({ motion })}
          />
        </div>
        <DeviceSettings {...device} />
      </Sheet>
    </div>
  );
}
