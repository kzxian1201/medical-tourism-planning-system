// frontend/motion/primitives/variants.ts
import { tokens } from "./tokens";

export const variants = {
    page: {
        enter: {
            opacity: 1,
            x: 0,
            filter: tokens.blur.none,
        },

        exit: (dir: "push" | "pop") => ({
            opacity: 0,
            x: dir === "push" ? -30 : 30,
            filter: tokens.blur.soft,
        }),
    },

    modal: {
        hidden: { opacity: 0, scale: 0.96 },
        show: { opacity: 1, scale: 1 },
        exit: { opacity: 0, scale: 0.98 },
    },
};