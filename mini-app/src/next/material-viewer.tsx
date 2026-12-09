import { useEffect, useRef, useState } from "react";
import type { KeyboardEvent, PointerEvent, ReactNode, WheelEvent } from "react";
import { Dialog } from "@base-ui/react/dialog";

type Point = { x: number; y: number };
type View = Point & { scale: number };

const initial: View = { x: 0, y: 0, scale: 1 };
const midpoint = (a: Point, b: Point) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 });
const distance = (a: Point, b: Point) => Math.hypot(a.x - b.x, a.y - b.y);

function ZoomStage({ children, label }: { children: ReactNode; label: string }) {
  const [view, setView] = useState(initial);
  const stage = useRef<HTMLDivElement>(null);
  const content = useRef<HTMLDivElement>(null);
  const pointers = useRef(new Map<number, Point>());

  useEffect(() => {
    const element = stage.current;
    function preventPageZoom(event: globalThis.WheelEvent) {
      if (event.ctrlKey || event.metaKey) event.preventDefault();
    }
    element?.addEventListener("wheel", preventPageZoom, { passive: false });
    return () => element?.removeEventListener("wheel", preventPageZoom);
  }, []);

  function update(transform: (previous: View) => View) {
    setView((previous) => {
      const proposed = transform(previous);
      const frame = stage.current;
      const item = content.current;
      if (!frame || !item) return proposed;
      const maxX = Math.max(0, (item.offsetWidth * proposed.scale - frame.clientWidth) / 2);
      const maxY = Math.max(0, (item.offsetHeight * proposed.scale - frame.clientHeight) / 2);
      return {
        scale: proposed.scale,
        x: Math.max(-maxX, Math.min(maxX, proposed.x)),
        y: Math.max(-maxY, Math.min(maxY, proposed.y)),
      };
    });
  }

  function zoom(factor: number, anchor?: Point, destination = anchor) {
    const rect = stage.current?.getBoundingClientRect();
    const center = rect ? { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 } : { x: 0, y: 0 };
    const from = anchor ?? center;
    const to = destination ?? center;
    update((previous) => {
      const scale = Math.max(1, Math.min(8, previous.scale * factor));
      const ratio = scale / previous.scale;
      return {
        scale,
        x: to.x - center.x - (from.x - center.x - previous.x) * ratio,
        y: to.y - center.y - (from.y - center.y - previous.y) * ratio,
      };
    });
  }

  function pan(x: number, y: number) {
    update((previous) => ({ ...previous, x: previous.x + x, y: previous.y + y }));
  }

  function move(event: PointerEvent<HTMLDivElement>) {
    const contacts = pointers.current;
    const previous = contacts.get(event.pointerId);
    if (!previous) return;
    const point = { x: event.clientX, y: event.clientY };
    const other = [...contacts].find(([id]) => id !== event.pointerId)?.[1];
    contacts.set(event.pointerId, point);
    if (other) {
      zoom(distance(other, point) / Math.max(distance(other, previous), 1), midpoint(other, previous), midpoint(other, point));
    } else {
      pan(point.x - previous.x, point.y - previous.y);
    }
  }

  function key(event: KeyboardEvent<HTMLDivElement>) {
    const offsets: Record<string, Point> = {
      ArrowLeft: { x: 48, y: 0 },
      ArrowRight: { x: -48, y: 0 },
      ArrowUp: { x: 0, y: 48 },
      ArrowDown: { x: 0, y: -48 },
    };
    const offset = offsets[event.key];
    if (offset) pan(offset.x, offset.y);
    else if (event.key === "+" || event.key === "=") zoom(1.5);
    else if (event.key === "-") zoom(1 / 1.5);
    else if (event.key === "0") setView(initial);
    else return;
    event.preventDefault();
  }

  function wheel(event: WheelEvent<HTMLDivElement>) {
    if (event.ctrlKey || event.metaKey) {
      zoom(Math.exp(-event.deltaY * 0.008), { x: event.clientX, y: event.clientY });
    } else if (view.scale > 1) {
      pan(-event.deltaX, -event.deltaY);
    }
  }

  return (
    <>
      <div
        className="ln-viewer-stage"
        data-zoomed={view.scale > 1 || undefined}
        ref={stage}
        tabIndex={0}
        role="region"
        aria-label={label + ". Плюс и минус меняют масштаб, стрелки перемещают материал."}
        onKeyDown={key}
        onWheel={wheel}
        onPointerDown={(event) => {
          if (event.button !== 0 || pointers.current.size >= 2) return;
          pointers.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
          event.currentTarget.setPointerCapture(event.pointerId);
        }}
        onPointerMove={move}
        onLostPointerCapture={(event) => pointers.current.delete(event.pointerId)}
        onPointerUp={(event) => pointers.current.delete(event.pointerId)}
        onPointerCancel={(event) => pointers.current.delete(event.pointerId)}
      >
        <div
          className="ln-viewer-content"
          ref={content}
          style={{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.scale})` }}
        >
          {children}
        </div>
      </div>
      <div className="ln-viewer-controls" role="group" aria-label="Масштаб">
        <button type="button" aria-label="Уменьшить" disabled={view.scale <= 1} onClick={() => zoom(1 / 1.5)}>−</button>
        <button type="button" aria-label="Сбросить масштаб" onClick={() => setView(initial)}>
          {Math.round(view.scale * 100)}%
        </button>
        <button type="button" aria-label="Увеличить" disabled={view.scale >= 8} onClick={() => zoom(1.5)}>+</button>
      </div>
    </>
  );
}

export function MaterialPreview({
  label,
  children,
  enlarged,
  triggerText = "На весь экран",
}: {
  label: string;
  children?: ReactNode;
  enlarged?: ReactNode;
  triggerText?: string;
}) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return (
    <Dialog.Root open={open} onOpenChange={setOpen}>
      <div className={children ? "ln-material-preview" : "ln-material-trigger-only"}>
        {children}
        <Dialog.Trigger className="ln-material-expand" ref={trigger}>
          <span aria-hidden="true">⤢</span> <span>{triggerText}</span>
          <span className="ln-visually-hidden"> · {label}</span>
        </Dialog.Trigger>
      </div>
      <Dialog.Portal>
        <Dialog.Popup className="ln-viewer" finalFocus={trigger}>
          <header className="ln-viewer-bar">
            <Dialog.Title>{label}</Dialog.Title>
            <Dialog.Close className="ln-viewer-close" aria-label="Закрыть просмотр">×</Dialog.Close>
          </header>
          {open && <ZoomStage label={label}>{enlarged ?? children}</ZoomStage>}
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

type ImageLoad =
  | { key: string; url: string }
  | { key: string; error: true };

export type MaterialLoader = (url: string, signal: AbortSignal) => Promise<Blob>;

export function MaterialImage({
  src,
  label,
  load,
  inline = false,
  previewAction,
}: {
  src: string | undefined;
  label: string;
  load?: MaterialLoader;
  inline?: boolean;
  previewAction?: string;
}) {
  const [loaded, setLoaded] = useState<ImageLoad>();
  const [visibleSource, setVisibleSource] = useState<string>();
  const [failedSource, setFailedSource] = useState<string>();
  const [retry, setRetry] = useState(0);
  const key = `${src}:${retry}`;
  useEffect(() => {
    if (!src || !load) return;
    const controller = new AbortController();
    let local: string | undefined;
    load(src, controller.signal).then((blob) => {
      if (controller.signal.aborted) return;
      local = URL.createObjectURL(blob);
      setLoaded({ key, url: local });
    }, () => {
      if (!controller.signal.aborted) setLoaded({ key, error: true });
    });
    return () => {
      controller.abort();
      if (local) URL.revokeObjectURL(local);
    };
  }, [src, load, key]);

  const result = loaded?.key === key ? loaded : undefined;
  const url = load ? (result && "url" in result ? result.url : undefined) : src;
  if (!src || (result && "error" in result) || (url && failedSource === url)) {
    return (
      <div className="ln-material-status" role="status">
        Не удалось загрузить материал.
        {load && <button type="button" onClick={() => setRetry((count) => count + 1)}>Повторить</button>}
      </div>
    );
  }
  if (!url) return <p className="ln-material-status" role="status">Загружаем материал…</p>;
  const image = <img src={url} alt={label} draggable={false} onError={() => setFailedSource(url)} onLoad={() => setVisibleSource(url)} />;
  return (
    <>
      {visibleSource !== url && !previewAction && <p className="ln-material-status" role="status">Загружаем материал…</p>}
      {previewAction
        ? <MaterialPreview label={label} enlarged={image} triggerText={previewAction} />
        : inline ? image : <MaterialPreview label={label}>{image}</MaterialPreview>}
    </>
  );
}
