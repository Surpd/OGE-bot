import { StreakBadge } from "./HybridStreak";

export function CandidateHeader({ avatar, days, mode }: { avatar: string; days?: number; mode?: string }) {
  return (
    <header className="nx-top candidate-header">
      <div>
        <a className="candidate-brand" href="#home" aria-label="bop Math · Главная">
          <img alt="bop Math" src="./bop/wordmark.png" width="94" height="38" />
        </a>
        {mode && <span className="club-mode">{mode}</span>}
        <StreakBadge days={days} />
        <a className="nx-avatar" href="#profile" aria-label="Открыть профиль">
          <img src={`./bop/${avatar}.webp`} width="33" height="33" alt="" />
        </a>
      </div>
    </header>
  );
}
