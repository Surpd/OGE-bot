import { useEffect, useState } from "react";
import { CollectionScore, FavoriteRack } from "./ProfilePresentation";
import { MetricRail } from "./ArenaPresentation";
import { ClubMedal } from "./ClubGallery";
import { Sheet, Action } from "./controls";
import type { LiveAward } from "./api";
import { describeAward } from "./live-award-model";
function collectionSeries(awards: LiveAward[]) {
  const groups = new Map<string, LiveAward[]>();
  for (const award of awards) {
    const [period, , goal] = award.id.split(":");
    const key = goal && (period === "daily" || period === "weekly") ? period + ":" + goal : award.id;
    const editions = groups.get(key);
    if (editions) editions.push(award);
    else groups.set(key, [award]);
  }
  return [...groups.values()].map((editions) => editions.sort((a, b) => b.id.localeCompare(a.id)));
}
export function FavoriteShelf({
  awards,
  ids,
}: {
  awards: LiveAward[];
  ids: string[];
}) {
  const pins = ids.flatMap((id) => awards.find((award) => award.id === id && award.earned) ?? []);
  const groups = collectionSeries(awards);
  return <FavoriteRack count={groups.filter((group) => group.some((award) => award.earned)).length + "/" + groups.length}
    onOpen={() => { location.hash = "awards"; }}>
    {pins.length > 0 && <div className="club-award-grid">
      {pins.map((award) => {
        const art = describeAward(award, awards);
        return <a key={award.id} href="#awards"><ClubMedal {...art} /><small>{art.title}</small></a>;
      })}
    </div>}
  </FavoriteRack>;
}
export default function LiveCollection({
  awards,
  favorites,
  onPin,
  onSeen,
}: {
  awards: LiveAward[];
  favorites: string[];
  onSeen: (id: string) => Promise<void>;
  onPin: (ids: string[]) => Promise<void>;
}) {
  const [selectedId, select] = useState<string>(),
    [filter, setFilter] = useState("all");
  const selected = awards.find((award) => award.id === selectedId);
  useEffect(() => {
    if (selected?.earned && !selected.seen_at) void onSeen(selected.id);
  }, [selected?.id, selected?.earned, selected?.seen_at, onSeen]);
  const art = selected && describeAward(selected, awards);
  const shown = awards.filter((award) => filter === "all" ||
    (filter === "earned" ? award.earned : favorites.includes(award.id)));
  const groups = collectionSeries(awards);
  const selectedSeries = selected && groups.find((group) => group.some((item) => item.id === selected.id));
  return (
    <section className="sport-collection">
      <header className="nx-pageheading"><h1>Коллекция</h1></header>
      <CollectionScore earned={groups.filter((group) => group.some((award) => award.earned)).length} total={groups.length} />
      <fieldset className="nx-goal-choices">
        <legend>Показать</legend>
        {["all", "earned", "favorites"].map((f, i) => (
          <button
            key={f}
            aria-pressed={f === filter}
            onClick={() => setFilter(f)}
          >
            {["Все", "Полученные", "Любимые"][i]}
          </button>
        ))}
      </fieldset>
      <div className="club-award-grid">
        {collectionSeries(shown).map((editions) => {
          const a = editions.find((edition) => edition.earned) ?? editions[0];
          const earned = editions.filter((item) => item.earned).length;
          const art = describeAward(a, awards);
          return (
            <button
              key={a.id}
              className="club-collectible"
              data-state={a.earned ? "earned" : a.current > 0 ? "active" : "locked"}
              onClick={() => select(a.id)}
            >
              <span className={a.earned || a.current > 0 ? "" : "club-locked"}>
                <ClubMedal {...art} />
              </span>
              <b>{art.title}</b>
              <small>{favorites.includes(a.id) ? "В избранном" : a.earned ? (earned > 1 ? `Получено ×${earned}` : "Получено") : a.current > 0 ? "В процессе" : "Закрыто"}</small>
              {!a.earned && <MetricRail progress={a.current} target={a.target} label={art.title} />}
            </button>
          );
        })}
      </div>
      {shown.length === 0 && <p className="sport-event-note">
        {filter === "favorites" ? "Закреплённые награды появятся здесь." : "Здесь появятся полученные награды."}
      </p>}
      {selected && art && (
        <Sheet
          title={art.title}
          open
          onOpenChange={(v) => {
            if (!v) select(undefined);
          }}
        >
          {selectedSeries && selectedSeries.length > 1 && <label>Период
            <select value={selected.id} onChange={(event) => select(event.target.value)}>
              {selectedSeries.map((edition) => <option key={edition.id} value={edition.id}>
                {edition.id.split(":")[1]}{edition.earned ? " · получено" : ""}
              </option>)}
            </select>
          </label>}
          <div className="club-showpiece">
            <ClubMedal {...art} />
          </div>
          <p>
            {selected.quest_title ?? (art.condition + " · " + selected.target)}
          </p>
          <p>
            {selected.earned
              ? "Получено"
              : Math.min(selected.current, selected.target) +
                " из " +
                selected.target}
          </p>
          {selected.earned && (
            <Action
              isDisabled={
                !favorites.includes(selected.id) && favorites.length >= 3
              }
              onPress={() =>
                void onPin(
                  favorites.includes(selected.id)
                    ? favorites.filter((id) => id !== selected.id)
                    : [...favorites, selected.id],
                )
              }
            >
              {favorites.includes(selected.id)
                ? "Убрать из профиля"
                : "Закрепить в профиле"}
            </Action>
          )}
        </Sheet>
      )}
    </section>
  );
}
function awardCondition(award: LiveAward, fallback: string) {
  if (award.quest_title) return award.quest_title;
  const [series] = award.id.split(/[:-]/);
  const target = award.target;
  const plural = new Intl.PluralRules("ru").select(target);
  const form = (one: string, few: string, many: string) => plural === "one" ? one : plural === "few" ? few : many;
  const conditions: Record<string, string> = {
    independent: `За ${target} ${form("решение", "решения", "решений")} с первой попытки без подсказки.`,
    runs: `За ${target} ${form("тренировку", "тренировки", "тренировок")} хотя бы с одним верным ответом.`,
    corrections: `За исправление ошибок прошлых дней в ${target} ${form("задании", "заданиях", "заданиях")}.`,
    xp: `Накоплено ${target} XP.`, level: `Достигнут уровень ${target}.`,
    streak: `Учебных дней подряд — ${target}.`, daily: `Успешных вызовов дня — ${target}.`,
    exam: `Первичных баллов за пробник — ${target}.`, season: `За сезон набрано ${target} XP.`,
  };
  return conditions[series] ?? fallback;
}
export function NewAward({
  award,
  awards,
  close,
  openCollection,
  onSeen,
}: {
  award: LiveAward;
  awards: LiveAward[];
  close: () => void;
  openCollection: () => void;
  onSeen: (id: string) => Promise<void>;
}) {
  const art = describeAward(award, awards);
  useEffect(() => { if (!award.seen_at) void onSeen(award.id); }, [award.id, award.seen_at, onSeen]);
  return (
    <Sheet
      title="Новая награда"
      open
      onOpenChange={(v) => {
        if (!v) close();
      }}
    >
      <div className="club-showpiece club-reveal">
        <ClubMedal {...art} title={art.resultTitle} />
      </div>
      <h2>{art.resultTitle}</h2>
      <p>{awardCondition(award, art.condition)}</p>
      <Action onPress={close}>Готово</Action>
      <button className="nx-inline" onClick={openCollection}>Открыть коллекцию</button>
    </Sheet>
  );
}
