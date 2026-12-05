// Registry components accept utility class strings. Product styles are scoped by data-slot.
export function cn(...values: unknown[]) {
  return values.filter((v) => typeof v === "string").join(" ");
}
