---
name: "bug-proofing"
description: "Adds production-grade error handling, logging, and bug management infrastructure to Python FastAPI + React/Next.js projects. Invoke when user asks to add error handling, logging, bug tracking, or to make project production-ready."
---

# Bug Proofing Skill

Adds comprehensive error handling, logging, and bug management infrastructure to a project. Covers backend (Python FastAPI), frontend (React/Next.js), and the connection between them.

## Detection Phase

First, analyze the project structure to understand:
1. **Backend framework**: FastAPI, Flask, Django, etc.
2. **Frontend framework**: Next.js, React, Vue, etc.
3. **Existing error handling**: any try-catch, logging, error boundaries
4. **Package manager**: pip, npm, pnpm, yarn
5. **Existing dependencies**: already installed logging/error libraries

## What This Skill Generates

### 1. Backend: Logging System

**Action**: Add a centralized logger module.

- Create `backend/logger.py` with:
  - **`logging.basicConfig`** with FileHandler + StreamHandler
  - Format: `%(asctime)s - %(name)s - %(levelname)s - %(message)s`
  - Log file path: `logs/app.log` (auto-create `logs/` dir)
  - `exc_info=True` on error-level logs

- Add to `.gitignore`: `logs/`, `*.log`

- **If the project already has logging**, enhance it (add file handler if missing, add rotation, etc.)

### 2. Backend: Global Exception Handler

**Action**: Register a global exception handler.

```python
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.critical(f"Unhandled exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error, please try again later"}
    )
```

Also add middleware to log all request/response metadata (method, path, status, duration).

### 3. Backend: Error Classification (Pattern from Meetily)

**Action**: Audit ALL existing exception handlers and reclassify them into 3 tiers:

| Tier | Type | Action | User Message |
|---|---|---|---|
| **Retryable** | Network timeout, API rate limit, DB lock | Log warning + auto retry (max 3) | "Temporary error, retrying..." |
| **Actionable** | Invalid API key, wrong file format, permission denied | Log info + tell user what to do | "Please check your API key" |
| **Fatal** | Disk full, config corruption, unhandled crash | Log critical + halt if needed | "System error, contact admin" |

**Pattern to follow**:

```python
# Instead of:
except Exception as e:
    raise HTTPException(status_code=500, detail=str(e))

# Use:
except requests.ConnectionError as e:
    logger.warning(f"Network timeout (retry {retry_count}): {e}")
    if retry_count < 3:
        return await retry()
    raise HTTPException(status_code=503, detail="Service temporarily unavailable")
except ValueError as e:
    logger.info(f"Bad request: {e}")
    raise HTTPException(status_code=400, detail=str(e))
except Exception as e:
    logger.critical(f"Unexpected error: {e}", exc_info=True)
    raise HTTPException(status_code=500, detail="Internal error")
```

### 4. Frontend: ErrorBoundary Component

**Action**: Create `components/ErrorBoundary.tsx`.

```tsx
'use client';

import React from 'react';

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
    console.error('[ErrorBoundary] Caught:', error, info);
  }

  render() {
    if (this.state.hasError) {
      return this.props.fallback || (
        <div className="p-4 border border-red-200 rounded bg-red-50">
          <h2 className="text-lg font-semibold text-red-700">Something went wrong</h2>
          <p className="text-red-600 text-sm mt-1">{this.state.error?.message}</p>
          <button
            onClick={() => this.setState({ hasError: false, error: null })}
            className="mt-2 px-3 py-1 bg-red-600 text-white rounded text-sm"
          >
            Try again
          </button>
        </div>
      );
    }
    return this.props.children;
  }
}
```

**Action**: Wrap root layout and key page components with ErrorBoundary.

### 5. Frontend: Global Error Listeners

**Action**: Add to root layout or `_app.tsx`.

```typescript
useEffect(() => {
  // Unhandled promise rejection
  const onRejection = (event: PromiseRejectionEvent) => {
    console.error('Unhandled rejection:', event.reason);
  };

  // Uncaught error
  const onError = (event: ErrorEvent) => {
    console.error('Uncaught error:', event.error);
  };

  window.addEventListener('unhandledrejection', onRejection);
  window.addEventListener('error', onError);

  return () => {
    window.removeEventListener('unhandledrejection', onRejection);
    window.removeEventListener('error', onError);
  };
}, []);
```

### 6. Frontend: API Layer Error Wrapping

**Action**: If the project uses fetch/axios directly, wrap them in a typed error handler.

```typescript
// lib/api-error.ts
export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public retryable: boolean = false
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

// Wrap fetch to consistently handle errors
export async function apiFetch<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    const retryable = res.status >= 500;
    throw new ApiError(
      body.detail || `Request failed (${res.status})`,
      res.status,
      retryable
    );
  }
  return res.json();
}
```

### 7. Frontend: Toast Integration

**Action**: If the project uses sonner/react-hot-toast/radix, integrate error notifications. If none found, install sonner.

```typescript
// Example with sonner
import { toast } from 'sonner';

// In ErrorBoundary or catch blocks:
// toast.error('Title', { description: 'Details' })
```

### 8. Harden Security

- Replace hardcoded default secrets with env-only config (no fallback)
- Remove `exc_info=True` from production error responses
- Sanitize error messages before showing to users
- If JWT: rotate secret key, check token expiration handling

## Implementation Order

Always implement in this order:

1. **Backend logger.py** (foundation - needed for all debugging)
2. **Backend global exception handler** (safety net)
3. **Backend error classification refactor** (upgrade existing handlers)
4. **Frontend ErrorBoundary** (component crash safety)
5. **Frontend global error listeners** (unhandled error safety)
6. **Frontend API error wrapper** (consistent error handling)
7. **Frontend toast integration** (user notification)
8. **Security hardening** (secrets access control)

## Verification

After implementation, verify:

- [ ] Backend starts without error
- [ ] A valid API call succeeds and is logged
- [ ] An invalid API call returns proper 4xx with user message
- [ ] A deliberate error returns 500 with generic message (not stack trace)
- [ ] Frontend renders without crash
- [ ] ErrorBoundary catches component crashes and shows fallback
- [ ] Toast notifications appear on API errors
- [ ] Log file is created with structured content
- [ ] No secrets are exposed in error responses or logs
