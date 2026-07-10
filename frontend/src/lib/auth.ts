/**
 * 前端认证管理工具模块
 * - 登录后同时存入 localStorage（JS 读取）和 Cookie（middleware 校验）
 * - saveAuth：登录成功后保存 token + username + role
 * - clearAuth：退出登录时清理所有认证数据
 * - getToken/getUsername/getRole：运行时读取认证状态
 * - isAdmin/isAuthenticated：角色和登录状态判断
 * - 支持 SSR 安全（typeof window 检查）
 */

const TOKEN_KEY = "access_token";
const USERNAME_KEY = "username";
const ROLE_KEY = "role";

export interface AuthData {
  access_token: string;
  username: string;
  role: string;
}

function setCookie(name: string, value: string, days: number = 7): void {
  if (typeof document === "undefined") return;
  const expires = new Date(Date.now() + days * 86400000).toUTCString();
  document.cookie = `${name}=${encodeURIComponent(value)};expires=${expires};path=/;SameSite=Lax`;
}

function removeCookie(name: string): void {
  if (typeof document === "undefined") return;
  document.cookie = `${name}=;expires=Thu, 01 Jan 1970 00:00:00 UTC;path=/`;
}

export function saveAuth(data: AuthData): void {
  localStorage.setItem(TOKEN_KEY, data.access_token);
  localStorage.setItem(USERNAME_KEY, data.username);
  localStorage.setItem(ROLE_KEY, data.role);
  setCookie(TOKEN_KEY, data.access_token);
  setCookie(ROLE_KEY, data.role);
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(TOKEN_KEY);
}

export function getUsername(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(USERNAME_KEY);
}

export function getRole(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(ROLE_KEY);
}

export function isAdmin(): boolean {
  return getRole() === "admin";
}

export function clearAuth(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USERNAME_KEY);
  localStorage.removeItem(ROLE_KEY);
  removeCookie(TOKEN_KEY);
  removeCookie(ROLE_KEY);
}

export function isAuthenticated(): boolean {
  return !!getToken();
}
