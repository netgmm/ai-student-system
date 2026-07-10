/**
 * SSE 流式聊天 Hook —— 前端与后端 Agent 通信的核心
 * - sendMessage：发送用户消息并接收 SSE 流式响应
 * - stopGeneration：中止当前正在生成的 AI 回复
 * - confirmAction：用户点击确认按钮后执行危险操作（删除学生/录入成绩）
 * - flushSync 同步渲染确保真正的逐字打字效果（而非批量更新）
 * - AbortController 控制请求生命周期，支持手动中止
 * - SSE 事件类型处理：content（内容流）/ tool_start / tool_result / confirmation / error / done
 */

"use client";

import { useState, useCallback, useRef } from "react";
import { flushSync } from "react-dom";
import { getToken } from "@/lib/auth";

export interface ChatMessage {
  id: string;
  role: "user" | "assistant" | "system";
  content: string;
  confirmData?: Record<string, unknown>;
}

interface UseChatReturn {
  messages: ChatMessage[];
  sendMessage: (content: string) => Promise<void>;
  confirmAction: (confirmData: Record<string, unknown>) => Promise<void>;
  stopGeneration: () => void;
  isLoading: boolean;
  isStreaming: boolean;
}

let messageIdCounter = 0;
function nextId(): string {
  messageIdCounter += 1;
  return `msg_${messageIdCounter}_${Date.now()}`;
}

export function useChat(): UseChatReturn {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isLoading, setIsLoading] = useState(false);
  const [isStreaming, setIsStreaming] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const messagesRef = useRef<ChatMessage[]>([]);

  const appendMessage = useCallback((msg: ChatMessage) => {
    messagesRef.current = [...messagesRef.current, msg];
    setMessages(messagesRef.current);
  }, []);

  const updateLastAssistant = useCallback(
    (updater: (msg: ChatMessage) => ChatMessage) => {
      const updated = [...messagesRef.current];
      for (let i = updated.length - 1; i >= 0; i--) {
        if (updated[i].role === "assistant") {
          updated[i] = updater(updated[i]);
          break;
        }
      }
      messagesRef.current = updated;
      setMessages(updated);
    },
    []
  );

  const stopGeneration = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
      setIsLoading(false);
      setIsStreaming(false);
    }
  }, []);

  const sendMessage = useCallback(
    async (content: string) => {
      const token = getToken();
      if (!token || !content.trim()) return;

      if (abortRef.current) {
        abortRef.current.abort();
      }

      const userMsg: ChatMessage = {
        id: nextId(),
        role: "user",
        content: content.trim(),
      };
      appendMessage(userMsg);

      setIsLoading(true);

      const assistantId = nextId();
      const assistantMsg: ChatMessage = {
        id: assistantId,
        role: "assistant",
        content: "",
      };
      messagesRef.current = [...messagesRef.current, assistantMsg];
      setMessages(messagesRef.current);

      const controller = new AbortController();
      abortRef.current = controller;

      const apiMessages = [];
      for (const m of messagesRef.current) {
        if (m.role !== "user" && m.role !== "assistant") continue;
        if (m.content.trim() === "") continue;
        apiMessages.push({ role: m.role, content: m.content });
      }

      try {
        const response = await fetch("/api/chat", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ messages: apiMessages }),
          signal: controller.signal,
        });

        if (!response.ok) {
          const errorText = await response.text();
          updateLastAssistant((msg) => ({
            ...msg,
            content: `请求失败 (${response.status})，请检查后端日志`,
          }));
          setIsLoading(false);
          abortRef.current = null;
          return;
        }

        const reader = response.body?.getReader();
        if (!reader) {
          updateLastAssistant((msg) => ({ ...msg, content: "无法读取响应流" }));
          setIsLoading(false);
          abortRef.current = null;
          return;
        }

        setIsStreaming(true);
        const decoder = new TextDecoder();
        let buffer = "";

        try {
          while (true) {
            const { done, value } = await reader.read();
            if (done) break;

            buffer += decoder.decode(value, { stream: true });
            let boundary = buffer.indexOf("\n\n");
            while (boundary !== -1) {
              const block = buffer.slice(0, boundary);
              buffer = buffer.slice(boundary + 2);
              boundary = buffer.indexOf("\n\n");

              const trimmed = block.trim();
              if (!trimmed.startsWith("data: ")) continue;

              try {
                const jsonStr = trimmed.slice(6);
                const event = JSON.parse(jsonStr);

                switch (event.type) {
                  case "content":
                    flushSync(() => {
                      updateLastAssistant((msg) => ({
                        ...msg,
                        content: msg.content + (event.content || ""),
                      }));
                    });
                    break;

                  case "tool_start":
                    break;

                  case "tool_result":
                    break;

                  case "confirmation":
                    updateLastAssistant((msg) => ({
                      ...msg,
                      confirmData: event.data,
                    }));
                    break;

                  case "error":
                    updateLastAssistant((msg) => ({
                      ...msg,
                      content: msg.content + `\n\n❌ ${event.error || "服务异常"}`,
                    }));
                    break;

                  case "done":
                    break;

                  default:
                    if (event.content) {
                      updateLastAssistant((msg) => ({
                        ...msg,
                        content: msg.content + event.content,
                      }));
                    }
                }
              } catch {
                // skip malformed lines
              }
            }
          }
        } catch (err: unknown) {
          if (err instanceof Error && err.name === "AbortError") {
            updateLastAssistant((msg) => ({
              ...msg,
              content: msg.content + "\n\n⏸ *已停止生成*",
            }));
            return;
          }
          throw err;
        }
      } catch (err: unknown) {
        if (err instanceof Error && err.name === "AbortError") {
          updateLastAssistant((msg) => ({
            ...msg,
            content: msg.content + "\n\n⏸ *已停止生成*",
          }));
          return;
        }
        updateLastAssistant((msg) => ({
          ...msg,
          content: msg.content || `请求异常：${err instanceof Error ? err.message : "未知错误"}`,
        }));
      } finally {
        setIsLoading(false);
        setIsStreaming(false);
        abortRef.current = null;
      }
    },
    [appendMessage, updateLastAssistant]
  );

  const confirmAction = useCallback(
    async (confirmData: Record<string, unknown>) => {
      const token = getToken();
      if (!token) return;

      setIsLoading(true);
      try {
        const response = await fetch("/api/chat/confirm", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          body: JSON.stringify({ confirm_data: confirmData }),
        });

        const result = await response.json();

        appendMessage({
          id: nextId(),
          role: "system",
          content: response.ok
            ? "✅ 操作已成功执行！"
            : `❌ 操作失败：${result.detail || "未知错误"}`,
        });

        messagesRef.current = messagesRef.current.map((m) => {
          if (m.confirmData) {
            const { confirmData: _, ...rest } = m;
            return rest;
          }
          return m;
        });
        setMessages(messagesRef.current);
      } catch (err: unknown) {
        appendMessage({
          id: nextId(),
          role: "system",
          content: `❌ 网络异常：${err instanceof Error ? err.message : ""}`,
        });
      } finally {
        setIsLoading(false);
      }
    },
    [appendMessage]
  );

  return { messages, sendMessage, confirmAction, stopGeneration, isLoading, isStreaming };
}
