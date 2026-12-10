import type { LivePractice } from "./practice-model";
import type { LiveProgressData } from "./live-progress-model";
import type { ServerSolveSession } from "./server-solve";
const hosted = import.meta.env.MODE === "pilot";
export const companionEntry = hosted && document.documentElement.dataset.miniApp === "companion";
export const apiRoot = companionEntry ? "/api/mini-app/pilot/v1" : "/api/mini-app/v1";
export type Meter = { progress: number; target: number };
export type LiveAward = {
  quest_title?: string;
  id: string;
  current: number;
  target: number;
  earned: boolean;
  seen_at?: string | null;
  origin?: "session" | "event" | "restored" | "bot" | "legacy" | null;
  earned_at?: string | null;
};
export interface Bootstrap {
  personal_plan?: {
    family_id: string;
    number: number;
    title: string;
    reason: string;
  }[];
  awards: LiveAward[];
  preferences: {
    alias: string;
    avatar: string;
    motion: boolean;
    haptics?: boolean;
    favorites: string[];
  };
  catalog: LivePractice["catalog"];
  progress: LiveProgressData;
  arena: {
    day: string;
    xp: number;
    level?: Meter & { number: number; remaining: number };
    streak: number;
    daily_goal: Meter;
    daily_challenges: (Meter & { id?: string; title?: string })[];
    weekly_challenges: (Meter & { id?: string; title?: string })[];
    daily_challenge: { played: boolean; correct: boolean | number | null };
    league: {
      opted_in: boolean;
      participants: number;
      rank: number | null;
      xp: number;
      ends_on: string;
      tier?: "bronze" | "silver" | "gold" | "diamond";
      tier_index?: number;
      last_result?: {
        week: string; rank: number | null; xp: number; participants: number;
        tier: "bronze" | "silver" | "gold" | "diamond";
        next_tier: "bronze" | "silver" | "gold" | "diamond";
      } | null;
      promotion_boundary?: number | null;
      promotion_target_xp?: number | null;
      xp_to_promotion?: number | null;
      minimum_participants?: number;
      legacy_participation?: boolean;
      entries: { name: string; xp: number; rank: number; is_you: boolean }[];
    };
    season: Meter & { steps?: { target: number; award_id: string }[]; id: string; starts_on?: string; ends_on: string };
    territories: {
      id: string;
      confirmed: number;
      target: number;
      earned: boolean;
    }[];
  };
  active_session: ServerSolveSession | null;
  capabilities: { written: boolean; exam_max: number };
}
const apiOrigin = hosted ? import.meta.env.VITE_PILOT_API_ORIGIN : location.origin;

const launchParams = new URLSearchParams(location.hash.slice(1));
let telegramData =
  window.Telegram?.WebApp?.initData || launchParams.get("tgWebAppData") || "";
const host = location.hostname;
const loopback = ["127.0.0.1", "localhost", "[::1]"].includes(host);
let localKey = "";
export const liveMode =
  !!telegramData ||
  launchParams.has("tgWebAppVersion") ||
  new URLSearchParams(location.search).get("mode") === "server";
