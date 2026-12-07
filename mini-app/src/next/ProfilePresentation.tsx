import type { ReactNode } from "react";
import { ProductIcon, Settings2, ChevronRight, type ProductIconName } from "./icons";
import { MetricRail } from "./ArenaPresentation";

export function ProfileHeading({ onSettings }: { onSettings: () => void }) {
  return <header className="nx-pageheading">
    <h1>Профиль</h1>
    <button className="nx-round" type="button" onClick={onSettings} aria-label="Настройки профиля"><Settings2 size={21} /></button>
  </header>;
}

export function ProfileIdentity({ avatar, alias, title, xp, streak }: {
  avatar: string; alias?: string; title?: string; xp: number; streak: number;
}) {
  const level = 1 + Math.floor(xp / 150);
  return <section className="sport-identity" aria-label="Игровой аккаунт">
    <img className="sport-avatar" src={`./bop/${avatar}.webp`} alt="" width="110" height="118" />
    <div className="sport-identity-name">
      <p>Уровень {level}</p>
      <h2>{alias || title || "Участник клуба"}</h2>
      {alias && title && <span>{title}</span>}
    </div>
    <div className="sport-identity-stats">
      <strong>{xp} <small>XP</small></strong>
      <span><ProductIcon name="streak" size={23} /><b>{streak}</b> дн. подряд</span>
    </div>
    <MetricRail progress={xp % 150} target={150} label="Опыт текущего уровня" />
    <p className="sport-level-caption">До уровня {level + 1} <strong>{150 - xp % 150} XP</strong></p>
  </section>;
}

export function FavoriteRack({ children, count, onOpen }: {children?: ReactNode; count: string; onOpen: () => void}) {
  return <section className="sport-rack">
    <header><h2>Любимые награды</h2></header>
    {children || <div className="sport-empty-rack" aria-label="Любимых наград пока нет">
      <span /><ProductIcon name="awards" size={52} /><span />
    </div>}
    <button type="button" className="sport-profile-link" onClick={onOpen}>
      <strong>Коллекция</strong><small>{count}</small><ChevronRight size={17} />
    </button>
  </section>;
}

export function ProfileShortcut({ icon, label, href }: { icon: ProductIconName; label: string; href: string }) {
  return <a className="sport-profile-link sport-shortcut" href={href}>
    <ProductIcon name={icon} size={36} /><strong>{label}</strong><ChevronRight size={17} />
  </a>;
}

export function StudyShortcuts() {
  return <div className="sport-shortcuts">
    <ProfileShortcut icon="progress" label="Учебный прогресс" href="#progress" />
    <ProfileShortcut icon="practice" label="История тренировок" href="#progress?view=journal" />
    <ProfileShortcut icon="exam" label="Пробники" href="#exam" />
  </div>;
}

export function CollectionScore({ earned, total }: { earned: number; total: number }) {
  return <section className="sport-collection-score" aria-label="Прогресс коллекции">
    <ProductIcon name="awards" size={76} />
    <div><strong>{earned}<small>/{total}</small></strong><span>наград получено</span></div>
    {total > 0 && <MetricRail progress={earned} target={total} label="Награды в коллекции" />}
  </section>;
}