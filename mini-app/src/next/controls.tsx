import { Button, type ButtonProps } from "@heroui/button";
import { ArrowRight } from "lucide-react";
import { lazy, Suspense, useRef } from "react";
import type { SheetProps } from "./Sheet";
const SheetBody = lazy(() => import("./Sheet"));

export function haptic() {
  const feedback = window.Telegram?.WebApp?.HapticFeedback as
    | { selectionChanged?: () => void }
    | undefined;
  try {
    feedback?.selectionChanged?.();
  } catch {
    /* Older Telegram webviews may omit haptics. */
  }
}
export function Action({ children, onPress, ...rest }: ButtonProps) {
  return (
    <Button
      {...rest}
      disableRipple
      className={"nx-action " + (rest.className ?? "")}
      onPress={(e) => {
        haptic();
        onPress?.(e);
      }}
    >
      {children}
    </Button>
  );
}
export function LinkRow({
  title,
  note,
  onClick,
}: {
  title: string;
  note?: string;
  onClick: () => void;
}) {
  return (
    <button className="nx-row" onClick={onClick}>
      <span>
        <b>{title}</b>
        {note && <small>{note}</small>}
      </span>
      <ArrowRight size={19} />
    </button>
  );
}
export function Sheet(props: SheetProps) {
  const mounted = useRef(false);
  if (props.open) mounted.current = true;
  return mounted.current ? (
    <Suspense fallback={null}>
      <SheetBody {...props} />
    </Suspense>
  ) : null;
}
