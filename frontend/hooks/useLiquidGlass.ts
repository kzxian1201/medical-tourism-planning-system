// frontend/hooks/useLiquidGlass.ts
import { useRef } from "react";

export const useLiquidGlass = () => {
    const ref = useRef<HTMLElement | null>(null);

    const handleMove = (e: React.MouseEvent) => {
        if (!ref.current) return;

        const rect = ref.current.getBoundingClientRect();

        const x = (e.clientX - rect.left) / rect.width;
        const y = (e.clientY - rect.top) / rect.height;

        ref.current.style.setProperty("--x", `${x * 100}%`);
        ref.current.style.setProperty("--y", `${y * 100}%`);

        const rotateX = (y - 0.5) * 6;
        const rotateY = (x - 0.5) * -6;

        ref.current.style.setProperty("--rx", `${rotateX}deg`);
        ref.current.style.setProperty("--ry", `${rotateY}deg`);
    };

    const handleLeave = () => {
        if (!ref.current) return;

        ref.current.style.setProperty("--rx", `0deg`);
        ref.current.style.setProperty("--ry", `0deg`);
    };

    return { ref, handleMove, handleLeave };
};