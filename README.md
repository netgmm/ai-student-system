# AI 学生管理系统

基于 AI Agent 的全栈学生管理系统，支持自然语言对话操作数据库、RAG 文档检索、本地 OCR 图片识别批量导入学生。

## 技术栈

| 层级 | 技术 |
|------|------|
| 后端框架 | Python FastAPI + Uvicorn |
| 数据库 ORM | SQLAlchemy + SQLite |
| 前端 | Next.js 15 (App Router) + React 19 + TypeScript + TailwindCSS |
| AI 引擎 | OpenAI 兼容 API（Function Calling） |
| 流式输出 | SSE（AsyncGenerator 推送）+ flushSync 同步渲染 |
| RAG 向量库 | ChromaDB（本地持久化）+ text-embedding-3-small |
| OCR 识别 | EasyOCR（本地离线，无需 API） |
| 认证 | JWT（python-jose）+ bcrypt 密码加密 |
| 错误处理 | 全局异常兜底 + 三级错误分类 + ErrorBoundary + 结构化日志 |
| Toast 通知 | sonner（轻量级 toast 库） |

## 系统架构

```
用户浏览器 ──→ Next.js (port 3000) ──proxy──→ FastAPI (port 8000)
                      │                              │
                      │                    ┌─────────┼─────────┐
                      │                    │         │         │
                      │                 Agent    Tools    Knowledge
                      │               (AI对话)  (CRUD)   (RAG检索)
                      │                    │         │         │
                      │                    └────┬────┘         │
                      │                         │              │
                      │                    SQLite DB    ChromaDB
                      │                         │
                      │                    EasyOCR (本地)
                      │
               ┌──────┴──────┐
               │             │
          /chat (教师)   /admin (管理员)
          AI 对话界面    用户管理界面
          + 知识库面板
          + 图片导入面板
```

## 项目结构

```
ai-student-system/
├── backend/
│   ├── main.py               # FastAPI 入口 + 所有 API 路由
│   ├── config.py             # 环境变量配置（.env 读取）
│   ├── database.py           # SQLAlchemy 引擎 + Session 工厂
│   ├── models.py             # 数据模型：User / Student / Course / Score
│   ├── schemas.py            # Pydantic 认证请求/响应模型
│   ├── auth.py               # 认证路由：注册 / 登录 / 当前用户
│   ├── dependencies.py       # JWT 依赖注入（get_current_user）
│   ├── tools.py              # 业务工具函数（CRUD + 权限校验 + 批量导入）
│   ├── agent.py              # AI Agent 核心：Function Calling + SSE 流式
│   ├── knowledge.py          # RAG 知识库：文档解析 + 向量化 + 检索
│   ├── ocr.py                # 本地 OCR：EasyOCR 中文姓名识别
│   ├── logger.py             # 结构化日志：RotatingFileHandler + StreamHandler
│   └── requirements.txt
├── frontend/
│   ├── app/
│   │   ├── layout.tsx        # 根布局（挂载 AppProviders）
│   │   ├── page.tsx          # 首页 → 清除认证 → 跳转登录
│   │   ├── login/page.tsx    # 登录页面
│   │   ├── chat/page.tsx     # AI 对话页 + KnowledgePanel + OcrPanel
│   │   └── admin/
│   │       ├── layout.tsx    # 管理员布局（含角色守卫）
│   │       └── users/page.tsx # 用户管理 CRUD 页面
│   ├── src/
│   │   ├── components/
│   │   │   ├── ErrorBoundary.tsx  # React 错误边界：捕获渲染崩溃 + 友好回退
│   │   │   └── AppProviders.tsx   # 全局 Provider：ErrorBoundary + 全局错误监听 + Toaster
│   │   ├── hooks/
│   │   │   └── useChat.ts    # SSE 流式聊天 Hook（支持中止 + flushSync 逐字渲染）
│   │   └── lib/
│   │       ├── auth.ts       # Token / 角色管理工具
│   │       └── api-error.ts  # ApiError 类 + apiFetch 统一请求包装
│   ├── middleware.ts          # Next.js Cookie 路由守卫
│   ├── next.config.ts         # API 代理 + devIndicators 禁用
│   └── package.json
├── .trae/
│   └── skills/
│       └── bug-proofing/               # bug-proofing 技能定义
├── logs/                                # 运行时日志目录
├── data/                      # 运行时生成（知识库存储）
│   ├── chroma_db/             # ChromaDB 向量数据库文件
│   └── *.xlsx / *.pdf         # 用户上传的文档
├── student.db                 # SQLite 数据库文件（运行时生成）
├── .env.example               # 环境变量模板
├── .gitignore
└── README.md
```

