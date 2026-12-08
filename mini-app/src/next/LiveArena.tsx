import type { Bootstrap, LiveAward } from "./api";
import { Action } from "./controls";
import { ProductIcon } from "./icons";
import { ArenaFrame, ChallengeTrack, EventHero, MetricRail, until } from "./ArenaPresentation";

type ArenaData = Bootstrap["arena"];
const leagues = {
  bronze: "Бронзовая лига",
  silver: "Серебряная лига",
  gold: "Золотая лига",
  diamond: "Алмазная лига",
};
const eventDate = new Intl.DateTimeFormat("ru-RU", {
  day: "numeric", month: "long", timeZone: "Europe/Moscow",
});
const moscowMidnight = (day: string) => Date.parse(day + "T00:00:00+03:00");

function League({ league, busy, joinLeague, requestLeave, train, hasActiveTraining }: {
  league: ArenaData["league"];
  busy: boolean;
  joinLeague: () => void;
  requestLeave: () => void;
  train: () => void;
  hasActiveTraining: boolean;
}) {
  const boundary = league.promotion_boundary;
  const deadline = moscowMidnight(league.ends_on);
  const cutoff = boundary == null ? undefined : league.entries.filter((row) => row.rank <= boundary).at(-1);
  const xpGap = cutoff && boundary != null && league.rank != null && league.rank > boundary
    ? cutoff.xp - league.xp : undefined;
  return <>
    <EventHero
      art={`./club/awards/league-${1 + (league.tier_index ?? 0)}.webp`}
      label={`Недельный зачёт · ${until(deadline)}`}
      title={leagues[league.tier ?? "bronze"]}
    >
      <div className="sport-hero-stats">
        <div><strong>{league.xp}</strong><span>XP за неделю</span></div>
        {league.rank != null && <div>
          <strong>{league.rank}<small>/{league.participants}</small></strong>
          <span>место</span>
        </div>}
      </div>
    </EventHero>
    <Action className="sport-arena-action" isDisabled={busy} onPress={league.opted_in ? train : joinLeague}>
      {league.opted_in
        ? hasActiveTraining ? "Продолжить тренировку" : "Начать тренировку"
        : "Участвовать на этой неделе"}
    </Action>
    {league.entries.length ? <section className="arena-section">
      <h2>Таблица недели</h2>
      {boundary != null && <p className="sport-zone-label">
        {league.rank != null && league.rank <= boundary
          ? "Ты в зоне повышения"
          : `До повышения — войти в топ-${boundary}`}
      </p>}
      {xpGap !== undefined && xpGap > 0 && cutoff && <div className="sport-chase">
        <strong>{xpGap} <small>XP</small></strong><span>до счёта на границе повышения</span>
        <MetricRail progress={league.xp} target={cutoff.xp} label="XP относительно границы повышения" />
      </div>}
      <ol className="arena-standings sport-standings">
        {league.entries.map((row, index) => <li
          key={row.rank + ":" + row.name}
          className={row.is_you ? "arena-self" : undefined}
        >
          {boundary != null && index === 0 && row.rank <= boundary &&
            <span className="arena-zone">Зона повышения · топ-{boundary}</span>}
          {boundary != null && index > 0 && league.entries[index - 1].rank <= boundary && row.rank > boundary &&
            <span className="sport-promotion-line" aria-label="Граница повышения" />}
          <div className="arena-rank-row">
            <span className="arena-rank-number">{row.rank}</span>
            <span className="arena-initial" aria-hidden="true">{Array.from(row.name)[0]}</span>
            <strong>{row.name}</strong>
            <strong>{row.xp} <small>XP</small></strong>
          </div>
        </li>)}
      </ol>
      {league.participants > league.entries.length &&
        <p className="arena-note">Показаны первые {league.entries.length} участников.</p>}
    </section> : <section className="sport-entry">
      <ProductIcon name="arena" size={54} />
      <div>
        <h2>{league.opted_in ? "Стартовая группа" : "Вступай в лигу"}</h2>
        <p>{league.opted_in
          ? league.participants < 3
            ? `В группе ${league.participants} из 3 участников для рейтинга. Очки уже идут в зачёт.`
            : "Группа собралась. Таблица появится после первых зачётных решений."
          : "После вступления решения в боте и приложении принесут очки до конца недели."}</p>
      </div>
    </section>}
    <details className="arena-archive">
      <summary>Как работает лига</summary>
      <p>Очки начисляются за зачётные решения коротких заданий в боте и приложении
        за время участия. Недельный зачёт заканчивается в понедельник в 00:00 по Москве.
        На каждую неделю нужно записываться отдельно.</p>
      <p>Рейтинг открывается от трёх участников лиги. Место появляется, когда набраны очки.
        При равном счёте участники делят место. {boundary != null && `Для повышения нужно
        занять место в топ-${boundary} к закрытию недели.`}</p>
    </details>
    {league.opted_in && <button className="nx-inline" type="button" disabled={busy} onClick={requestLeave}>
      Выйти из рейтинга
    </button>}
    {league.last_result && <section className="arena-section">
      <h2>Последняя неделя участия</h2>
      <p>С {eventDate.format(moscowMidnight(league.last_result.week))} · {league.last_result.xp} XP
        {league.last_result.rank != null && ` · ${league.last_result.rank} место`}</p>
      {league.last_result.tier !== league.last_result.next_tier &&
        <p>Повышение · {leagues[league.last_result.next_tier]}</p>}
    </section>}
  </>;
}

