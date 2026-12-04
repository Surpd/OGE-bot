import { lazy, Suspense, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  concepts,
  names,
  screens,
  titles,
  type Concept,
  type Screen,
} from "./model";
import Gallery from "./Gallery";
import "./lab.css";
const Prototype = lazy(() => import("./Prototype"));
const route = () => window.location.hash.slice(1).split("/");
function App() {
  const [[c, s], setRoute] = useState(route);
  useEffect(() => {
    const onHash = () => {
      setRoute(route());
      window.scrollTo(0, 0);
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);
  const screen = screens.includes(s as Screen) ? (s as Screen) : "home";
  useEffect(() => {
    document.title = concepts.includes(c as Concept)
      ? names[c as Concept] + " · " + titles[screen] + " · bop Math"
      : "bop Math · Сравнение концепций";
  }, [c, screen]);
  return concepts.includes(c as Concept) ? (
    <Suspense fallback={<p role="status">Загрузка…</p>}>
      <Prototype key={c} concept={c as Concept} screen={screen} />
    </Suspense>
  ) : (
    <Gallery initial={screens.slice(0, 6).includes(screen) ? screen : "home"} />
  );
}
createRoot(document.getElementById("root")!).render(<App />);
