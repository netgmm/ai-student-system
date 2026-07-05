"use client";

import { useEffect } from "react";
import { Toaster } from "sonner";
import { ErrorBoundary } from "@/components/ErrorBoundary";

export function AppProviders({ children }: { children: React.ReactNode }) {
  useEffect(() => {
    const onRejection = (event: PromiseRejectionEvent) => {
      console.error("Unhandled rejection:", event.reason);
    };

    const onError = (event: ErrorEvent) => {
      console.error("Uncaught error:", event.error);
    };

    window.addEventListener("unhandledrejection", onRejection);
    window.addEventListener("error", onError);

    return () => {
      window.removeEventListener("unhandledrejection", onRejection);
      window.removeEventListener("error", onError);
    };
  }, []);

  return (
    <ErrorBoundary>
      {children}
      <Toaster position="top-center" richColors />
    </ErrorBoundary>
  );
}
