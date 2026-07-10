/**
 * API 错误处理工具模块
 * - ApiError 类：包含 HTTP 状态码(status) + 是否可重试(retryable)的可类型化错误
 * - apiFetch 函数：统一的 fetch 包装，自动判断 5xx 错误为可重试
 * - 规范化后端错误响应（detail 字段 → ApiError.message）
 * - 供所有前端 API 调用复用，替代裸 fetch/axios
 */

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public retryable: boolean = false
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export async function apiFetch<T>(
  url: string,
  options?: RequestInit
): Promise<T> {
  const res = await fetch(url, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const retryable = res.status >= 500;
    throw new ApiError(
      body.detail || `请求失败 (${res.status})`,
      res.status,
      retryable
    );
  }
  return res.json();
}