## 核心功能

### 1. Agent 智能对话（SSE 流式输出）

系统内置 AI Agent，支持 Function Calling 自动调用后端工具。Agent 根据用户角色绑定不同工具集：

- **管理员（admin）**：13 个工具（4 个用户管理 + 9 个共享工具）
- **教师（teacher）**：9 个共享工具

Agent 工作流：
1. 用户输入自然语言 → Agent 分析意图
2. LLM 决定调用哪个工具 → 自动执行
3. 危险操作（删除学生、录入成绩）需用户二次确认
4. 结果通过 SSE 逐字流式返回前端，配合 `flushSync` 实现真正的逐字打字效果

### 2. RAG 知识库检索

支持上传 Excel 成绩表、PDF 试卷、TXT/CSV 文件，自动向量化索引后可通过对话检索。

| 文件格式 | 用途 | 解析方式 |
|---------|------|---------|
| .xlsx / .xls | 成绩表 | openpyxl 逐行解析为表格文本 |
| .pdf | 试卷/规章制度 | PyPDF2 逐页提取文字 |
| .txt / .csv | 纯文本数据 | UTF-8 直接读取 |

分析输出模板：
- **成绩分析**：最高分 / 最低分 / 平均分 / 及格率 + 异常标注
- **学生情况**：进步最大 / 退步明显 / 单科偏弱 分类
- **制度问答**：引用原文 + 注明来源章节
- **排名对比**：横向对比多份成绩单 + 趋势标注

### 3. 本地 OCR 图片识别导入

教师可拍照上传学生名单/座位表/花名册图片，本地 EasyOCR 自动识别图片中所有人的中文姓名，无需任何外部 API。

核心技术：
- **EasyOCR** 离线中文识别（ch_sim）+ 英文辅助（en）
- 智能姓名提取：按位置排序 → 去重 → 过滤科目标题等非姓名词（如"语文""数学""姓名"）
- 班级信息提取：正则匹配（高三1班、高一年级 等）

完整工作流：
1. **上传图片**（JPG/PNG/WebP，支持拖拽）
2. **本地 OCR 识别**（2-5 秒，完全离线）
3. **编辑校对**（表格中可修改姓名/班级/学号，删除误识别项，设置默认班级）
4. **批量导入**（一键导入数据库，自动去重，显示成功/跳过/失败明细）

### 4. 角色权限体系

| 角色 | 聊天界面 | 管理员页面 | 可见学生 | 可用工具 |
|------|---------|-----------|---------|---------|
| admin | 跳转到 /admin | ✅ CRUD 用户 | 所有学生 | 13 个 |
| teacher | ✅ AI 对话 | 跳转到 /chat | 仅自己录入 | 9 个 |

权限校验分两层：
1. **FastAPI 依赖层**（粗粒度）：`require_admin` → 403
2. **Tools 函数层**（细粒度）：教师只能操作自己创建的学生

### 5. 用户管理

管理员可对系统用户进行完整 CRUD：
- 查看用户列表（ID / 用户名 / 角色）
- 创建新用户（指定角色）
- 修改用户角色（行内下拉框切换）
- 删除用户（二次确认）

### 6. 批量导入学生

支持两种方式批量导入：
- **图片 OCR 导入**：拍照 → 识别 → 编辑 → 导入
- **对话式导入**：通过 AI 对话直接批量录入（如"添加张三李四王五，计算机班，学号从1开始"）

导入时自动处理去重（按学号+班级姓名双重检查）、未填写学号时自动生成唯一编号。

### 7. 生产级错误处理基础设施

项目已集成完整的三层错误处理体系：

**后端 - 三层防御：**

