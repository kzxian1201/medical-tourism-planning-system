// frontend/motion/react/useMotion.ts

import { useSyncExternalStore } from "react";
import { motionKernel } from "../kernel/engine";

export function useMotion() {
    return useSyncExternalStore(
        motionKernel.subscribe,
        () => motionKernel.snapshot
    );
}