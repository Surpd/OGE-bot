import { Switch } from "@astryxdesign/core/Switch";
import type { DevicePrefs } from "./device";
export function DeviceSettings({
  prefs,
  change,
}: {
  prefs: DevicePrefs;
  change: (p: Partial<DevicePrefs>) => void;
}) {
  return (
    <div className="club-settings">
      <fieldset className="nx-goal-choices">
        <legend>Оформление</legend>
        {(["system", "light", "dark"] as const).map((theme, i) => (
          <button
            key={theme}
            aria-pressed={prefs.theme === theme}
            onClick={() => change({ theme })}
          >
            {["Система", "Светлое", "Тёмное"][i]}
          </button>
        ))}
      </fieldset>
      <fieldset className="nx-goal-choices">
        <legend>Заданий в тренировке</legend>
        {[1, 3, 5, 10].map((count) => (
          <button
            key={count}
            aria-pressed={prefs.count === count}
            onClick={() => change({ count })}
          >
            {count}
          </button>
        ))}
      </fieldset>
      <div className="nx-motion-setting">
        <Switch
          label="Звук нажатия"
          labelPosition="start"
          value={prefs.sound}
          onChange={(sound) => change({ sound })}
        />
      </div>
      <div className="nx-motion-setting">
        <Switch
          label="Тактильный отклик в Telegram"
          labelPosition="start"
          value={prefs.haptics}
          onChange={(haptics) => change({ haptics })}
        />
      </div>
      <details>
        <summary>Приватность и помощь</summary>
        <p>
          В общем рейтинге виден игровой псевдоним. Участие можно изменить на
          Арене. Для вопросов по заданию сохрани его номер и обратись к
          преподавателю.
        </p>
        <p>Напоминания для этой версии пока недоступны.</p>
      </details>
    </div>
  );
}
