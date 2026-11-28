"use client";

import { MotionConfig } from "framer-motion";
import type { ReactNode } from "react";
import { DURATION, EASE } from "../system";

type MotionProviderProps = Readonly<{
    children: ReactNode;
}>;

// reducedMotion="user": framer-motion follows the visitor's prefers-reduced-motion setting
// (transforms are dropped, opacity still fades). Defaults come from motion/system.ts.
export function MotionProvider({ children }: MotionProviderProps) {
    return (
        <MotionConfig
            reducedMotion="user"
            transition={{
                duration: DURATION.base,
                ease: EASE.standard,
            }}
        >
        {children}
        </MotionConfig>
    );
}
