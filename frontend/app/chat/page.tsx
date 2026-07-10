/**
 * AI 对话主页面 —— 教师的工作台
 * - 使用 useChat Hook 与后端 Agent 进行 SSE 流式对话
 * - 左侧：聊天窗口（消息列表 + 输入框 + 确认操作按钮）
 * - 右侧：功能面板（KnowledgePanel 知识库管理 + OcrPanel 图片导入）
 * - ReactMarkdown 渲染 AI 回复，支持 Markdown 格式
 * - admin 角色访问时自动重定向到 /admin/users
 */

"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { useRouter } from "next/navigation";
import ReactMarkdown from "react-markdown";
import { useChat, ChatMessage } from "@/hooks/useChat";
import { getUsername, getRole, isAdmin, clearAuth, getToken } from "@/lib/auth";

interface DocInfo {
  filename: string;
  chunks: number;
}

export default function ChatPage() {
  const router = useRouter();
  const { messages, sendMessage, confirmAction, stopGeneration, isLoading, isStreaming } = useChat();
  const [input, setInput] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const username = getUsername();
  const role = getRole();

  useEffect(() => {
    if (!username || !role) { clearAuth(); router.replace("/login"); return; }
    if (isAdmin()) { router.replace("/admin/users"); }
  }, [username, role, router]);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSend = async () => {
    if (!input.trim() || isLoading) return;
    const text = input;
    setInput("");
    await sendMessage(text);
    inputRef.current?.focus();
  };

  return (
    <div className="flex h-screen flex-col bg-slate-50">
      <header className="flex shrink-0 items-center justify-between border-b border-slate-200 bg-white px-5 py-3">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-violet-500 to-indigo-600 shadow shadow-indigo-200">
            <svg className="h-5 w-5 text-white" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
            </svg>
          </div>
          <div>
            <h1 className="text-sm font-semibold text-slate-800">AI 学生管理系统</h1>
            {username && (
              <p className="text-xs text-slate-400">
                {username}
                <span className="ml-1.5 inline-block rounded bg-indigo-50 px-1.5 py-0.5 text-[10px] font-medium text-indigo-600">
                  {role === "teacher" ? "教师" : role}
                </span>
              </p>
            )}
          </div>
        </div>
        <div className="flex items-center gap-1.5">
          <KnowledgePanel />
          <OcrPanel />
          <button
            onClick={() => { clearAuth(); router.replace("/login"); }}
            className="rounded-lg px-3 py-1.5 text-xs text-slate-400 transition hover:bg-slate-100 hover:text-slate-600"
          >
            退出
          </button>
        </div>
      </header>

      <div ref={containerRef} className="flex-1 overflow-y-auto">
        {messages.length === 0 ? (
          <WelcomeScreen onHintClick={(hint) => { setInput(hint); inputRef.current?.focus(); }} />
        ) : (
          <div className="mx-auto max-w-3xl px-4 py-6">
            {messages.map((msg, i) => (
              <MessageBubble
                key={msg.id}
                message={msg}
                onConfirm={confirmAction}
                isStreaming={isStreaming && i === messages.length - 1 && msg.role === "assistant"}
              />
            ))}
            <div ref={bottomRef} />
          </div>
        )}
      </div>

      <div className="shrink-0 border-t border-slate-200 bg-white px-4 py-3">
        <div className="mx-auto flex max-w-3xl items-end gap-2">
          <div className="flex-1 rounded-2xl border border-slate-200 bg-white shadow-sm transition focus-within:border-indigo-300 focus-within:ring-2 focus-within:ring-indigo-100">
            <input
              ref={inputRef}
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); handleSend(); } }}
              placeholder="输入消息..."
              disabled={isLoading}
              className="w-full bg-transparent px-4 py-2.5 text-sm text-slate-800 placeholder-slate-400 outline-none disabled:cursor-not-allowed disabled:opacity-50"
            />
          </div>
          {isLoading ? (
            <button
              onClick={stopGeneration}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-red-500 text-white shadow shadow-red-200 transition hover:bg-red-600"
              title="停止生成"
            >
              <svg className="h-4 w-4" fill="currentColor" viewBox="0 0 24 24">
                <rect x="6" y="6" width="12" height="12" rx="1" />
              </svg>
            </button>
          ) : (
            <button
              onClick={handleSend}
              disabled={!input.trim()}
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-violet-500 text-white shadow shadow-indigo-200 transition hover:from-indigo-600 hover:to-violet-600 disabled:cursor-not-allowed disabled:opacity-40"
            >
              <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2.2}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M6 12L3.269 3.126A59.768 59.768 0 0121.485 12 59.77 59.77 0 013.27 20.876L5.999 12zm0 0h7.5" />
              </svg>
            </button>
          )}
        </div>
        <p className="mt-1.5 text-center text-[10px] text-slate-400">AI 学生管理系统 · 输入问题或指令，AI 将自动调用系统工具</p>
      </div>
    </div>
  );
}

