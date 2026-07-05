import type { Metadata } from "next";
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
      <body className="h-full antialiased">{children}</body>
    </html>
  );
}
