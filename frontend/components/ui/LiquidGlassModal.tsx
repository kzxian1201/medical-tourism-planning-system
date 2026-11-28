// frontend/components/ui/LiquidGlassModal.tsx
import React from "react";
import { AnimatePresence, motion } from "framer-motion";

const VARIANT_STYLES = {
  danger: {
    confirm: "text-red-300 border-red-300/30 hover:bg-red-400/10",
    cancel: "text-white/70 border-white/20 hover:bg-white/10",
    confirmLabel: "Delete",
  },
  warning: {
    confirm: "text-yellow-300 border-yellow-300/30 hover:bg-yellow-400/10",
    cancel: "text-white/70 border-white/20 hover:bg-white/10",
    confirmLabel: "Confirm",
  },
  info: {
    confirm: "text-blue-300 border-blue-300/30 hover:bg-blue-400/10",
    cancel: "text-white/70 border-white/20 hover:bg-white/10",
    confirmLabel: "OK",
  },
};

type LiquidGlassVariant = keyof typeof VARIANT_STYLES;

interface LiquidGlassModalProps {
  isOpen: boolean;
  title?: React.ReactNode;
  message?: React.ReactNode;
  onConfirm: () => void;
  onCancel?: () => void;
  variant?: LiquidGlassVariant;
  confirmLabel?: string;
  cancelLabel?: string;
  showCancel?: boolean;
}

const LiquidGlassModal = ({
  isOpen,
  title,
  message,
  onConfirm,
  onCancel,
  variant = "info",
  confirmLabel,
  cancelLabel = "Cancel",
  showCancel = true,
}: LiquidGlassModalProps) => {
  const styles = VARIANT_STYLES[variant] || VARIANT_STYLES.info;

  return (
    <AnimatePresence>
      {isOpen && (
        <>
          {/* backdrop */}
          <motion.div
            className="fixed inset-0 z-50 bg-black/40 backdrop-blur-xl"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
          />

          {/* modal */}
          <motion.div
            className="
              fixed z-50 w-full max-w-md p-6 space-y-6 text-center
              rounded-2xl overflow-hidden
              bg-white/10 border border-white/20
              backdrop-blur-xl backdrop-saturate-150
              shadow-[0_30px_80px_rgba(0,0,0,0.45)]
              left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2
            "
            initial={{ opacity: 0, scale: 0.96, y: 20 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.98, y: 10 }}
            transition={{ duration: 0.25 }}
          >
            <div className="absolute inset-0 bg-gradient-to-br from-white/40 via-white/10 to-transparent opacity-40 pointer-events-none" />

            <div className="relative z-10 space-y-4">
              {title && (
                <h3 className="text-xl font-semibold text-white">
                  {title}
                </h3>
              )}

              {message && (
                <p className="text-white/80">{message}</p>
              )}

              <div className="flex justify-center gap-4 pt-4">
                {showCancel && (
                  <button
                    onClick={onCancel}
                    className={`
                      px-4 py-2 rounded-xl transition-all duration-200
                      bg-white/10 backdrop-blur-md border border-white/20
                      hover:bg-white/20
                      ${styles.cancel}
                    `}
                  >
                    {cancelLabel}
                  </button>
                )}

                <button
                  onClick={onConfirm}
                  className={`
                    px-4 py-2 rounded-xl transition-all duration-200
                    bg-white/10 backdrop-blur-md border border-white/20
                    hover:bg-white/20
                    ${styles.confirm}
                  `}
                >
                  {confirmLabel || styles.confirmLabel}
                </button>
              </div>
            </div>
          </motion.div>
        </>
      )}
    </AnimatePresence>
  );
};

export default LiquidGlassModal;