export const supportsLocal = import.meta.env.MODE !== "pilot" && loopback && !telegramData;
export function setLocalKey(value: string) {
  if (supportsLocal) localKey = value;
}
export async function initializeHost() {
  const resumeTelegram =
    new URLSearchParams(location.search).get("host") === "telegram";
  if (!launchParams.has("tgWebAppVersion") && !telegramData && !resumeTelegram)
    return;
  if (!window.Telegram?.WebApp) {
    await new Promise<void>((resolve) => {
      const script = document.createElement("script");
      script.src = "https://telegram.org/js/telegram-web-app.js";
      const timer = setTimeout(resolve, 3000);
      script.onload = script.onerror = () => {
        clearTimeout(timer);
        resolve();
      };
      document.head.appendChild(script);
    });
  }
  telegramData = window.Telegram?.WebApp?.initData || telegramData;
  if (launchParams.has("tgWebAppData")) {
    const url = new URL(location.href);
    url.searchParams.set("mode", "server");
    url.searchParams.set("host", "telegram");
    url.hash = "home";
    history.replaceState(null, "", url);
  }
}
export function hasTelegramSession() {
  return !!telegramData;
}
export function uuid() {
  if (crypto.randomUUID) return crypto.randomUUID();
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  return [...bytes]
    .map(
      (b, i) =>
        ([4, 6, 8, 10].includes(i) ? "-" : "") +
        b.toString(16).padStart(2, "0"),
    )
    .join("");
}
export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
  ) {
    super(detail);
  }
}
async function fetchPrivate(path: string, options: RequestInit = {}) {
  const url = new URL(path, apiOrigin);
  if (url.origin !== apiOrigin || !url.pathname.startsWith(apiRoot + "/"))
    throw new Error("Некорректный адрес ресурса");
  const headers = new Headers(options.headers);
  if (telegramData) headers.set("Authorization", "tma " + telegramData);
  else if (supportsLocal && localKey)
    headers.set("Authorization", "local " + localKey);
  const response = await fetch(url, {
    ...options,
    headers,
    credentials: "omit",
    cache: "no-store",
    redirect: "error",
    referrerPolicy: "no-referrer",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new ApiError(
      response.status,
      typeof body.detail === "string" ? body.detail : "request_failed",
    );
  }
  return response;
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  signal?: AbortSignal,
): Promise<T> {
  const response = await fetchPrivate(apiRoot + path, {
    method,
    signal,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return response.json();
}
export async function bootstrap(signal?: AbortSignal): Promise<Bootstrap> {
  if (!hosted) return api<Bootstrap>("/bootstrap", "GET", undefined, signal);

  const request = () => {
    const timeout = AbortSignal.timeout(25000);
    return api<Bootstrap>("/bootstrap", "GET", undefined, signal ? AbortSignal.any([signal, timeout]) : timeout);
  };
  for (const delay of [2000, 5000, 10000]) {
    try {
      return await request();
    } catch (error) {
      const wakeup = error instanceof TypeError ||
        (error instanceof ApiError && [502, 503, 504].includes(error.status));
      const timedOut = error instanceof DOMException && error.name === "TimeoutError";
      if ((!wakeup && !timedOut) || signal?.aborted) throw error;
      await new Promise<void>((resolve, reject) => {
        function abort() {
          clearTimeout(timer);
          reject(signal?.reason);
        }
        const timer = setTimeout(() => {
          signal?.removeEventListener("abort", abort);
          resolve();
        }, delay);
        signal?.addEventListener("abort", abort, { once: true });
        if (signal?.aborted) abort();
      });
    }
  }
  return request();
}
export async function loadMaterial(url: string, signal: AbortSignal) {
  return (await fetchPrivate(url, { signal })).blob();
}
export async function uploadPhoto(
  path: string,
  file: File,
  item: string,
  revision: number,
) {
  const response = await fetchPrivate(
    apiRoot +
      path +
      "?" +
      new URLSearchParams({ item_id: item, revision: String(revision) }),
    {
      method: "POST",
      headers: { "Content-Type": file.type || "application/octet-stream" },
      body: file,
    },
  );
  return response.json() as Promise<ServerSolveSession>;
}
export function errorLabel(e: unknown) {
  if (e instanceof ApiError) {
    if (hosted && [502, 503, 504].includes(e.status))
      return "Сервер пока запускается. Попробуй обновить через несколько секунд.";
    if (hosted && e.status === 404)
      return "Вход в приложение временно недоступен. Тренировки доступны в боте.";
    if (e.detail === "pilot_access_denied")
      return "Доступ к тестовой версии открыт только участникам пилота.";
    if (e.status === 401 || e.status === 403)
      return "Открой приложение из Telegram, чтобы подтвердить учётную запись.";
    if (e.detail === "league_week_changed")
      return "Началась новая неделя. Проверь условия и подтверди участие.";
    if (e.detail === "no_errors_to_review")
      return "Пока нет ошибок для повторения.";
    if (e.detail === "active_session_exists")
      return "У тебя уже есть занятие. Его можно продолжить с главной.";
    if (e.detail === "invalid_answer_format")
      return "Проверь формат записи ответа.";
    if (e.detail === "resume_current_written_work")
      return "Сначала заверши уже начатую письменную работу в боте.";
    if (e.status === 409)
      return "Состояние занятия изменилось. Обнови данные и продолжи с текущего задания.";
    if (e.status === 429) return "Лимит запросов исчерпан. Повтори позже.";
  }
  return "Не удалось связаться с сервером. Проверь соединение и повтори.";
}
