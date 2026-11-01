// frontend/motion/kernel/engine.ts
export type Direction = "push" | "pop";

export type MotionState = {
    stack: string[];
    direction: Direction;
    progress: number;
};

class MotionKernel {
    private state: MotionState = {
        stack: ["root"],
        direction: "push",
        progress: 1,
    };

    private readonly listeners = new Set<() => void>();

    get snapshot() {
        return this.state;
    }

    subscribe = (fn: () => void) => {
        this.listeners.add(fn);
        return () => this.listeners.delete(fn);
    };

    emit() {
        this.listeners.forEach((fn) => fn());
    }

    push(route: string) {
        this.state = {
            stack: [...this.state.stack, route],
            direction: "push",
            progress: 1,
        };
        this.emit();
    }

    pop() {
        this.state = {
            stack:
                this.state.stack.length > 1
                    ? this.state.stack.slice(0, -1)
                    : this.state.stack,
            direction: "pop",
            progress: 1,
        };
        this.emit();
    }

    setProgress(p: number) {
        this.state.progress = Math.max(0, Math.min(1, p));
        this.emit();
    }
}

export const motionKernel = new MotionKernel();