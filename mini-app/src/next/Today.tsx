import { useState } from "react";
import { MantineProvider, RingProgress } from "@mantine/core";
import "@mantine/core/styles/RingProgress.css";
import {
  ArrowRight,
  ChevronRight,
  Flame,
  ListOrdered,
  Play,
  Trophy,
  CalendarDays,
  Target,
} from "lucide-react";
import { bank, recommended, type AppState } from "../store";
import { getLeague, getDailyRankedRuns } from "../rewards";
import { localDay } from "../store";
import { topics } from "../questions";
import type { Launch, NextScreen } from "./model";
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
}: {
  state: AppState;
  go: (s: NextScreen) => void;
  launch: Launch;
}) {
  const [plan, setPlan] = useState(false),
    [slot, setSlot] = useState(1);
  const ids = state.active?.ids ?? recommended(state),
    active = state.active;
  const date = new Date(),
    current = getLeague(state, date).current;
  const daily = getDailyRankedRuns(state.history).get(localDay(date));
  const begin = () => {
    setPlan(false);
    if (active) go("solve");
    else launch("practice", ids, "Тренировка с Бопом");
  };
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
        <section className="nx-coach">
          <div className="nx-arc" aria-hidden="true" />
          <img
            className="nx-coach-portrait"
            src="./bop/coach.webp"
            alt=""
            width="380"
            height="410"
            fetchPriority="high"
          />
          <div className="nx-coach-copy">
            <p className="nx-coach-tag">
              <span /> {active ? "Тренировка начата" : "Подборка Бопа"}
            </p>
            <h2>
              {active ? (
                "Продолжим?"
              ) : (
                <>
                  Время
                  <br />
                  разминки
                </>
              )}
            </h2>
            <p>
              {active
                ? "Задание " + (active.index + 1) + " из " + ids.length
                : ids.length + " задания по твоим результатам"}
            </p>
          </div>
          <div className="nx-coach-actions">
            <Action onPress={begin}>
              <Play size={16} fill="currentColor" />
              {active ? "Продолжить" : "Начать тренировку"}
            </Action>
            <button
              onClick={() => setPlan(true)}
              aria-label="Состав тренировки"
              title="Состав тренировки"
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
                label={<Target size={26} strokeWidth={1.7} />}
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
          <h2>В игре сегодня</h2>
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
            <Trophy size={25} />
            <span>
              <b>{current.league.title}</b>
              <small>
                {current.rank}-е место · {current.xp} XP за неделю
              </small>
            </span>
            <ArrowRight size={20} />
          </button>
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
