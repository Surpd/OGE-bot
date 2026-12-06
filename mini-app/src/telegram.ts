interface BackButton {
  show(): void;
  hide(): void;
  onClick(cb: () => void): void;
  offClick(cb: () => void): void;
}
interface WebApp {
  initData?: string;
  ready?(): void;
  expand?(): void;
  BackButton?: BackButton;
  HapticFeedback?: { selectionChanged?(): void; notificationOccurred(type: "success"): void };
}
declare global {
  interface Window {
    Telegram?: { WebApp?: WebApp };
  }
}
export const telegram = {
  ready() {
    window.Telegram?.WebApp?.ready?.();
    window.Telegram?.WebApp?.expand?.();
  },
  back(visible: boolean, handler: () => void) {
    const button = window.Telegram?.WebApp?.BackButton;
    if (!button) return () => {};
    if (visible) {
      button.show();
      button.onClick(handler);
    } else button.hide();
    return () => {
      button.offClick(handler);
      button.hide();
    };
  },
  success() {
    window.Telegram?.WebApp?.HapticFeedback?.notificationOccurred("success");
  },
};
