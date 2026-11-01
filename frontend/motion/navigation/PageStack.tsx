// frontend/motion/navigation/PageStack.tsx
"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useMotion } from "../react/useMotion";
import type { ReactNode } from "react";
import { tokens } from "../primitives/tokens";
import { ease } from "../primitives/ease";

type PageStackProps = Readonly<{
    childrenMap: Record<string, ReactNode>;
}>;

export function PageStack({ childrenMap }: PageStackProps) {
    const state = useMotion();

    const route = state.stack.at(-1);

    if (route === undefined) return null;

    return (
        <AnimatePresence mode="wait">
            <motion.div
                key={route}
                initial={{
                    opacity: 0,
                    x: state.direction === "push" ? 40 : -40,
                }}
                animate={{
                    opacity: state.progress,
                    x: 40 * (1 - state.progress),
                }}
                exit={{
                    opacity: 0,
                    x: state.direction === "push" ? -40 : 40,
                }}
                transition={{
                    duration: tokens.duration.page,
                    ease: ease.ios,
                }}
                style={{
                    position: "absolute",
                    width: "100%",
                    height: "100%",
                }}
            >
            {childrenMap[route]}
            </motion.div>
        </AnimatePresence>
    );
}