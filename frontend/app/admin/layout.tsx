/**
 * 管理员页面布局
 * - 客户端角色守卫：非 admin 角色自动跳转到 /chat
 * - 顶部导航栏：显示"管理后台"标题 + 当前用户名 + 退出登录按钮
 * - children 渲染用户管理页面内容
 */

"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { getUsername, isAdmin, clearAuth } from "@/lib/auth";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const username = getUsername();

  useEffect(() => {
    if (!username) {
      clearAuth();
      router.replace("/login");
      return;
    }
    if (!isAdmin()) {
      router.replace("/chat");
    }
  }, [username, router]);

  const handleLogout = () => {
    clearAuth();
    router.replace("/login");
  };

  return (
    <div className="flex h-screen flex-col bg-slate-50">
      <header className="flex items-center justify-between border-b bg-white px-6 py-3 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-primary-500 to-primary-700">
            <svg className="h-4 w-4 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 6.253v13m0-13C10.832 5.477 9.246 5 7.5 5S4.168 5.477 3 6.253v13C4.168 18.477 5.754 18 7.5 18s3.332.477 4.5 1.253m0-13C13.168 5.477 14.754 5 16.5 5c1.747 0 3.332.477 4.5 1.253v13C19.832 18.477 18.247 18 16.5 18c-1.746 0-3.332.477-4.5 1.253" />
            </svg>
          </div>
          <h1 className="text-base font-semibold text-gray-800">
            管理后台
            <span className="ml-2 text-sm font-normal text-gray-500">
              — {username}
            </span>
          </h1>
        </div>
        <button
          onClick={handleLogout}
          className="rounded-lg px-3 py-1.5 text-sm text-gray-500 transition hover:bg-gray-100 hover:text-gray-700"
        >
          退出登录
        </button>
      </header>
      <main className="flex-1 overflow-auto">{children}</main>
    </div>
  );
}
