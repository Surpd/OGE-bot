/**
 * Adapted from Magic UI's Confetti component.
 * Source: https://github.com/magicuidesign/magicui/blob/main/apps/www/registry/magicui/confetti.tsx
 * Copyright (c) Magic UI. MIT License; see MAGICUI-LICENSE.txt.
 * Adaptation: removed unused context/button APIs and added `disabled` so the app's
 * motion preference can prevent both automatic and imperative particle bursts.
 */
import React, {
  forwardRef,
  useCallback,
  useEffect,
  useImperativeHandle,
  useRef,
} from "react";
import type { ComponentPropsWithRef } from "react";
import confetti from "canvas-confetti";
import type { CreateTypes, GlobalOptions, Options } from "canvas-confetti";

export type ConfettiRef = { fire: (options?: Options) => Promise<void> | void };
type Props = Omit<ComponentPropsWithRef<"canvas">, "children"> & {
  options?: Options;
  globalOptions?: GlobalOptions;
  manualstart?: boolean;
  disabled?: boolean;
};

const ConfettiImpl = forwardRef<ConfettiRef, Props>(function ConfettiImpl(
  {
    options,
    globalOptions = { resize: true, useWorker: true },
    manualstart = false,
    disabled = false,
    className,
    ...rest
  },
  ref,
) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const instanceRef = useRef<CreateTypes | null>(null);
  const optionsRef = useRef(options);
  const globalOptionsRef = useRef(globalOptions);
  const disabledRef = useRef(disabled);
  useEffect(() => {
    optionsRef.current = options;
  }, [options]);
  useEffect(() => {
    globalOptionsRef.current = globalOptions;
  }, [globalOptions]);
  useEffect(() => {
    disabledRef.current = disabled;
    if (disabled) instanceRef.current?.reset();
  }, [disabled]);
  useEffect(() => {
    if (canvasRef.current && !instanceRef.current) {
      instanceRef.current = confetti.create(canvasRef.current, {
        resize: true,
        useWorker: true,
        ...globalOptionsRef.current,
      });
    }
    return () => {
      instanceRef.current?.reset();
      instanceRef.current = null;
    };
  }, []);
  const fire = useCallback(async (override: Options = {}) => {
    if (disabledRef.current) return;
    try {
      await instanceRef.current?.({
        ...optionsRef.current,
        ...override,
        disableForReducedMotion: true,
      });
    } catch (error) {
      console.error("Confetti error:", error);
    }
  }, []);
  useImperativeHandle(ref, () => ({ fire }), [fire]);
  useEffect(() => {
    if (!manualstart && !disabled) void fire();
  }, [manualstart, disabled, fire]);
  return (
    <canvas
      ref={canvasRef}
      className={className}
      aria-hidden="true"
      tabIndex={-1}
      {...rest}
    />
  );
});

ConfettiImpl.displayName = "Confetti";
export const Confetti = ConfettiImpl;