```
全局异常兜底（Exception Handler）
    └─→ 未处理异常 → 统一返回 "服务器内部错误"（不暴露堆栈）
请求日志中间件
    └─→ 记录每个请求的方法、路径、状态码、耗时
三级错误分类
    ├─ Retryable（可重试）：网络超时、限流 → WARNING + 自动重试
    ├─ Actionable（可操作的）：参数错误、权限不足 → INFO + 返回具体原因
    └─ Fatal（致命的）：未知异常 → CRITICAL + 通用错误消息
结构化日志（logger.py）
    └─→ RotatingFileHandler（10MB/5备份）+ StreamHandler 双输出
    └─→ 替换所有 traceback.print_exc() → logger.critical(exc_info=True)
```

**前端 - 三层防御：**

```
ErrorBoundary（组件级）
    └─→ 包裹根布局，捕获 React 渲染崩溃 → 友好 fallback UI
全局错误监听器
    ├─→ unhandledrejection：捕获未处理的 Promise 异常
    └─→ window.onerror：捕获未 catch 的运行时错误
API 层统一包装（api-error.ts）
    ├─→ ApiError 类：含 status + retryable 标记
    └─→ apiFetch 函数：统一 fetch 封装，5xx → 可重试
Toast 通知（sonner）
    └─→ 顶部居中彩色 Toast，用户可感知错误
```

**安全加固：**
- SECRET_KEY 不再有硬编码默认值，必须通过 `.env` 设置
- 生产环境错误响应不再暴露内部堆栈信息
- 日志目录 `logs/` 已加入 `.gitignore`

## 快速启动

### 1. 配置环境变量

```bash
cp .env.example .env
```

编辑 `.env`，填入 API Key 和 SECRET_KEY：

```env
SECRET_KEY=your-random-secret-key-at-least-32-chars
OPENAI_API_KEY=sk-your-api-key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o
```

> ⚠️ **SECRET_KEY 必须设置**，不再有默认值。建议使用随机生成的 32+ 位密钥。

### 2. 安装后端依赖

```bash
cd ai-student-system
pip install -r backend/requirements.txt
```

### 3. 安装 OCR 依赖（图片识别功能）

```bash
pip install easyocr
```

> 首次运行时会自动下载中文识别模型（约 100MB），之后离线秒级完成。

### 4. 启动后端

```bash
# 在项目根目录 ai-student-system/ 下运行
uvicorn backend.main:app --reload --port 8000
```

> 必须从项目根目录运行，因为代码中使用 `from backend.xxx import ...` 的导入路径。

### 5. 启动前端

```bash
cd frontend
npm install
npm run dev
```

### 6. 访问系统

| 服务 | 地址 |
|------|------|
| 前端界面 | http://localhost:3000 |
| API 文档 (Swagger) | http://localhost:8000/docs |

### 默认账号

| 用户名 | 密码 | 角色 | 登录后跳转 |
|--------|------|------|-----------|
| admin | 123456 | 管理员 | /admin/users |
| teacher | 123456 | 教师 | /chat |

> 首次启动时自动创建默认账号（密码使用 bcrypt 加密存储）。

## API 接口总览

### 认证接口

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| POST | /api/auth/register | 公开 | 注册新用户 |
| POST | /api/auth/login | 公开 | 登录，返回 JWT + 角色 |
| GET | /api/auth/me | 登录 | 获取当前用户信息 |

### 管理员接口

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | /api/admin/users | admin | 获取所有用户列表 |
| POST | /api/admin/users | admin | 创建新用户 |
| DELETE | /api/admin/users/{user_id} | admin | 删除用户 |
| PUT | /api/admin/users/role | admin | 修改用户角色 |

### AI 对话接口

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| POST | /api/chat | 登录 | SSE 流式对话（Function Calling） |
| POST | /api/chat/confirm | 登录 | 确认执行危险操作 |

### 知识库接口

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| GET | /api/knowledge/documents | 登录 | 获取已索引文档列表 |
| GET | /api/knowledge/files | 登录 | 获取已上传文件列表 |
| POST | /api/knowledge/upload | 登录 | 上传文档（xlsx/pdf/txt/csv） |
| DELETE | /api/knowledge/files/{filename} | 登录 | 删除文档及索引 |

### 图片 OCR 接口

| 方法 | 路径 | 权限 | 说明 |
|------|------|------|------|
| POST | /api/ocr/recognize | 登录 | 上传图片，EasyOCR 本地识别姓名 |
| POST | /api/ocr/import | 登录 | 批量导入识别结果到数据库 |