function WelcomeScreen({ onHintClick }: { onHintClick: (hint: string) => void }) {
  const hints = [
    { icon: "🔍", text: "帮我查询张三的成绩" },
    { icon: "📊", text: "查看计算机班的班级排名" },
    { icon: "📋", text: "列出所有学生" },
    { icon: "➕", text: "添加学生：张三，计算机班，学号 001" },
    { icon: "📝", text: "给李四录入语文成绩 90 分" },
    { icon: "📚", text: "分析这份成绩表" },
  ];

  return (
    <div className="flex h-full flex-col items-center justify-center px-4">
      <div className="mb-6 flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-100 to-violet-100 ring-1 ring-indigo-100">
        <svg className="h-8 w-8 text-indigo-400" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M9.813 15.904L9 18.75l-.813-2.846a4.5 4.5 0 00-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 003.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 003.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 00-3.09 3.09z" />
        </svg>
      </div>
      <h2 className="text-xl font-semibold text-slate-800">你好，我是 AI 学生管理系统</h2>
      <p className="mt-1.5 text-sm text-slate-500">可以帮你管理学生信息、查询成绩、分析文档、批量导入等</p>
      <div className="mt-6 grid max-w-lg grid-cols-2 gap-2">
        {hints.map((hint) => (
          <button
            key={hint.text}
            onClick={() => onHintClick(hint.text.slice(0, -1))}
            className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3.5 py-2.5 text-left text-xs text-slate-600 shadow-sm transition hover:border-indigo-200 hover:bg-indigo-50/50 hover:text-indigo-700"
          >
            <span className="text-sm">{hint.icon}</span>
            <span>{hint.text}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function MessageBubble({
  message,
  onConfirm,
  isStreaming,
}: {
  message: ChatMessage;
  onConfirm: (d: Record<string, unknown>) => Promise<void>;
  isStreaming: boolean;
}) {
  const [confirming, setConfirming] = useState(false);
  const isUser = message.role === "user";
  const hasContent = message.content.trim().length > 0;

  if (message.role === "system") {
    return (
      <div className="mb-3 flex justify-center">
        <span className="rounded-full bg-emerald-50 px-3 py-1 text-xs font-medium text-emerald-700">{message.content}</span>
      </div>
    );
  }

  return (
    <div className={`mb-4 flex gap-3 ${isUser ? "flex-row-reverse" : "flex-row"}`}>
      <div
        className={`mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold text-white ${
          isUser ? "bg-gradient-to-br from-indigo-500 to-indigo-600" : "bg-gradient-to-br from-emerald-500 to-teal-600"
        }`}
      >
        {isUser ? "我" : "AI"}
      </div>

      <div className={`max-w-[80%] ${isUser ? "flex flex-col items-end" : "flex flex-col items-start"}`}>
        <div
          className={`rounded-2xl px-4 py-2.5 text-sm leading-relaxed ${
            isUser
              ? "rounded-tr-md bg-indigo-600 text-white shadow-sm"
              : "rounded-tl-md border border-slate-100 bg-white text-slate-800 shadow-sm"
          }`}
        >
          {isUser ? (
            <p className="whitespace-pre-wrap break-words">{message.content}</p>
          ) : hasContent ? (
            <MarkdownContent content={message.content} />
          ) : (
            <span className="text-slate-400 italic">思考中...</span>
          )}

          {isStreaming && hasContent && (
            <span className="ml-0.5 inline-block h-4 w-0.5 animate-pulse rounded-full bg-indigo-500 align-middle" />
          )}

          {message.confirmData && (
            <ConfirmBlock data={message.confirmData} confirming={confirming} onConfirm={async () => {
              setConfirming(true);
              await onConfirm(message.confirmData!);
              setConfirming(false);
            }} />
          )}
        </div>
      </div>
    </div>
  );
}

function ConfirmBlock({
  data,
  confirming,
  onConfirm,
}: {
  data: Record<string, unknown>;
  confirming: boolean;
  onConfirm: () => Promise<void>;
}) {
  const info = typeof data === "object" ? data : {};
  const entries = Object.entries(info).filter(
    ([k]) => k !== "need_confirm" && k !== "action" && k !== "course_exists" && k !== "need_create_course"
  );
  const isUpdate = info.action === "update";

  return (
    <div className="mt-3 border-t border-amber-200 pt-3">
      <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-amber-700">
        <svg className="h-3.5 w-3.5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M12 9v3.75m-9.303 3.376c-.866 1.5.217 3.374 1.948 3.374h14.71c1.73 0 2.813-1.874 1.948-3.374L13.949 3.378c-.866-1.5-3.032-1.5-3.898 0L2.697 16.126zM12 15.75h.007v.008H12v-.008z" />
        </svg>
        请确认以下操作
      </div>
      <div className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-slate-700 space-y-1">
        {entries.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4">
            <span className="text-slate-500">{k === "student_name" ? "学生" : k === "course_name" ? "课程" : k === "score" ? "分数" : k === "semester" ? "学期" : k === "old_score" ? "原分数" : k}</span>
            <span className="font-medium text-slate-800">{String(v)}</span>
          </div>
        ))}
      </div>
      <button
        onClick={onConfirm}
        disabled={confirming}
        className="w-full rounded-lg bg-gradient-to-r from-emerald-500 to-green-600 py-2 text-xs font-medium text-white shadow shadow-emerald-200 transition hover:from-emerald-600 hover:to-green-700 disabled:opacity-50"
      >
        {confirming ? "执行中..." : isUpdate ? "确认更新成绩" : "确认执行"}
      </button>
    </div>
  );
}

function MarkdownContent({ content }: { content: string }) {
  if (!content) return null;

  return (
    <div className="prose prose-sm max-w-none break-words prose-headings:text-slate-900 prose-a:text-indigo-600 prose-strong:text-slate-900 prose-code:text-indigo-600">
      <ReactMarkdown
        components={{
          p: ({ children }) => <p className="mb-1.5 last:mb-0">{children}</p>,
          code: ({ inline, children, ...props }: { inline?: boolean; children?: React.ReactNode } & React.HTMLAttributes<HTMLElement>) =>
            inline ? (
              <code className="rounded bg-slate-100 px-1 py-0.5 text-xs font-medium text-rose-600" {...props}>{children}</code>
            ) : (
              <pre className="my-2 overflow-x-auto rounded-lg bg-slate-900 p-3"><code className="text-xs text-slate-100" {...props}>{children}</code></pre>
            ),
          ul: ({ children }) => <ul className="mb-1.5 list-disc space-y-0.5 pl-5 last:mb-0">{children}</ul>,
          ol: ({ children }) => <ol className="mb-1.5 list-decimal space-y-0.5 pl-5 last:mb-0">{children}</ol>,
          li: ({ children }) => <li>{children}</li>,
          table: ({ children }) => (
            <div className="my-2 overflow-hidden rounded-lg border border-slate-200">
              <table className="min-w-full text-xs">{children}</table>
            </div>
          ),
          thead: ({ children }) => <thead className="bg-slate-50">{children}</thead>,
          th: ({ children }) => <th className="border-b border-slate-200 px-3 py-2 text-left font-semibold text-slate-600">{children}</th>,
          td: ({ children }) => <td className="border-b border-slate-100 px-3 py-2 text-slate-700">{children}</td>,
          h1: ({ children }) => <h1 className="mb-1.5 mt-3 text-base font-bold">{children}</h1>,
          h2: ({ children }) => <h2 className="mb-1 mt-2.5 text-sm font-bold">{children}</h2>,
          h3: ({ children }) => <h3 className="mb-1 mt-2 text-sm font-semibold">{children}</h3>,
          blockquote: ({ children }) => <blockquote className="my-1.5 border-l-3 border-indigo-300 pl-3 italic text-slate-500">{children}</blockquote>,
          hr: () => <hr className="my-3 border-slate-200" />,
          strong: ({ children }) => <strong className="font-semibold text-slate-900">{children}</strong>,
          em: ({ children }) => <em className="italic text-slate-500">{children}</em>,
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}

/* ==================== KnowledgePanel ==================== */

function KnowledgePanel() {
  const [open, setOpen] = useState(false);
  const [docs, setDocs] = useState<DocInfo[]>([]);
  const [uploading, setUploading] = useState(false);
  const [uploadMsg, setUploadMsg] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  const fetchDocs = useCallback(async () => {
    const token = getToken();
    try {
      const res = await fetch("/api/knowledge/documents", { headers: { Authorization: `Bearer ${token}` } });
      if (res.ok) setDocs(await res.json());
    } catch { /* ignore */ }
  }, []);

  useEffect(() => { if (open) fetchDocs(); }, [open, fetchDocs]);

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg("");
    const formData = new FormData();
    formData.append("file", file);
    const token = getToken();
    try {
      const res = await fetch("/api/knowledge/upload", { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: formData });
      const data = await res.json();
      if (data.success) { setUploadMsg(`✅ ${data.filename} (${data.chunks} 片段已索引)`); fetchDocs(); }
      else { setUploadMsg(`❌ ${data.error}`); }
    } catch { setUploadMsg("❌ 上传失败"); }
    finally { setUploading(false); if (fileRef.current) fileRef.current.value = ""; }
  };

  const handleDelete = async (filename: string) => {
    const token = getToken();
    await fetch(`/api/knowledge/files/${encodeURIComponent(filename)}`, { method: "DELETE", headers: { Authorization: `Bearer ${token}` } });
    fetchDocs();
  };

  return (
    <div className="relative">
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs text-slate-500 transition hover:bg-slate-100"
      >
        <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M19.5 14.25v-2.625a3.375 3.375 0 00-3.375-3.375h-1.5A1.125 1.125 0 0113.5 7.125v-1.5a3.375 3.375 0 00-3.375-3.375H8.25m6.75 12l-3-3m0 0l-3 3m3-3v6m-1.5-15H5.625c-.621 0-1.125.504-1.125 1.125v17.25c0 .621.504 1.125 1.125 1.125h12.75c.621 0 1.125-.504 1.125-1.125V11.25a9 9 0 00-9-9z" />
        </svg>
        知识库
        {docs.length > 0 && <span className="ml-0.5 rounded-full bg-indigo-100 px-1.5 py-0.5 text-[10px] font-medium text-indigo-600">{docs.length}</span>}
      </button>

      {open && (
        <div className="absolute right-0 top-full mt-2 w-72 rounded-2xl border border-slate-200 bg-white p-4 shadow-xl z-50">
          <h3 className="mb-3 text-xs font-semibold text-slate-700 flex items-center gap-1.5">
            <svg className="h-3.5 w-3.5 text-indigo-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M20.25 7.5l-.625 10.632a2.25 2.25 0 01-2.247 2.118H6.622a2.25 2.25 0 01-2.247-2.118L3.75 7.5m8.25 3v6.75m0 0l-3-3m3 3l3-3M3.375 7.5h17.25c.621 0 1.125-.504 1.125-1.125v-1.5c0-.621-.504-1.125-1.125-1.125H3.375c-.621 0-1.125.504-1.125 1.125v1.5c0 .621.504 1.125 1.125 1.125z" />
            </svg>
            知识库文档
          </h3>

          <label className="mb-3 flex cursor-pointer items-center justify-center gap-1.5 rounded-xl border-2 border-dashed border-slate-200 px-3 py-2.5 text-xs text-slate-500 transition hover:border-indigo-300 hover:text-indigo-600">
            <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M12 4.5v15m7.5-7.5h-15" /></svg>
            {uploading ? "上传中..." : "上传文档（Excel/PDF/TXT）"}
            <input ref={fileRef} type="file" accept=".xlsx,.xls,.pdf,.txt,.csv" onChange={handleUpload} className="hidden" disabled={uploading} />
          </label>

          {uploadMsg && <p className="mb-2 text-xs text-slate-600">{uploadMsg}</p>}

          {docs.length === 0 ? (
            <p className="py-2 text-center text-xs text-slate-400">暂无文档，上传成绩表或制度文件</p>
          ) : (
            <div className="max-h-40 space-y-1 overflow-y-auto">
              {docs.map((d) => (
                <div key={d.filename} className="flex items-center justify-between rounded-lg bg-slate-50 px-2.5 py-1.5 text-xs">
                  <span className="truncate text-slate-700">{d.filename}</span>
                  <button onClick={() => handleDelete(d.filename)} className="ml-2 shrink-0 text-slate-300 hover:text-red-500 transition">×</button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

/* ==================== OcrPanel ==================== */

interface OcrName {
  name: string;
  class_name: string;
  student_no: string;
  class_hint?: string;
}

function OcrPanel() {
  const [open, setOpen] = useState(false);
  const [step, setStep] = useState<"upload" | "recognizing" | "edit" | "importing" | "done">("upload");
  const [previewUrl, setPreviewUrl] = useState("");
  const [names, setNames] = useState<OcrName[]>([]);
  const [classHint, setClassHint] = useState("");
  const [defaultClass, setDefaultClass] = useState("");
  const [importResult, setImportResult] = useState<Record<string, unknown> | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);
  const selectedFileRef = useRef<File | null>(null);
  const dropRef = useRef<HTMLDivElement>(null);
  const [dragOver, setDragOver] = useState(false);

  const reset = () => {
    setStep("upload");
    setPreviewUrl("");
    setNames([]);
    setClassHint("");
    setDefaultClass("");
    setImportResult(null);
    setErrorMsg("");
    if (fileRef.current) fileRef.current.value = "";
    selectedFileRef.current = null;
  };

  const handleClose = () => { setOpen(false); reset(); };

  const handleFile = (file: File) => {
    const ext = file.name.split(".").pop()?.toLowerCase() || "";
    if (!["jpg", "jpeg", "png", "webp", "gif", "bmp"].includes(ext)) { setErrorMsg("不支持的格式，请上传 JPG/PNG/WebP 等图片"); return; }
    if (file.size > 10 * 1024 * 1024) { setErrorMsg("图片大小不能超过 10MB"); return; }
    setErrorMsg("");
    selectedFileRef.current = file;
    setPreviewUrl(URL.createObjectURL(file));
  };

  const handleDrop = (e: React.DragEvent) => { e.preventDefault(); setDragOver(false); const file = e.dataTransfer.files[0]; if (file) handleFile(file); };

  const handleRecognize = async () => {
    const file = selectedFileRef.current;
    if (!file) { setErrorMsg("请先选择图片"); return; }
    setStep("recognizing"); setErrorMsg("");
    const formData = new FormData(); formData.append("file", file);
    const token = getToken();
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), 120000);
    try {
      const res = await fetch("/api/ocr/recognize", { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: formData, signal: controller.signal });
      clearTimeout(timeoutId);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "识别失败");
      if (data.message) { setErrorMsg(data.message); setStep("upload"); return; }
      const recognized: OcrName[] = (data.names || []).map((n: Record<string, string>) => ({ name: n.name || "", class_name: n.class_name || n.class_hint || "", student_no: n.student_no || "", class_hint: n.class_hint || "" }));
      const hint = data.class_hint || "";
      setNames(recognized); setClassHint(hint); setDefaultClass(hint); setStep("edit");
    } catch (err: unknown) {
      clearTimeout(timeoutId);
      setErrorMsg(err instanceof DOMException && err.name === "AbortError" ? "识别超时" : err instanceof Error ? err.message : "识别失败");
      setStep("upload");
    }
  };

  const updateName = (idx: number, field: keyof OcrName, value: string) => { setNames((prev) => prev.map((n, i) => (i === idx ? { ...n, [field]: value } : n))); };
  const removeName = (idx: number) => { setNames((prev) => prev.filter((_, i) => i !== idx)); };

  const handleImport = async () => {
    const valid = names.filter((n) => n.name.trim() && n.class_name.trim());
    if (valid.length === 0) { setErrorMsg("没有可导入的数据"); return; }
    setStep("importing"); setErrorMsg("");
    const token = getToken();
    try {
      const res = await fetch("/api/ocr/import", { method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` }, body: JSON.stringify({ names: valid, default_class: defaultClass }) });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "导入失败");
      setImportResult(data); setStep("done");
    } catch (err: unknown) { setErrorMsg(err instanceof Error ? err.message : "导入失败"); setStep("edit"); }
  };

  return (
    <div className="relative">
      <button onClick={() => setOpen(!open)} className="flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-xs text-slate-500 transition hover:bg-slate-100" title="图片识别导入学生">
        <svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1.8}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M6.827 6.175A2.31 2.31 0 015.186 7.23c-.38.054-.757.112-1.134.175C2.999 7.58 2.25 8.507 2.25 9.574V18a2.25 2.25 0 002.25 2.25h15A2.25 2.25 0 0021.75 18V9.574c0-1.067-.75-1.994-1.802-2.169a47.865 47.865 0 00-1.134-.175 2.31 2.31 0 01-1.64-1.055l-.822-1.316a2.192 2.192 0 00-1.736-1.039 48.774 48.774 0 00-5.232 0 2.192 2.192 0 00-1.736 1.039l-.821 1.316z" />
          <path strokeLinecap="round" strokeLinejoin="round" d="M16.5 12.75a4.5 4.5 0 11-9 0 4.5 4.5 0 019 0z" />
        </svg>
        图片导入
      </button>

      {open && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm" onClick={(e) => { if (e.target === e.currentTarget && step !== "recognizing" && step !== "importing") handleClose(); }}>
          <div className="w-full max-w-lg max-h-[85vh] overflow-y-auto rounded-2xl bg-white shadow-2xl mx-4" onClick={(e) => e.stopPropagation()}>
            <div className="sticky top-0 z-10 flex items-center justify-between border-b border-slate-100 bg-white px-5 py-3.5 rounded-t-2xl">
              <h3 className="text-sm font-semibold text-slate-800 flex items-center gap-2">
                <svg className="h-4 w-4 text-indigo-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6.827 6.175A2.31 2.31 0 015.186 7.23c-.38.054-.757.112-1.134.175C2.999 7.58 2.25 8.507 2.25 9.574V18a2.25 2.25 0 002.25 2.25h15A2.25 2.25 0 0021.75 18V9.574c0-1.067-.75-1.994-1.802-2.169a47.865 47.865 0 00-1.134-.175 2.31 2.31 0 01-1.64-1.055l-.822-1.316a2.192 2.192 0 00-1.736-1.039 48.774 48.774 0 00-5.232 0 2.192 2.192 0 00-1.736 1.039l-.821 1.316z" />
                </svg>
                图片识别导入学生
              </h3>
              <button onClick={handleClose} disabled={step === "recognizing" || step === "importing"} className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 disabled:opacity-30">
                <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" /></svg>
              </button>
            </div>

            <div className="p-5">
              {errorMsg && <div className="mb-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-600">{errorMsg}</div>}

              {(step === "upload" || step === "recognizing") && (
                <>
                  <div
                    ref={dropRef}
                    onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
                    onDragLeave={() => setDragOver(false)}
                    onDrop={handleDrop}
                    className={`mb-4 flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-6 transition ${dragOver ? "border-indigo-400 bg-indigo-50" : "border-slate-200 bg-slate-50/50"} ${step === "recognizing" ? "pointer-events-none opacity-60" : "cursor-pointer hover:border-indigo-300 hover:bg-indigo-50/30"}`}
                    onClick={() => { if (step !== "recognizing") fileRef.current?.click(); }}
                  >
                    {previewUrl ? (
                      <img src={previewUrl} alt="预览" className="mb-3 max-h-40 rounded-lg object-contain" />
                    ) : (
                      <svg className={`mb-2 h-10 w-10 ${dragOver ? "text-indigo-400" : "text-slate-300"}`} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={1}>
                        <path strokeLinecap="round" strokeLinejoin="round" d="M3 16.5v2.25A2.25 2.25 0 005.25 21h13.5A2.25 2.25 0 0021 18.75V16.5m-13.5-9L12 3m0 0l4.5 4.5M12 3v13.5" />
                      </svg>
                    )}
                    <p className="text-xs text-slate-500">{previewUrl ? "点击更换图片" : "拖拽或点击上传图片（JPG/PNG）"}</p>
                    <p className="mt-1 text-[10px] text-slate-400">支持拍照的学生名单、座位表、花名册等</p>
                    <input ref={fileRef} type="file" accept="image/jpeg,image/png,image/webp,image/gif,image/bmp" onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }} className="hidden" />
                  </div>
                  <button onClick={handleRecognize} disabled={!previewUrl || step === "recognizing"} className="w-full rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 py-2.5 text-sm font-medium text-white shadow shadow-indigo-200 transition hover:from-indigo-700 hover:to-violet-700 disabled:cursor-not-allowed disabled:opacity-50 flex items-center justify-center gap-2">
                    {step === "recognizing" ? (
                      <><div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />识别中...</>
                    ) : (
                      <><svg className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M21 21l-5.197-5.197m0 0A7.5 7.5 0 105.196 5.196a7.5 7.5 0 0010.607 10.607z" /></svg>开始识别</>
                    )}
                  </button>
                </>
              )}

              {step === "edit" && (
                <>
                  <div className="mb-4">
                    <label className="mb-1 block text-[11px] font-medium text-slate-500">默认班级</label>
                    <input type="text" value={defaultClass} onChange={(e) => setDefaultClass(e.target.value)} placeholder={classHint || "输入班级名称，如 高三1班"} className="w-full rounded-lg border border-slate-200 px-3 py-2 text-sm outline-none transition focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100" />
                  </div>
                  <div className="mb-1 flex items-center justify-between">
                    <span className="text-xs font-medium text-slate-600">识别到 <span className="text-indigo-600">{names.length}</span> 个姓名</span>
                  </div>
                  <div className="mb-4 max-h-56 overflow-y-auto rounded-lg border border-slate-100">
                    <table className="w-full text-xs">
                      <thead className="sticky top-0 bg-slate-50 text-left text-slate-500"><tr><th className="px-3 py-2 font-medium w-8">#</th><th className="px-3 py-2 font-medium">姓名</th><th className="px-3 py-2 font-medium">班级</th><th className="px-3 py-2 font-medium">学号</th><th className="px-3 py-2 font-medium w-8"></th></tr></thead>
                      <tbody>
                        {names.map((n, idx) => (
                          <tr key={idx} className={`border-t border-slate-50 ${!n.name.trim() ? "bg-red-50/30" : "hover:bg-indigo-50/30"}`}>
                            <td className="px-3 py-1.5 text-slate-400">{idx + 1}</td>
                            <td className="px-3 py-1.5"><input type="text" value={n.name} onChange={(e) => updateName(idx, "name", e.target.value)} className="w-full rounded border border-transparent bg-transparent px-1 py-0.5 outline-none transition focus:border-indigo-300 focus:bg-white" /></td>
                            <td className="px-3 py-1.5"><input type="text" value={n.class_name} onChange={(e) => updateName(idx, "class_name", e.target.value)} placeholder={defaultClass || "班级"} className="w-full rounded border border-transparent bg-transparent px-1 py-0.5 text-slate-600 outline-none transition focus:border-indigo-300 focus:bg-white" /></td>
                            <td className="px-3 py-1.5"><input type="text" value={n.student_no} onChange={(e) => updateName(idx, "student_no", e.target.value)} placeholder="自动生成" className="w-full rounded border border-transparent bg-transparent px-1 py-0.5 text-slate-400 outline-none transition focus:border-indigo-300 focus:bg-white" /></td>
                            <td className="px-2 py-1.5"><button onClick={() => removeName(idx)} className="text-slate-300 hover:text-red-500 transition">×</button></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="flex gap-2">
                    <button onClick={reset} className="flex-1 rounded-xl border border-slate-200 py-2.5 text-sm text-slate-600 transition hover:bg-slate-50">重新上传</button>
                    <button onClick={handleImport} disabled={step === "importing"} className="flex-1 rounded-xl bg-gradient-to-r from-emerald-500 to-green-600 py-2.5 text-sm font-medium text-white shadow shadow-emerald-200 transition hover:from-emerald-600 hover:to-green-700 disabled:opacity-50 flex items-center justify-center gap-2">
                      {step === "importing" ? <><div className="h-4 w-4 animate-spin rounded-full border-2 border-white border-t-transparent" />导入中...</> : "批量导入"}
                    </button>
                  </div>
                </>
              )}

              {step === "done" && importResult && (
                <div className="text-center">
                  <div className="mb-4 flex justify-center"><div className="flex h-16 w-16 items-center justify-center rounded-full bg-emerald-50"><svg className="h-8 w-8 text-emerald-500" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}><path strokeLinecap="round" strokeLinejoin="round" d="M9 12.75L11.25 15 15 9.75M21 12a9 9 0 11-18 0 9 9 0 0118 0z" /></svg></div></div>
                  <h4 className="text-sm font-semibold text-slate-800">导入完成</h4>
                  <div className="mt-3 flex justify-center gap-6 text-xs">
                    <div className="text-center"><span className="block text-lg font-bold text-emerald-600">{String(importResult.success)}</span><span className="text-slate-500">成功</span></div>
                    <div className="text-center"><span className="block text-lg font-bold text-amber-500">{String(importResult.skipped)}</span><span className="text-slate-500">跳过</span></div>
                    <div className="text-center"><span className="block text-lg font-bold text-red-500">{String(importResult.failed)}</span><span className="text-slate-500">失败</span></div>
                  </div>
                  <div className="mt-4 flex gap-2">
                    <button onClick={reset} className="flex-1 rounded-xl border border-slate-200 py-2.5 text-sm text-slate-600 transition hover:bg-slate-50">继续导入</button>
                    <button onClick={handleClose} className="flex-1 rounded-xl bg-gradient-to-r from-indigo-600 to-violet-600 py-2.5 text-sm font-medium text-white shadow shadow-indigo-200 transition hover:from-indigo-700 hover:to-violet-700">完成</button>
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
