import type { ComponentType, SVGProps } from "react";
import ArrowLeftGlyph from "@gravity-ui/icons/ArrowLeft";
import ArrowRightGlyph from "@gravity-ui/icons/ArrowRight";
import ArrowDownRightGlyph from "@gravity-ui/icons/ArrowDownRight";
import ArrowDownGlyph from "@gravity-ui/icons/ArrowDown";
import ArrowUpGlyph from "@gravity-ui/icons/ArrowUp";
import CheckGlyph from "@gravity-ui/icons/Check";
import ChevronDownGlyph from "@gravity-ui/icons/ChevronDown";
import ChevronLeftGlyph from "@gravity-ui/icons/ChevronLeft";
import ChevronRightGlyph from "@gravity-ui/icons/ChevronRight";
import XmarkGlyph from "@gravity-ui/icons/Xmark";
import MagnifierGlyph from "@gravity-ui/icons/Magnifier";
import ListOlGlyph from "@gravity-ui/icons/ListOl";
import GearGlyph from "@gravity-ui/icons/Gear";
import BookmarkGlyph from "@gravity-ui/icons/Bookmark";
import ClockGlyph from "@gravity-ui/icons/Clock";
import LayoutCellsGlyph from "@gravity-ui/icons/LayoutCells";
import ForwardStepGlyph from "@gravity-ui/icons/ForwardStep";
import TriangleExclamationGlyph from "@gravity-ui/icons/TriangleExclamation";
import ShuffleGlyph from "@gravity-ui/icons/Shuffle";
import CarGlyph from "@gravity-ui/icons/Car";
import SignalGlyph from "@gravity-ui/icons/Signal";
import CircleCheckGlyph from "@gravity-ui/icons/CircleCheck";
import CompassGlyph from "@gravity-ui/icons/Compass";
import MapPinGlyph from "@gravity-ui/icons/MapPin";
import PencilGlyph from "@gravity-ui/icons/Pencil";
import FileTextGlyph from "@gravity-ui/icons/FileText";
import SlidersGlyph from "@gravity-ui/icons/Sliders";
import CircleGlyph from "@gravity-ui/icons/Circle";
import Dice5Glyph from "@gravity-ui/icons/Dice5";
import FlagGlyph from "@gravity-ui/icons/Flag";
export const iconNames = [
  "home",
  "practice",
  "arena",
  "profile",
  "xp",
  "streak",
  "progress",
  "personal",
  "errors",
  "mixed",
  "custom",
  "exam",
  "hint",
  "daily",
  "challenges",
  "league",
  "season",
  "awards",
  "geometry",
  "algebra",
] as const;
export type ProductIconName = (typeof iconNames)[number];
type Props = {
  size?: number;
  className?: string;
  active?: boolean;
  strokeWidth?: number;
  fill?: string;
};
export function ProductIcon({
  name,
  size = 32,
  active = true,
  className = "",
}: Props & { name: ProductIconName }) {
  return (
    <img
      className={"club-icon " + className}
      data-active={active}
      src={"./club/icons/" + name + ".webp"}
      alt=""
      aria-hidden="true"
      width={size}
      height={size}
      draggable={false}
    />
  );
}
function actionIcon(Glyph: ComponentType<SVGProps<SVGSVGElement>>) {
  return function ActionGlyph({ size = 20, className }: Props) {
    return (
      <Glyph
        width={size}
        height={size}
        className={className}
        aria-hidden="true"
      />
    );
  };
}
function productGlyph(name: ProductIconName) {
  return function ProductGlyph(props: Props) {
    return <ProductIcon name={name} {...props} />;
  };
}
export const ArrowLeft = actionIcon(ArrowLeftGlyph);
export const ArrowRight = actionIcon(ArrowRightGlyph);
export const ArrowDownRight = actionIcon(ArrowDownRightGlyph);
export const ArrowDown = actionIcon(ArrowDownGlyph);
export const ArrowUp = actionIcon(ArrowUpGlyph);
export const Check = actionIcon(CheckGlyph);
export const ChevronDown = actionIcon(ChevronDownGlyph);
export const ChevronLeft = actionIcon(ChevronLeftGlyph);
export const ChevronRight = actionIcon(ChevronRightGlyph);
export const X = actionIcon(XmarkGlyph);
export const Search = actionIcon(MagnifierGlyph);
export const ListOrdered = actionIcon(ListOlGlyph);
export const Settings2 = actionIcon(GearGlyph);
export const Bookmark = actionIcon(BookmarkGlyph);
export const Clock3 = actionIcon(ClockGlyph);
export const Grid2X2 = actionIcon(LayoutCellsGlyph);
export const SkipForward = actionIcon(ForwardStepGlyph);
export const TriangleAlert = actionIcon(TriangleExclamationGlyph);
export const Shuffle = actionIcon(ShuffleGlyph);
export const CarFront = actionIcon(CarGlyph);
export const RadioTower = actionIcon(SignalGlyph);
export const CircleCheck = actionIcon(CircleCheckGlyph);
export const Compass = actionIcon(CompassGlyph);
export const MapPin = actionIcon(MapPinGlyph);
export const PenLine = actionIcon(PencilGlyph);
export const ScrollText = actionIcon(FileTextGlyph);
export const Signal = actionIcon(SignalGlyph);
export const SlidersHorizontal = actionIcon(SlidersGlyph);
export const CircleDot = actionIcon(CircleGlyph);
export const Dice5 = actionIcon(Dice5Glyph);
export const DoorOpen = actionIcon(LayoutCellsGlyph);
export const PencilRuler = actionIcon(PencilGlyph);
export const Flag = actionIcon(FlagGlyph);
export const House = productGlyph("home");
export const BookOpen = productGlyph("practice");
export const Trophy = productGlyph("arena");
export const UserRound = productGlyph("profile");
export const Flame = productGlyph("streak");
export const CalendarDays = productGlyph("daily");
export const Lightbulb = productGlyph("hint");
