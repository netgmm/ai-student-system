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
