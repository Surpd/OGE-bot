import type { LiveAward } from "./api";
import type { ReactNode } from "react";
import { ProductIcon, type ProductIconName } from "./icons";
import "./arena.css";
import "./sport-account.css";

export const arenaPages = [
  ["league", "Лига"], ["daily", "Вызов дня"], ["challenges", "Испытания"], ["season", "Сезон"],
] as const;

export function ArenaFrame({ active, children }: { active: string; children: ReactNode }) {
  return <section className="next-arena sport-arena">
    <header className="arena-head"><h1>Арена</h1><ProductIcon name="arena" size={43} /></header>
    <nav className="arena-nav sport-arena-nav" aria-label="Разделы арены">
      {arenaPages.map(([id, title]) => <a href={"#" + id} key={id}
        aria-current={id === active ? "page" : undefined}>{title}</a>)}
    </nav>
    {children}
  </section>;
}

export function EventHero({ art, label, title, children, variant }: {
  art: string; label: string; title: string; children?: ReactNode; variant?: string;
}) {
  return <section className={"sport-event " + (variant ?? "")}>
    <img className="sport-event-art" src={art} alt="" width="162" height="162" />
    <p>{label}</p><h2>{title}</h2>
    {children}
  </section>;
}

export function MetricRail({ progress, target, label, checkpoints = false }: {
  progress: number; target: number; label: string; checkpoints?: boolean;
}) {
  return <div className="sport-rail">
    <progress aria-label={label} value={Math.min(progress, target)} max={Math.max(1, target)} />
    {checkpoints && <div className="sport-rail-marks" aria-hidden="true">
      {[25, 50, 75, 100].map((point) => <i key={point} style={{ left: point + "%" }}
        data-reached={progress * 100 >= target * point} />)}
    </div>}
  </div>;
}

export function ChallengeTrack({ title, period, progress, target, icon, reward }: {
  title: string; period: string; progress: number; target: number; icon: ProductIconName; reward?: LiveAward;
}) {
  const complete = progress >= target;
  return <article className="sport-challenge" data-complete={complete}>
    <ProductIcon name={icon} size={60} />
    <div><p>{period}</p><h3>{title}</h3></div>
    <strong>{progress}<small>/{target}</small></strong>
    <MetricRail progress={progress} target={target} label={title} />
    <span className="sport-status">{complete ? "Выполнено" : "В процессе"}{reward && (reward.earned ? " · Награда получена" : " · Награда за выполнение")}</span>
  </article>;
}

export function until(end: number, now = Date.now()) {
  if (!Number.isFinite(end)) return "";
  if (end <= now) return "период завершён";
  const hours = Math.max(0, Math.ceil((end - now) / 3_600_000));
  if (hours > 24) return `${Math.floor(hours / 24)} д ${hours % 24} ч`;
  return hours <= 1 ? "менее часа" : hours + " ч";
}
