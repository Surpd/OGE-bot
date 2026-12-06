import { useLayoutEffect, useRef, useState } from "react";
import { ProductIcon, type ProductIconName } from "./icons";
import { Tabbar } from "./vendor/Tabbar";
import { nextScreens, type NextScreen } from "./model";
import { haptic } from "./controls";

const tabs: { screen: NextScreen; label: string; icon: ProductIconName }[] = [
  { screen: "home", label: "Главная", icon: "home" },
  { screen: "practice", label: "Практика", icon: "practice" },
  { screen: "league", label: "Арена", icon: "arena" },
  { screen: "profile", label: "Профиль", icon: "profile" },
];
export function currentScreen(): NextScreen {
  const name = location.hash.slice(1).split("?")[0];
  if (name === "catalog") return "practice";
  return nextScreens.includes(name as NextScreen)
    ? (name as NextScreen)
    : "home";
}
export function parentTab(screen: NextScreen) {
  if (["daily", "challenges", "season"].includes(screen)) return "league";
  if (["awards", "progress", "studio", "settings"].includes(screen))
    return "profile";
  if (["exam", "solve", "result", "catalog"].includes(screen))
    return "practice";
  return screen;
}
export function goScreen(screen: NextScreen) {
  location.hash = screen === "catalog" ? "practice" : screen;
}
export function useNavigation() {
  const [screen, setScreen] = useState(currentScreen);
  const old = useRef(screen);
  const positions = useRef(new Map<NextScreen, number>());
  useLayoutEffect(() => {
    const change = () => {
      const next = currentScreen();
      if (old.current === next) return;
      positions.current.set(old.current, window.scrollY);
      old.current = next;
      setScreen(next);
    };
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, []);
  useLayoutEffect(() => {
    if (screen === "practice") return;
    window.scrollTo(0, positions.current.get(screen) ?? 0);
  }, [screen]);
  return screen;
}
export function ClubNav({ screen }: { screen: NextScreen }) {
  const last = useRef(new Map<string, string>());
  const tab = parentTab(screen);
  useLayoutEffect(() => {
    const remember = () => {
      if (parentTab(currentScreen()) === tab)
        last.current.set(tab, location.hash);
    };
    remember();
    addEventListener("hashchange", remember);
    return () => removeEventListener("hashchange", remember);
  }, [tab, screen]);
  return (
    <Tabbar>
      {tabs.map((item) => (
        <Tabbar.Item
          key={item.screen}
          selected={tab === item.screen}
          text={item.label}
          onClick={() => {
            haptic();
            const remembered = last.current.get(item.screen);
            location.hash =
              tab !== item.screen &&
              remembered &&
              parentTabForHash(remembered) === item.screen
                ? remembered
                : item.screen;
          }}
        >
          <ProductIcon
            name={item.icon}
            size={32}
            active={tab === item.screen}
          />
        </Tabbar.Item>
      ))}
    </Tabbar>
  );
}
function parentTabForHash(hash: string) {
  return parentTab(hash.slice(1).split("?")[0] as NextScreen);
}
