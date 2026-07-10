/**
 * 根布局 —— Next.js App Router 入口
 * - 设置 HTML 语言为 zh-CN
 * - 挂载 AppProviders（ErrorBoundary + 全局错误监听 + Toast 通知）
 * - 导入全局 TailwindCSS 样式
 */

import type { Metadata } from "next";
import { AppProviders } from "@/components/AppProviders";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI 学生管理系统",
  description: "AI Student Management System",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="zh-CN">
      <body className="h-full antialiased">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  );
}
