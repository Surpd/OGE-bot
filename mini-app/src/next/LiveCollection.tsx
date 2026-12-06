import { useState } from "react";
import { ClubMedal } from "./ClubGallery";
import { Sheet, Action } from "./controls";
import { BopBeat } from "./BopBeat";
import type { LiveAward } from "./api";
import { describeAward } from "./live-award-model";
export function FavoriteShelf({
  awards,
  ids,
}: {
  awards: LiveAward[];
  ids: string[];
}) {
  return (
    <section>
      <h2>Любимые награды</h2>
      {!ids.length ? (
        <p>Полученные награды можно закрепить в коллекции.</p>
      ) : (
        <div className="club-award-grid">
          {awards
            .filter((a) => ids.includes(a.id) && a.earned)
            .map((a) => {
              const art = describeAward(a, awards);
              return (
                <a key={a.id} href="#awards">
                  <ClubMedal {...art} />
                  <small>{art.title}</small>
                </a>
              );
            })}
        </div>
      )}
    </section>
  );
}
export default function LiveCollection({
  awards,
  favorites,
  onPin,
}: {
  awards: LiveAward[];
  favorites: string[];
  onPin: (ids: string[]) => Promise<void>;
}) {
  const [selected, select] = useState<LiveAward>(),
    [filter, setFilter] = useState("all");
  const art = selected && describeAward(selected, awards);
  return (
    <section>
      <header className="nx-pageheading">
        <div>
          <p>
            {awards.filter((a) => a.earned).length} из {awards.length} получено
          </p>
          <h1>Коллекция</h1>
        </div>
      </header>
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
        {awards
          .filter(
            (a) =>
              filter === "all" ||
              (filter === "earned" ? a.earned : favorites.includes(a.id)),
          )
          .map((a) => {
            const art = describeAward(a, awards);
            return (
              <button
                key={a.id}
                className="club-collectible"
                onClick={() => select(a)}
              >
                <span className={a.earned ? "" : "club-locked"}>
                  <ClubMedal {...art} />
                </span>
                <b>{art.title}</b>
                <small>
                  {Math.min(a.target, a.current)} / {a.target}
                </small>
              </button>
            );
          })}
      </div>
      {selected && art && (
        <Sheet
          title={art.title}
          open
          onOpenChange={(v) => {
            if (!v) select(undefined);
          }}
        >
          <div className="club-showpiece">
            <ClubMedal {...art} />
          </div>
          <p>
            {art.condition} · {selected.target}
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
export function NewAward({
  award,
  awards,
  close,
}: {
  award: LiveAward;
  awards: LiveAward[];
  close: () => void;
}) {
  const art = describeAward(award, awards);
  return (
    <Sheet
      title="Новая награда"
      open
      onOpenChange={(v) => {
        if (!v) close();
      }}
    >
      <div className="club-showpiece club-reveal">
        <ClubMedal {...art} />
      </div>
      <h2>{art.title}</h2>
      <BopBeat event="award" />
      <Action onPress={close}>В коллекцию</Action>
    </Sheet>
  );
}
