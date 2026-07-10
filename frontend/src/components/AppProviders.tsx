/**
 * 全局 Provider 组件 —— 挂载到根布局，包裹整个应用
 * - ErrorBoundary：捕获子组件渲染崩溃
 * - 全局错误监听器：unhandledrejection（未处理的 Promise 异常）+ window.onerror（运行时错误）
 * - sonner Toaster：顶部居中的 Toast 通知，richColors 彩色主题
 */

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