function Daily({ day, result, busy, start }: {
  day: string;
  result: ArenaData["daily_challenge"];
  busy: boolean;
  start: () => void;
}) {
  const startOfDay = moscowMidnight(day);
  const end = startOfDay + 86_400_000;
  const date = eventDate.format(startOfDay);
  const time = end > Date.now() ? "до обновления " + until(end) : "день завершён";
  return <>
    <EventHero art="./club/home-final/daily-target.webp" label={date + " · " + time}
      title="Вызов дня" variant="sport-event-daily"
    >
      <div className="sport-hero-stats"><div>
        <strong>{result.played ? (result.correct == null ? "—" : `${Number(result.correct)}/1`) : "01"}</strong>
        <span>{result.played ? "первый подход" : "общее задание"}</span>
      </div></div>
    </EventHero>
    <Action className="sport-arena-action" isDisabled={busy} onPress={start}>
      {result.played ? "Повторить вне зачёта" : "Принять вызов"}
    </Action>
    <p className="sport-event-note">В зачёт идёт первый подход. Вызов обновляется в полночь по Москве.</p>
  </>;
}

function Challenges({ game, awards }: { game: ArenaData; awards: LiveAward[] }) {
  return <div className="sport-challenges">
    {game.daily_challenges.length + game.weekly_challenges.length === 0 &&
      <p>Сейчас активных испытаний нет.</p>}
    {game.daily_challenges.map((meter, index) => <ChallengeTrack
      key={meter.id ?? index}
      period="Сегодня"
      title="Решить самостоятельно"
      icon="challenges"
      reward={awards.find(({ id }) => id === `daily:${game.day}:${meter.id}`)}
      {...meter}
    />)}
    {game.weekly_challenges.map((meter, index) => <ChallengeTrack
      key={meter.id ?? index}
      period="На этой неделе"
      title="Исправить ошибки"
      icon="errors"
      reward={awards.find(({ id }) => id === `weekly:${game.league.ends_on}:${meter.id}`)}
      {...meter}
    />)}
  </div>;
}

function Season({ season, awards }: { season: ArenaData["season"]; awards: LiveAward[] }) {
  const seasonAward = awards.find(({ id }) => id === "season:" + season.id);
  const archive = awards
    .filter(({ id, earned }) => earned && id.startsWith("season:") && id !== "season:" + season.id)
    .sort((a, b) => b.id.localeCompare(a.id));
  const trophy = "./club/awards/season-4.webp";
  const art = season.id.endsWith("Q4") ? "./club/home-final/winter-cup.webp" : trophy;
  const complete = season.progress >= season.target;
  const status = seasonAward?.earned ? "Получено" : complete ? "Выполнено" : `Осталось ${season.target - season.progress} XP`;

  return <>
    <EventHero art={art} label={`До ${eventDate.format(moscowMidnight(season.ends_on) - 1)}`}
      title={`Сезон ${season.id}`} variant="sport-event-season"
    >
      <div className="sport-hero-stats"><div>
        <strong>{season.progress}<small>/{season.target}</small></strong>
        <span>XP за сезон</span>
      </div></div>
    </EventHero>
    <section className="arena-section sport-season-course">
      <h2>Дистанция сезона</h2>
      {season.starts_on && <p>Личная цель с {eventDate.format(moscowMidnight(season.starts_on))}.
        Опыт из тренировок в боте и приложении суммируется.</p>}
      <MetricRail progress={season.progress} target={season.target} label="Опыт сезона" checkpoints />
      <div className="sport-season-finish" data-earned={seasonAward?.earned ?? false}>
        <img src={trophy} alt="" width="68" height="68" />
        <div><strong>{seasonAward ? "Кубок сезона" : "Цель сезона"}</strong><p>{status}</p></div>
      </div>
    </section>
    <details className="arena-archive">
      <summary>Архив сезонов</summary>
      {archive.length ? <ul className="arena-records">
        {archive.map((award) => <li key={award.id}>
          <strong>Сезон {award.id.slice(7)}</strong><span>Кубок получен</span>
        </li>)}
      </ul> : <p className="arena-note">Здесь появятся кубки завершённых сезонов.</p>}
    </details>
  </>;
}

export default function LiveArena({
  game, awards, screen, busy, joinLeague, requestLeave, train, hasActiveTraining, startChallenge,
}: {
  game: ArenaData;
  awards: LiveAward[];
  screen: string;
  busy: boolean;
  joinLeague: () => void;
  requestLeave: () => void;
  train: () => void;
  hasActiveTraining: boolean;
  startChallenge: () => void;
}) {
  return <ArenaFrame active={screen}>
    {screen === "league" && <League league={game.league} busy={busy}
      joinLeague={joinLeague} requestLeave={requestLeave} train={train} hasActiveTraining={hasActiveTraining} />}
    {screen === "daily" && <Daily day={game.day} result={game.daily_challenge} busy={busy} start={startChallenge} />}
    {screen === "challenges" && <Challenges game={game} awards={awards} />}
    {screen === "season" && <Season season={game.season} awards={awards} />}
  </ArenaFrame>;
}
