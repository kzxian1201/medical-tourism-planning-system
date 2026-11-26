// frontend/motion/navigation/stack.ts
import { motionKernel } from "../kernel/engine";

export function useNavigationStack() {
    const state = motionKernel.snapshot;

    return {
        ...state,
        push: motionKernel.push.bind(motionKernel),
        pop: motionKernel.pop.bind(motionKernel),
    };
}