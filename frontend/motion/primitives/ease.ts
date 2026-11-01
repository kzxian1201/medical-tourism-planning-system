// frontend/motion/primitives/ease.ts
import { cubicBezier } from "framer-motion";

export const ease = {
    apple: cubicBezier(0.25, 0.1, 0.25, 1),
    ios: cubicBezier(0.32, 0.72, 0, 1),
    fluid: cubicBezier(0.2, 0.9, 0.2, 1),
};