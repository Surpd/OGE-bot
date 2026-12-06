import { ProductIcon } from "./icons";

const dayPlural = new Intl.PluralRules("ru-RU");
const dayForms: Record<string, string> = { one: "день", few: "дня" };

export function StreakBadge({ days }: { days?: number }) {
  if (days === undefined) return null;
  return (
    <span className="hybrid-streak" data-state={days >= 7 ? "milestone" : days ? "active" : "empty"}>
      <ProductIcon name="streak" size={27} />
      <strong>{days}</strong>
      <small>{dayForms[dayPlural.select(days)] ?? "дней"}</small>
    </span>
  );
}
