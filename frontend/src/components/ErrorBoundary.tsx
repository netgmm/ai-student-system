/**
 * React 错误边界组件
 * - 使用 Class Component 实现（React 错误边界要求）
 * - 捕获子组件树中的渲染时崩溃，展示友好回退 UI 替代白屏
 * - 提供"重试"按钮，点击后重置错误状态重新渲染
 * - 支持自定义 fallback UI（通过 props 传入）
 * - 开发模式下在控制台输出详细错误信息（componentDidCatch）
 */

"use client";

import React from "react";

interface Props {
  children: React.ReactNode;
  fallback?: React.ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends React.Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, info: React.ErrorInfo) {
    console.error("[ErrorBoundary] Caught:", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        this.props.fallback || (
          <div className="flex min-h-screen items-center justify-center bg-gray-50">
            <div className="mx-4 w-full max-w-md rounded-lg border border-red-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-semibold text-red-700">
                页面出错了
              </h2>
              <p className="mt-2 text-sm text-red-600">
                {this.state.error?.message || "发生了未知错误"}
              </p>
              <button
                onClick={() => this.setState({ hasError: false, error: null })}
                className="mt-4 rounded bg-red-600 px-4 py-2 text-sm text-white hover:bg-red-700 transition-colors"
              >
                重试
              </button>
            </div>
          </div>
        )
      );
    }
    return this.props.children;
  }
}
