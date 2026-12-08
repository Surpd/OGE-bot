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
  if (name === "studio" && import.meta.env.MODE === "pilot") return "home";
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
let solverOrigin = "";

export function goScreen(screen: NextScreen) {
  if (screen === "solve" && currentScreen() !== "solve") {
    const origin = currentScreen();
    solverOrigin = origin === "practice"
      ? new URLSearchParams(location.hash.split("?")[1]).get("view") === "training"
        ? "#practice?view=training"
        : "#practice"
      : location.hash || "#home";
  }
  location.hash = screen === "catalog" ? "practice" : screen;
}

export function leaveSolver(fallback: NextScreen) {
  if (solverOrigin) location.hash = solverOrigin;
  else goScreen(fallback);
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
const tabLocations = new Map<string, string>();
function rememberLocation(hash: string) {
  const key = hash.slice(1).split("?")[0] as NextScreen;
  if (
    nextScreens.includes(key) &&
    !["solve", "result", "studio", "catalog"].includes(key)
  )
    tabLocations.set(parentTab(key), hash);
}
export function ClubNav({ screen }: { screen: NextScreen }) {
  const tab = parentTab(screen);
  useLayoutEffect(() => {
    rememberLocation(location.hash);
    const change = (e: HashChangeEvent) => {
      rememberLocation(new URL(e.oldURL).hash);
      rememberLocation(location.hash);
    };
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, [screen]);
  return (
    <Tabbar>
      {tabs.map((item) => (
        <Tabbar.Item
          key={item.screen}
          selected={tab === item.screen}
          text={item.label}
          onClick={() => {
            haptic();
            rememberLocation(location.hash);
            const remembered = tabLocations.get(item.screen);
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
