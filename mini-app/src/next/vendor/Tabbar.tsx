// Adapted from TelegramUI Tabbar and TabbarItem (MIT). See next-docs/COMPONENTS.md.
import type { ButtonHTMLAttributes, ReactNode } from "react";
interface ItemProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  selected: boolean;
  text: string;
  children: ReactNode;
}
function TabbarItem({ selected, text, children, ...rest }: ItemProps) {
  return (
    <button
      type="button"
      className="nx-tab"
      aria-current={selected ? "page" : undefined}
      {...rest}
    >
      <span className="nx-tab-icon">{children}</span>
      <span>{text}</span>
    </button>
  );
}
export function Tabbar({
  children,
  label = "Основная навигация",
}: {
  children: ReactNode;
  label?: string;
}) {
  return (
    <nav className="nx-tabbar" aria-label={label}>
      <div>{children}</div>
    </nav>
  );
}
Tabbar.Item = TabbarItem;
