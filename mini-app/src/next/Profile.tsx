import { DeviceSettings } from "./DeviceSettings";
import type { useDevice } from "./device";
import { useState } from "react";
import { Switch } from "@astryxdesign/core/Switch";
import { AwardArt } from "./awardArt";
import type { AppState, Preferences } from "../store";
import type { AwardProgress } from "../rewards";
import type { NextScreen } from "./model";
import { Sheet } from "./controls";
import { FavoriteRack, ProfileHeading, ProfileIdentity, StudyShortcuts } from "./ProfilePresentation";
export default function Profile({
  state,
  awards,
  favorites,
  go,
  update,
  device,
}: {
  device: ReturnType<typeof useDevice>;
  state: AppState;
  awards: AwardProgress[];
  favorites: string[];
  go: (s: NextScreen) => void;
  update: (p: Partial<Preferences>) => void;
}) {
  const [settings, setSettings] = useState(false);
  const pins = favorites.flatMap(
    (id) => awards.find((a) => a.id === id && a.earned) ?? [],
  );
  const earned = awards.filter((a) => a.earned);
  return (
    <div className="nx-profile">
      <ProfileHeading onSettings={() => setSettings(true)} />
      <ProfileIdentity {...state.prefs} xp={state.xp} streak={state.streak}
        level={{ number: 1 + Math.floor(state.xp / 150), progress: state.xp % 150, target: 150, remaining: 150 - state.xp % 150 }} />
      <FavoriteRack count={`${earned.length}/${awards.length}`} onOpen={() => go("awards")}>
        {pins.length > 0 && <div className="nx-pin-grid">
          {pins.map((a) => <button key={a.id} onClick={() => go("awards")}>
            <AwardArt award={a} /><b>{a.title}</b>
          </button>)}
        </div>}
      </FavoriteRack>
      <StudyShortcuts />
      <Sheet
        open={settings}
        onOpenChange={setSettings}
        title="Настройки профиля"
      >
        <form
          className="club-settings sport-settings"
          onSubmit={(e) => {
            e.preventDefault();
            update({
              alias: String(new FormData(e.currentTarget).get("alias") ?? "")
                .trim()
                .slice(0, 24),
            });
          }}
        >
          <label>
            Игровое имя{" "}
            <input
              name="alias"
              maxLength={24}
              defaultValue={state.prefs.alias ?? ""}
            />
          </label>
          <button type="submit" className="nx-inline">
            Сохранить имя
          </button>
        </form>
        <fieldset className="nx-goal-choices">
          <legend>Аватар</legend>
          {["avatar", "coach", "phone", "win", "think"].map((pose, i) => (
            <button
              key={pose}
              aria-label={
                ["Портрет", "Тренер", "С телефоном", "Победа", "Размышление"][i]
              }
              aria-pressed={state.prefs.avatar === pose}
              onClick={() => update({ avatar: pose })}
            >
              <img
                width="32"
                height="34"
                src={"./bop/" + pose + ".webp"}
                alt=""
              />
            </button>
          ))}
        </fieldset>
        <fieldset className="nx-goal-choices">
          <legend>Задач в день</legend>
          {[3, 5, 10, 15].map((n) => (
            <button
              type="button"
              key={n}
              aria-pressed={n === state.prefs.goal}
              onClick={() => update({ goal: n })}
            >
              {n}
            </button>
          ))}
        </fieldset>
        <div className="nx-motion-setting">
          <Switch
            label="Анимации"
            labelPosition="start"
            value={state.prefs.motion}
            onChange={(motion) => update({ motion })}
          />
        </div>
        <DeviceSettings {...device} />
      </Sheet>
    </div>
  );
}
