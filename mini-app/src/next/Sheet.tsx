import { useRef } from "react";
import type { ReactNode } from "react";
import { X } from "lucide-react";
import {
  Drawer,
  DrawerContent,
  DrawerTitle,
  DrawerClose,
  DrawerDescription,
} from "./vendor/drawer";
export interface SheetProps {
  title: string;
  description?: string;
  open: boolean;
  onOpenChange: (value: boolean) => void;
  children: ReactNode;
}
export default function SheetBody({
  title,
  description,
  open,
  onOpenChange,
  children,
}: SheetProps) {
  const opener = useRef<HTMLElement | null>(null);
  return (
    <Drawer open={open} onOpenChange={onOpenChange}>
      <DrawerContent
        className="nx-sheet"
        {...(!description ? { "aria-describedby": undefined } : {})}
        onOpenAutoFocus={() => {
          opener.current =
            document.activeElement instanceof HTMLElement
              ? document.activeElement
              : null;
        }}
        onCloseAutoFocus={(e) => {
          if (opener.current?.isConnected) {
            e.preventDefault();
            opener.current.focus();
          }
        }}
      >
        <div className="nx-sheet-head">
          <DrawerTitle>{title}</DrawerTitle>
          <DrawerClose className="nx-round" aria-label="Закрыть">
            <X size={20} />
          </DrawerClose>
        </div>
        {description && <DrawerDescription>{description}</DrawerDescription>}
        {children}
      </DrawerContent>
    </Drawer>
  );
}
