import { useEffect, useState } from "react";

const lastVisitKey = "bop.next.lastVisit";

// A return greeting needs an actual break, not just a previous result.
export function useReturning(recordVisit: boolean) {
  const [returning] = useState(() => {
    try {
      const previous = Number(localStorage.getItem(lastVisitKey));
      return previous > 0 && Date.now() - previous >= 86_400_000;
    } catch {
      return false;
    }
  });
  useEffect(() => {
    if (!recordVisit) return;
    try {
      localStorage.setItem(lastVisitKey, String(Date.now()));
    } catch {
      // Storage is optional in private WebViews.
    }
  }, [recordVisit]);
  return returning;
}
