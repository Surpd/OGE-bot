import { useEffect, useMemo, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Check, X } from "./icons";
import { BopBeat } from "./BopBeat";
import { Dialog } from "@base-ui/react/dialog";
import useEmblaCarousel from "embla-carousel-react";
import { motion, useReducedMotion } from "motion/react";
import type { AwardProgress, Rarity } from "../rewards";
import { AwardArt as IndividualAwardArt } from "./awardArt";
import { Confetti, type ConfettiRef } from "./vendor/Confetti";
import "./awards.css";
import { CollectionScore } from "./ProfilePresentation";
export { AwardArt } from "./awardArt";

type Collection = "all" | "practice" | "topics" | "daily" | "season" | "secret";

const rarityLabel: Record<Rarity, string> = {
  common: "Обычная",
  rare: "Редкая",
  epic: "Эпическая",
  legendary: "Легендарная",
  secret: "Секретная",
};
const collections: { id: Collection; title: string; caption: string }[] = [
  { id: "all", title: "Все", caption: "Полная коллекция" },
  { id: "practice", title: "Практика", caption: "Ритм и точность" },
  { id: "topics", title: "Темы ОГЭ", caption: "19 направлений" },
  { id: "daily", title: "Вызовы", caption: "День за днём" },
  { id: "season", title: "Сезоны", caption: "Большие дистанции" },
  { id: "secret", title: "Секреты", caption: "Открытые тайны" },
];
const rarityFilters: (Rarity | "any")[] = [
  "any",
  "common",
  "rare",
  "epic",
  "legendary",
  "secret",
];
const labelRarity = (rarity: Rarity | "any") =>
  rarity === "any" ? "Все уровни" : rarityLabel[rarity];
