/**
 * Next.js 路由守卫中间件
 * - 拦截 /chat 和 /admin 路径的请求
 * - 从 Cookie 中读取 access_token，为空则重定向到 /login
 * - 服务端生效（Edge Runtime），在页面渲染前完成鉴权
 */

import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

export function middleware(request: NextRequest) {
  const { pathname } = request.nextUrl;

  if (pathname.startsWith("/chat") || pathname.startsWith("/admin")) {
    const token = request.cookies.get("access_token")?.value;
    if (!token) {
      const loginUrl = new URL("/login", request.url);
      return NextResponse.redirect(loginUrl);
    }
  }

  return NextResponse.next();
}

export const config = {
  matcher: ["/chat/:path*", "/admin/:path*"],
};
