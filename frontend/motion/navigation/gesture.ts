// frontend/motion/navigation/gesture.ts
import { useEffect } from "react";
import { motionKernel } from "../kernel/engine";

export function useSwipeBack() {
    useEffect(() => {
        let startX = 0;
        let active = false;

        const onStart = (e: TouchEvent) => {
            startX = e.touches[0].clientX;
            active = true;
        };

        const onMove = (e: TouchEvent) => {
            if (!active) return;

            const x = e.touches[0].clientX;
            const delta = x - startX;

            if (delta > 0) {
                motionKernel.setProgress(delta / 280);
            }
        };

        const onEnd = (e: TouchEvent) => {
        active = false;

        const endX = e.changedTouches[0].clientX;
            const delta = endX - startX;

            if (delta > 100) {
                motionKernel.pop();
            } else {
                motionKernel.setProgress(1);
            }
        };

        globalThis.addEventListener("touchstart", onStart);
        globalThis.addEventListener("touchmove", onMove);
        globalThis.addEventListener("touchend", onEnd);

        return () => {
            globalThis.removeEventListener("touchstart", onStart);
            globalThis.removeEventListener("touchmove", onMove);
            globalThis.removeEventListener("touchend", onEnd);
        };
    }, []);
}