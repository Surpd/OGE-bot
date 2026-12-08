import { useState } from "react";
import { MantineProvider, RingProgress } from "@mantine/core";
import "@mantine/core/styles/RingProgress.css";
import {
  ArrowRight,
  ChevronRight,
  Flame,
  ListOrdered,
  CalendarDays,
} from "./icons";
import { ProductIcon } from "./icons";
import { getAwardProgress } from "../rewards";
import { launchPersonalPractice } from "./practice-model";
import { bank, recommended, type AppState } from "../store";
import { getLeague, getDailyRankedRuns } from "../rewards";
import { localDay } from "../store";
import { topics } from "../questions";
import type { Launch, NextScreen } from "./model";
import { BopBeat } from "./BopBeat";
import { LeagueInsignia } from "./Insignia";
import { Action, Sheet } from "./controls";
import {
  Stepper,
  StepperItem,
  StepperTrigger,
  StepperContent,
  StepperNav,
} from "./vendor/stepper";

export default function Today({
  state,
  go,
  launch,
  returning,
  still,
  count,
}: {
  count: number;
  returning: boolean;
  still: boolean;
  state: AppState;
  go: (s: NextScreen) => void;
  launch: Launch;
}) {
  const [plan, setPlan] = useState(false),
    [slot, setSlot] = useState(1);
  const ids = state.active?.ids ?? recommended(state, count),
    active = state.active;
  const date = new Date(),
    current = getLeague(state, date).current;
  const daily = getDailyRankedRuns(state.history).get(localDay(date));
  const begin = () => {
    setPlan(false);
    if (active) go("solve");
    else launchPersonalPractice(state, go, launch, count);
  };
  const nextAward = getAwardProgress(state)
    .filter((a) => !a.earned && a.rarity !== "secret")
    .sort((a, b) => b.current / b.target - a.current / a.target)[0];
  const left = Math.max(0, state.prefs.goal - state.todaySolved);
  return (
    <div className="nx-today">
      <header className="nx-pageheading">
        <div>
          <p>
            {new Intl.DateTimeFormat("ru-RU", {
              weekday: "long",
              day: "numeric",
              month: "long",
            }).format(date)}
          </p>
          <h1>Сегодня</h1>
        </div>
        <span className="nx-streak" aria-label={"Серия дней: " + state.streak}>
          <Flame size={20} />
          {state.streak} дн.
        </span>
      </header>
      <div className="nx-home-layout">
        <section className="nx-practice" aria-label="Твоя тренировка">
          <div className="nx-practice-scene">
            <p className="nx-practice-kind">
              {active ? "Начатая тренировка" : "Твоя тренировка"}
            </p>
            <BopBeat
              event={active ? "resume" : returning ? "return" : "welcome"}
              still={still}
            />
            <p className="nx-practice-plan">
              {active
                ? `Задание ${active.index + 1} из ${ids.length}`
                : `${ids.length} задания по твоим результатам`}
            </p>
          </div>
          <div className="nx-practice-actions">
            <Action onPress={begin}>
              {active ? "Продолжить" : "Начать тренировку"}{" "}
              <ArrowRight size={18} />
            </Action>
            <button
              className="nx-plan"
              onClick={() => setPlan(true)}
              aria-label="Состав тренировки"
            >
              <ListOrdered size={21} />
            </button>
          </div>
        </section>
        <section className="nx-goal">
          <button
            onClick={() => go("progress")}
            aria-label="Цель дня и учебный прогресс"
          >
            <MantineProvider withCssVariables={false} withGlobalClasses={false}>
              <RingProgress
                classNames={{
                  root: "nx-ring",
                  svg: "nx-ring-svg",
                  label: "nx-ring-label",
                }}
                size={80}
                thickness={7}
                roundCaps
                rootColor="#e4ded5"
                transitionDuration={state.prefs.motion ? 400 : 0}
                sections={[
                  {
                    value: Math.min(
                      100,
                      (100 * state.todaySolved) / state.prefs.goal,
                    ),
                    color: "#ea5227",
                  },
                ]}
                label={
                  <span className="nx-ring-number">{state.todaySolved}</span>
                }
              />
            </MantineProvider>
            <span>
              <small>Цель дня</small>
              <b>
                {state.todaySolved} <em>из {state.prefs.goal} задач</em>
              </b>
              <span>
                {left ? "Осталось решить ещё " + left : "Цель выполнена"}
              </span>
            </span>
            <ChevronRight size={19} />
          </button>
        </section>
        <section className="nx-agenda">
          <h2>События</h2>
          <button className="nx-event" onClick={() => go("daily")}>
            <CalendarDays size={25} />
            <span>
              <b>Вызов дня</b>
              <small>
                {daily
                  ? "Первый результат · " + daily.correct + " из " + daily.total
                  : "3 задания · в зачёт идёт первый подход"}
              </small>
            </span>
            <ArrowRight size={20} />
          </button>
          <button className="nx-event" onClick={() => go("league")}>
            <LeagueInsignia
              league={current.league.title}
              className="nx-home-insignia"
              decorative
            />
            <span>
              <b>Недельная лига</b>
              <small>
                {new URLSearchParams(location.search).get("demo") === "1"
                  ? "Демо-лига"
                  : "Личная практика"}{" "}
                · {current.xp} XP за неделю
              </small>
            </span>
            <ArrowRight size={20} />
          </button>
          <button className="nx-event" onClick={() => go("practice")}>
            <ProductIcon name="practice" />
            <span>
              <b>Маршрут практики</b>
              <small>Сюжеты, номера и типы ОГЭ</small>
            </span>
            <ArrowRight size={19} />
          </button>
          {nextAward && (
            <button className="nx-event" onClick={() => go("awards")}>
              <ProductIcon name="awards" />
              <span>
                <b>{nextAward.title}</b>
                <small>
                  Ближайшая награда · {nextAward.current} из {nextAward.target}
                </small>
              </span>
              <ArrowRight size={19} />
            </button>
          )}
        </section>
      </div>
      <Sheet
        open={plan}
        onOpenChange={setPlan}
        title="Состав тренировки"
        description={
          active ? active.title : "Персональная подборка из банка ОГЭ"
        }
      >
        <Stepper value={slot} onValueChange={setSlot}>
          <StepperNav>
            {ids.map((id, i) => (
              <StepperItem step={i + 1} key={id}>
                <StepperTrigger>№{bank.get(id)?.no}</StepperTrigger>
              </StepperItem>
            ))}
          </StepperNav>
          {ids.map((id, i) => {
            const q = bank.get(id)!;
            return (
              <StepperContent key={id} value={i + 1}>
                <h3>{topics[q.no - 1]}</h3>
                <p>{q.type}</p>
              </StepperContent>
            );
          })}
        </Stepper>
        <Action onPress={begin}>
          {active ? "Продолжить" : "Начать тренировку"} <ArrowRight size={18} />
        </Action>
      </Sheet>
    </div>
  );
}
