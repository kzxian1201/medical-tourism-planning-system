// frontend/motion/react/Provider.tsx
"use client";

import { MotionConfig } from "framer-motion";
import { ease } from "../primitives/ease";
import type { ReactNode } from "react";

type MotionProviderProps = Readonly<{
    children: ReactNode;
}>;

export function MotionProvider({ children }: MotionProviderProps) {
    return (
        <MotionConfig
            transition={{
                duration: 0.25,
                ease: ease.apple,
            }}
        >
        {children}
        </MotionConfig>
    );
}