const metricSeries = [
  { key: "runs", targets: [1, 5, 15, 30, 75] },
  { key: "independent", targets: [1, 5, 15, 30, 50] },
  { key: "perfect", targets: [1, 3, 10, 20, 40] },
  { key: "xp", targets: [50, 200, 500, 1000, 2500] },
  { key: "streak", targets: [2, 3, 7, 14, 30] },
  { key: "daily", targets: [1, 3, 7, 15, 30] },
  { key: "dailyPerfect", targets: [1, 3, 7, 15, 30] },
  { key: "season", targets: [1, 3, 7, 15, 30] },
  { key: "breadth", targets: [3, 6, 10, 15, 19] },
] as const;
const metricOrder = metricSeries.map((series) => series.key);
function awardRank(award: AwardProgress) {
  const metric = award.id.slice(0, award.id.lastIndexOf("-"));
  const series = metricSeries.find((item) => item.key === metric);
  if (series)
    return series.targets.findIndex(
      (target) => Number(target) === award.target,
    );
  if (award.id.startsWith("topicSpaced")) return 3;
  if (award.id.startsWith("topic")) return award.target - 1;
  return Number(award.id.match(/^cup(\d+)/)?.[1] ?? 0);
}
function awardFamily(award: AwardProgress) {
  const metric = award.id.slice(0, award.id.lastIndexOf("-"));
  if (metricSeries.some((item) => item.key === metric)) return metric;
  const topic = award.id.match(/^topic(?:Spaced)?(\d+)/);
  if (topic) return "topic-" + Number(topic[1]);
  const cup = award.id.match(/^cup(\d+)/);
  if (cup) return "cup-set-" + ((Number(cup[1]) - 1) % 4);
  return "secrets";
}
function mixedAwardOrder(awards: AwardProgress[]) {
  const groups = new Map<string, AwardProgress[]>();
  for (const award of awards) {
    const key = awardFamily(award);
    const list = groups.get(key) ?? [];
    list.push(award);
    groups.set(key, list);
  }
  for (const list of groups.values())
    list.sort((a, b) => awardRank(a) - awardRank(b));
  const keys = [
    ...metricOrder,
    ...Array.from({ length: 19 }, (_, i) => "topic-" + (i + 1)),
    ...Array.from({ length: 4 }, (_, i) => "cup-set-" + i),
    "secrets",
  ].filter((key) => groups.has(key));
  const result: AwardProgress[] = [];
  for (let rank = 0; result.length < awards.length; rank++) {
    for (const key of keys) {
      const award = groups.get(key)?.[rank];
      if (award) result.push(award);
    }
  }
  return result;
}
function safeTitle(award: AwardProgress) {
  return award.rarity === "secret" && !award.earned
    ? "Закрытая награда"
    : award.title;
}
function safeDescription(award: AwardProgress) {
  return award.rarity === "secret" && !award.earned
    ? "Особое достижение откроется после выполнения скрытого условия."
    : award.description;
}
export function AwardReveal({
  award,
  onClose,
  motionEnabled = true,
}: {
  award: AwardProgress;
  onClose: () => void;
  motionEnabled?: boolean;
}) {
  const reduced = useReducedMotion();
  const closeButton = useRef<HTMLButtonElement>(null);
  const confettiRef = useRef<ConfettiRef>(null);
  const animate = motionEnabled && !reduced;
  useEffect(() => {
    if (!animate) return;
    const timer = window.setTimeout(() => {
      void confettiRef.current?.fire({
        particleCount: 64,
        spread: 68,
        startVelocity: 34,
        origin: { x: 0.5, y: 0.58 },
        colors: ["#ff6d13", "#e4b553", "#8c5c37", "#fff1d2"],
        disableForReducedMotion: true,
      });
    }, 140);
    return () => window.clearTimeout(timer);
  }, [animate]);
  return (
    <Dialog.Root
      open
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <Dialog.Portal>
        <Dialog.Backdrop className="nx-aw-overlay" />
        <Dialog.Popup
          className="nx-aw-dialog"
          initialFocus={closeButton}
          aria-labelledby="nx-aw-reveal-title"
          aria-describedby={undefined}
        >
          <Confetti
            ref={confettiRef}
            className="nx-aw-confetti"
            manualstart
            disabled={!animate}
            options={{ zIndex: 1002, disableForReducedMotion: true }}
          />
          <motion.section
            className="nx-aw-reveal"
            initial={animate ? { opacity: 0, scale: 0.88, y: 20 } : false}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={animate ? { opacity: 0, scale: 0.94, y: 12 } : undefined}
            transition={{ type: "spring", stiffness: 280, damping: 22 }}
          >
            <button
              ref={closeButton}
              className="nx-aw-close"
              onClick={onClose}
              aria-label="Закрыть"
            >
              <X size={20} aria-hidden="true" />
            </button>
            <div className="nx-aw-reveal-art">
              <div className="nx-aw-bop">
                <BopBeat event={/^topicSpaced\d+-3$/.test(award.id) ? "mastery" : "award"} />
              </div>
              <motion.div
                initial={animate ? { rotate: -14, scale: 0.72 } : false}
                animate={{ rotate: 0, scale: 1 }}
                transition={{
                  type: "spring",
                  delay: 0.08,
                  stiffness: 190,
                  damping: 15,
                }}
              >
                <IndividualAwardArt award={award} />
              </motion.div>
            </div>
            <p className="nx-aw-eyebrow">
              Новая награда · {rarityLabel[award.rarity]}
            </p>
            <Dialog.Title id="nx-aw-reveal-title">{award.title}</Dialog.Title>
            <p className="nx-aw-reveal-copy">{award.description}</p>
            <button className="nx-aw-primary" onClick={onClose}>
              Забрать
            </button>
          </motion.section>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}
export function Awards({
  awards,
  favorites,
  onFavorites,
}: {
  awards: AwardProgress[];
  favorites: string[];
  onFavorites: (ids: string[]) => void;
}) {
  const [collection, setCollection] = useState<Collection>("all");
  const [rarity, setRarity] = useState<Rarity | "any">("any");
  const awardOpener = useRef<HTMLButtonElement | null>(null);
  const [selected, setSelected] = useState<AwardProgress | null>(null);
  const [showFavorites, setShowFavorites] = useState(false);
  const [emblaRef, emblaApi] = useEmblaCarousel({
    align: "start",
    containScroll: "trimSnaps",
    dragFree: true,
  });
  const reduced = useReducedMotion();
  const earned = awards.filter((a) => a.earned);
  const ordered = useMemo(() => mixedAwardOrder(awards), [awards]);
  const shown = useMemo(
    () =>
      ordered.filter((a) => {
        if (collection !== "all" && a.category !== collection) return false;
        if (rarity !== "any" && a.rarity !== rarity) return false;
        if (showFavorites && (!a.earned || !favorites.includes(a.id)))
          return false;
        return true;
      }),
    [ordered, collection, rarity, showFavorites, favorites],
  );
  const [scroll, setScroll] = useState({ back: false, next: false });
  useEffect(() => {
    if (!emblaApi) return;
    const update = () =>
      setScroll({
        back: emblaApi.canScrollPrev(),
        next: emblaApi.canScrollNext(),
      });
    update();
    emblaApi.on("select", update).on("reInit", update);
    return () => {
      emblaApi.off("select", update).off("reInit", update);
    };
  }, [emblaApi]);
  const toggleFavorite = (award: AwardProgress) => {
    if (!award.earned) return;
    if (favorites.includes(award.id))
      onFavorites(favorites.filter((id) => id !== award.id));
    else if (favorites.length < 3) onFavorites([...favorites, award.id]);
  };
  const totalKnown = awards.length;
  return (
    <section className="nx-aw sport-collection" aria-labelledby="nx-aw-title">
      <header className="nx-aw-header">
        <div>
          <h1 id="nx-aw-title">Награды</h1>
        </div>
      </header>
      <CollectionScore earned={earned.length} total={totalKnown} />
      <section
        className="nx-aw-collections"
        aria-labelledby="nx-aw-collections-title"
      >
        <div className="nx-aw-section-heading">
          <div>
            <h2 id="nx-aw-collections-title" className="nx-aw-sr-only">
              Категории наград
            </h2>
          </div>
          <div className="nx-aw-arrows">
            <button
              onClick={() => emblaApi?.scrollPrev()}
              aria-label="Предыдущие коллекции"
              disabled={!scroll.back}
            >
              <ArrowLeft size={17} aria-hidden="true" />
            </button>
            <button
              onClick={() => emblaApi?.scrollNext()}
              aria-label="Следующие коллекции"
              disabled={!scroll.next}
            >
              <ArrowRight size={17} aria-hidden="true" />
            </button>
          </div>
        </div>
        <div className="nx-aw-collection-viewport" ref={emblaRef}>
          <div className="nx-aw-collection-track">
            {collections.map((item) => {
              const count =
                item.id === "all"
                  ? awards.length
                  : awards.filter((a) => a.category === item.id).length;
              const current = collection === item.id;
              return (
                <button
                  key={item.id}
                  className={`nx-aw-collection ${current ? "is-current" : ""}`}
                  aria-label={`${item.title}, ${count} наград`}
                  onClick={() => {
                    setCollection(item.id);
                    setShowFavorites(false);
                  }}
                  aria-pressed={current}
                >
                  <span className="nx-aw-collection-copy">
                    <strong>{item.title}</strong>
                  </span>
                  <span className="nx-aw-collection-count">{count}</span>
                </button>
              );
            })}
          </div>
        </div>
      </section>
      <section className="nx-aw-shelf" aria-labelledby="nx-aw-shelf-title">
        <h2 id="nx-aw-shelf-title" className="nx-aw-sr-only">
          Награды в коллекции
        </h2>
        <div className="nx-aw-filters">
          <select
            aria-label="Редкость награды"
            value={rarity}
            onChange={(e) => setRarity(e.target.value as Rarity | "any")}
          >
            {rarityFilters.map((r) => (
              <option key={r} value={r}>
                {r === "any" ? "Любая редкость" : labelRarity(r)}
              </option>
            ))}
          </select>
          <button
            className="nx-aw-fav-filter"
            aria-pressed={showFavorites}
            onClick={() => setShowFavorites(!showFavorites)}
          >
            Избранное · {favorites.length}/3
          </button>
        </div>
        {shown.length ? (
          <div className="nx-aw-grid">
            {shown.map((award, i) => (
              <motion.button
                key={award.id}
                className={`nx-aw-card ${award.earned ? "is-earned" : "is-locked"} ${award.rarity}`}
                onClick={(event) => {
                  awardOpener.current = event.currentTarget;
                  setSelected(award);
                }}
                initial={reduced ? false : { opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{
                  duration: 0.22,
                  delay: reduced ? 0 : Math.min(i * 0.025, 0.24),
                }}
                aria-label={`${safeTitle(award)}, ${award.earned ? "получена" : award.rarity === "secret" ? "скрытая награда" : `прогресс ${award.current} из ${award.target}`}`}
              >
                <span className="nx-aw-card-top">
                  <span className="nx-aw-rarity-dot" />
                  {award.rarity === "secret" && !award.earned
                    ? "Скрытый слот"
                    : rarityLabel[award.rarity]}
                  {award.earned && (
                    <span className="nx-aw-earned-mark" aria-label="Получена">
                      <Check size={13} aria-hidden="true" />
                    </span>
                  )}
                </span>
                <span className="nx-aw-card-art">
                  <IndividualAwardArt award={award} />
                </span>
                <strong className="nx-aw-card-title">{safeTitle(award)}</strong>
                {!award.earned && award.rarity !== "secret" && (
                  <span className="nx-aw-card-desc">
                    {Math.min(award.current, award.target)} / {award.target}
                  </span>
                )}
                {!award.earned && award.rarity !== "secret" && (
                  <span className="nx-aw-card-meter">
                    <i
                      style={{
                        width: `${Math.min(100, (award.current / Math.max(1, award.target)) * 100)}%`,
                      }}
                    />
                  </span>
                )}
              </motion.button>
            ))}
          </div>
        ) : (
          <div className="nx-aw-empty">
            <span>✳</span>
            <strong>
              {showFavorites ? "Здесь будут твои ориентиры" : "Пока пусто"}
            </strong>
            <p>
              {showFavorites
                ? "Отмечай сердцем полученные награды — не больше трёх."
                : "Попробуй другой уровень редкости."}
            </p>
          </div>
        )}
      </section>
      <p className="nx-aw-secret-note">
        Скрытые условия остаются неизвестными, пока награда не получена.
      </p>
      <Dialog.Root
        open={!!selected}
        onOpenChange={(open) => {
          if (!open) setSelected(null);
        }}
      >
        <Dialog.Portal>
          <Dialog.Backdrop className="nx-aw-overlay" />
          <Dialog.Popup
            finalFocus={awardOpener}
            className="nx-aw-dialog"
            aria-describedby={undefined}
          >
            {selected && (
              <section className="nx-aw-detail">
                <button
                  className="nx-aw-close"
                  onClick={() => setSelected(null)}
                  aria-label="Закрыть"
                >
                  <X size={20} aria-hidden="true" />
                </button>
                <div className="nx-aw-detail-art">
                  <IndividualAwardArt award={selected} />
                </div>
                <p className="nx-aw-eyebrow">
                  {rarityLabel[selected.rarity]} ·{" "}
                  {selected.earned ? "ПОЛУЧЕНО" : "В ПУТИ"}
                </p>
                <Dialog.Title>{safeTitle(selected)}</Dialog.Title>
                {selected.rarity !== "secret" &&
                  !selected.id.startsWith("cup") && (
                    <strong className="nx-aw-tier">
                      Ступень{" "}
                      {selected.id.startsWith("topicSpaced")
                        ? 4
                        : awardRank(selected) + 1}{" "}
                      из {selected.id.startsWith("topic") ? 4 : 5}
                    </strong>
                  )}
                <p className="nx-aw-detail-copy">{safeDescription(selected)}</p>
                {!selected.earned && selected.rarity !== "secret" && (
                  <div className="nx-aw-detail-progress">
                    <span>
                      {selected.current} из {selected.target}
                    </span>
                    <div className="nx-aw-track">
                      <span
                        style={{
                          width: `${Math.min(100, (selected.current / Math.max(1, selected.target)) * 100)}%`,
                        }}
                      />
                    </div>
                  </div>
                )}
                {selected.earned && (
                  <button
                    className={`nx-aw-primary nx-aw-favorite-action ${favorites.includes(selected.id) ? "is-favorited" : ""}`}
                    disabled={
                      !favorites.includes(selected.id) && favorites.length >= 3
                    }
                    onClick={() => toggleFavorite(selected)}
                  >
                    {favorites.includes(selected.id)
                      ? "♥ В избранном"
                      : favorites.length >= 3
                        ? "Лимит избранного · 3"
                        : "♡ Добавить в избранное"}
                  </button>
                )}
              </section>
            )}
          </Dialog.Popup>
        </Dialog.Portal>
      </Dialog.Root>
    </section>
  );
}
