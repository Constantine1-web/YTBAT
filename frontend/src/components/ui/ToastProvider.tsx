"use client";

import React, { createContext, useCallback, useContext, useState } from "react";

interface ToastContextValue {
  showToast: (message: string, tone?: "default" | "success" | "error") => void;
}

const ToastContext = createContext<ToastContextValue>({
  showToast: () => {},
});

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toast, setToast] = useState<{ message: string; tone: "default" | "success" | "error" } | null>(null);

  const showToast = useCallback((message: string, tone: "default" | "success" | "error" = "default") => {
    setToast({ message, tone });
    window.setTimeout(() => {
      setToast((prev) => (prev?.message === message ? null : prev));
    }, 3400);
  }, []);

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      {toast && (
        <div
          role="status"
          aria-live="polite"
          className={`fixed bottom-5 right-5 z-50 rounded-full border px-4 py-2 text-[12px] font-medium shadow-[0_14px_34px_rgba(0,0,0,0.45)] backdrop-blur-md transition-all ${
            toast.tone === "error"
              ? "border-[#522432] bg-[#211218]/95 text-[#FF9AA8]"
              : toast.tone === "success"
                ? "border-[#264C3F] bg-[#11241E]/95 text-[#83EDC3]"
                : "border-[#38334E] bg-[#181623]/95 text-[#F4F2FB]"
          }`}
        >
          {toast.message}
        </div>
      )}
    </ToastContext.Provider>
  );
}

export function useToast() {
  return useContext(ToastContext);
}