## AI 工具完整列表

### 管理员专属工具（仅 admin）

| 工具名 | 功能 |
|--------|------|
| list_users | 列出所有系统用户 |
| create_user | 创建新用户（密码自动加密） |
| delete_user | 删除指定用户（禁止自删） |
| update_user_role | 修改用户角色 |

### 共享工具（admin + teacher 通用）

| 工具名 | 功能 | 权限约束 |
|--------|------|---------|
| add_student | 新增学生 | created_by 自动设为当前用户 |
| delete_student | 删除学生 | 教师只能删自己录入的，需二次确认 |
| list_students | 列出学生列表 | 教师只能看自己录入的，支持按班级过滤 |
| list_classes | 列出所有班级 | 教师只能看自己的班级 |
| query_scores | 查询学生成绩 | 教师只能查自己学生的，支持姓名/ID 查询 |
| add_or_update_score | 录入或更新成绩 | 需二次确认后写入 |
| get_class_rank | 获取班级排名 | 按平均分降序排列 |
| search_documents | RAG 文档检索 | 在已上传文档中搜索 |
| batch_import_students | 批量导入学生 | 自动去重 + 生成学号 |

## 数据模型

```
User (用户)
  ├── id: UUID string
  ├── username: 唯一索引
  ├── password_hash: bcrypt
  └── role: admin / teacher

Student (学生)
  ├── id: UUID string
  ├── name: 姓名
  ├── class_name: 班级
  ├── student_no: 学号（唯一）
  └── created_by → User.id

Course (课程)
  ├── id: UUID string
  ├── name: 课程名（唯一）
  └── credit: 学分

Score (成绩)
  ├── student_id → Student.id
  ├── course_id → Course.id
  ├── score: 0-100
  ├── semester: 如 2025-2026-1
  └── created_by → User.id
```

## 前端页面说明

| 页面 | 路径 | 功能 |
|------|------|------|
| 首页 | `/` | 清除认证状态，重定向到登录页 |
| 登录 | `/login` | JWT 登录，自动按角色跳转 |
| AI 对话 | `/chat` | 教师专属：AI 对话、知识库管理、图片 OCR 导入 |
| 用户管理 | `/admin/users` | 管理员专属：用户 CRUD |

## 前端路由守卫

- `middleware.ts`：检查 `/chat` 和 `/admin` 路径的 Cookie Token，未登录重定向到 `/login`
- `app/admin/layout.tsx`：检查 localStorage 角色，非 admin 跳转 `/chat`
- `app/chat/page.tsx`：检查 localStorage 角色，admin 跳转 `/admin/users`

## 环境变量

| 变量 | 默认值 | 说明 |
|------|--------|------|
| DATABASE_URL | sqlite:///./student.db | SQLite 数据库路径 |
| SECRET_KEY | （必填，无默认值） | JWT 签名密钥，至少 32 字符 |
| ALGORITHM | HS256 | JWT 签名算法 |
| ACCESS_TOKEN_EXPIRE_MINUTES | 60 | Token 过期时间（分钟） |
| OPENAI_API_KEY | (必填) | OpenAI API 密钥 |
| OPENAI_BASE_URL | https://api.openai.com/v1 | API 地址（支持兼容服务如 DeepSeek） |
| OPENAI_MODEL | gpt-4o | 对话模型（需支持 Function Calling） |

> 对话用 OpenAI 兼容 API（支持 DeepSeek 等），图片 OCR 为本地 EasyOCR，不需要 Vision API。

## 注意事项

1. **图片 OCR** 使用 EasyOCR 本地识别，首次需下载模型（~100MB），之后完全离线
2. **RAG 知识库** 使用 text-embedding-3-small 做向量化，需要 API Key 有 embedding 权限
3. **SQLite** 不支持并发写入，多用户同时操作时可能出现数据库锁
4. **bcrypt==4.0.1** 必须固定此版本，更高版本与 passlib 不兼容
5. **启动后端** 必须在项目根目录 `ai-student-system/` 运行
6. **流式输出** 前端使用 `flushSync` 强制同步渲染确保逐字打字效果
7. **前端 Next.js 开发指示器** 已通过 `devIndicators: false` 禁用
