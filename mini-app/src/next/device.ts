import { useEffect, useState } from "react";
export type DevicePrefs = {
  theme: "light" | "dark" | "system";
  sound: boolean;
  haptics: boolean;
  count: number;
};
const defaults: DevicePrefs = {
  theme: "system",
  sound: false,
  haptics: true,
  count: 3,
};
const key = "bop.club.device.v1";
export function readDevice(): DevicePrefs {
  try {
    const raw = JSON.parse(
      localStorage.getItem(key) ?? "{}",
    ) as Partial<DevicePrefs>;
    return {
      theme:
        raw.theme === "dark" || raw.theme === "light" ? raw.theme : "system",
      sound: raw.sound === true,
      haptics: raw.haptics !== false,
      count: [1, 3, 5, 10].includes(raw.count ?? 0) ? raw.count! : 3,
    };
  } catch {
    return defaults;
  }
}
export function applyDeviceTheme(theme: DevicePrefs["theme"]) {
  document.documentElement.dataset.theme =
    theme === "system"
      ? matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light"
      : theme;
}
export function useDevice() {
  const [prefs, set] = useState(readDevice);
  useEffect(() => {
    const media = matchMedia("(prefers-color-scheme: dark)");
    const apply = () => applyDeviceTheme(prefs.theme);
    apply();
    media.addEventListener("change", apply);
    return () => media.removeEventListener("change", apply);
  }, [prefs.theme]);
  const change = (patch: Partial<DevicePrefs>) => {
    const next = { ...prefs, ...patch };
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      /* Settings remain available in memory. */
    }
    set(next);
  };
  return { prefs, change };
}
let audio: AudioContext | undefined;
let accountHaptics: boolean | undefined;
export function setAccountHaptics(value: boolean | undefined) {
  accountHaptics = value;
}
export function allowsHaptics() {
  return accountHaptics ?? readDevice().haptics;
}
export function tapFeedback() {
  const prefs = readDevice();
  if (accountHaptics ?? prefs.haptics)
    try {
      window.Telegram?.WebApp?.HapticFeedback?.selectionChanged?.();
    } catch {
      /* unsupported host */
    }
  if (prefs.sound)
    try {
      audio ??= new AudioContext();
      void audio.resume().catch(() => {});
      const note = audio.createOscillator(),
        gain = audio.createGain(),
        now = audio.currentTime;
      note.frequency.value = 560;
      gain.gain.setValueAtTime(0.035, now);
      gain.gain.exponentialRampToValueAtTime(0.001, now + 0.045);
      note.connect(gain);
      gain.connect(audio.destination);
      note.start(now);
      note.stop(now + 0.05);
    } catch {
      /* WebView without audio support */
    }
}
