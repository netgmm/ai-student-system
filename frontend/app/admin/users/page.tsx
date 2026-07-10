/**
 * 用户管理页面（管理员专属）
 * - 用户列表展示（ID / 用户名 / 角色）
 * - 创建新用户（弹窗表单：用户名 + 密码 + 角色选择）
 * - 修改用户角色（行内下拉框切换，实时保存）
 * - 删除用户（二次确认弹窗）
 */

"use client";

import { useState, useEffect, useCallback } from "react";
import { getToken } from "@/lib/auth";

interface UserData {
  id: string;
  username: string;
  role: string;
}

export default function AdminUsersPage() {
  const [users, setUsers] = useState<UserData[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [newUsername, setNewUsername] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [newRole, setNewRole] = useState("teacher");
  const [createError, setCreateError] = useState("");
  const [creating, setCreating] = useState(false);

  const token = getToken();

  const fetchUsers = useCallback(async () => {
    try {
      const res = await fetch("/api/admin/users", {
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        const data = await res.json();
        setUsers(data);
      }
    } catch {
      setError("加载用户列表失败");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => { fetchUsers(); }, [fetchUsers]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreateError("");
    if (!newUsername.trim() || !newPassword.trim()) {
      setCreateError("用户名和密码不能为空");
      return;
    }
    setCreating(true);
    try {
      const res = await fetch("/api/admin/users", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ username: newUsername, password: newPassword, role: newRole }),
      });
      if (res.ok) {
        setNewUsername("");
        setNewPassword("");
        setNewRole("teacher");
        setShowCreate(false);
        fetchUsers();
      } else {
        const data = await res.json();
        setCreateError(data.detail || "创建失败");
      }
    } catch {
      setCreateError("网络错误");
    } finally {
      setCreating(false);
    }
  };

  const handleDelete = async (userId: string, username: string) => {
    if (!confirm(`确定删除用户 "${username}" 吗？此操作不可撤销。`)) return;
    try {
      const res = await fetch(`/api/admin/users/${userId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (res.ok) {
        fetchUsers();
      } else {
        const data = await res.json();
        alert(data.detail || "删除失败");
      }
    } catch {
      alert("网络错误");
    }
  };

  const handleRoleChange = async (userId: string, newRole: string) => {
    try {
      const res = await fetch("/api/admin/users/role", {
        method: "PUT",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ user_id: userId, new_role: newRole }),
      });
      if (res.ok) {
        fetchUsers();
      } else {
        const data = await res.json();
        alert(data.detail || "修改失败");
      }
    } catch {
      alert("网络错误");
    }
  };

  if (loading) {
    return (
      <div className="flex h-full items-center justify-center">
        <div className="h-6 w-6 animate-spin rounded-full border-2 border-primary-600 border-t-transparent" />
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-3xl px-6 py-8">
      <div className="mb-6 flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-gray-900">用户管理</h2>
          <p className="mt-1 text-sm text-gray-500">管理系统中的所有用户账号</p>
        </div>
        <button
          onClick={() => setShowCreate(!showCreate)}
          className="rounded-xl bg-gradient-to-r from-primary-600 to-primary-700 px-4 py-2 text-sm font-medium text-white shadow-md shadow-primary-200 transition hover:from-primary-700 hover:to-primary-800"
        >
          {showCreate ? "取消" : "+ 新建用户"}
        </button>
      </div>

      {showCreate && (
        <form onSubmit={handleCreate} className="mb-6 rounded-xl border border-gray-200 bg-white p-5 shadow-sm">
          <h3 className="mb-4 text-sm font-semibold text-gray-700">创建新用户</h3>
          <div className="grid gap-3 sm:grid-cols-3">
            <input
              type="text"
              value={newUsername}
              onChange={(e) => setNewUsername(e.target.value)}
              placeholder="用户名"
              className="rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-sm outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              required
            />
            <input
              type="password"
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="密码"
              className="rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-sm outline-none focus:border-primary-400 focus:ring-2 focus:ring-primary-100"
              required
            />
            <select
              value={newRole}
              onChange={(e) => setNewRole(e.target.value)}
              className="rounded-lg border border-gray-200 bg-gray-50 px-3 py-2 text-sm outline-none focus:border-primary-400"
            >
              <option value="teacher">教师</option>
              <option value="admin">管理员</option>
            </select>
          </div>
          {createError && (
            <p className="mt-2 text-xs text-red-500">{createError}</p>
          )}
          <button
            type="submit"
            disabled={creating}
            className="mt-3 rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-primary-700 disabled:opacity-50"
          >
            {creating ? "创建中..." : "确认创建"}
          </button>
        </form>
      )}

      {error && (
        <div className="mb-4 rounded-lg bg-red-50 px-4 py-3 text-sm text-red-600">{error}</div>
      )}

      <div className="overflow-hidden rounded-xl border border-gray-200 bg-white shadow-sm">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b bg-gray-50 text-left text-xs font-medium uppercase text-gray-500">
              <th className="px-5 py-3">用户名</th>
              <th className="px-5 py-3">角色</th>
              <th className="px-5 py-3">用户 ID</th>
              <th className="px-5 py-3 text-right">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {users.map((user) => (
              <tr key={user.id} className="transition hover:bg-gray-50/50">
                <td className="px-5 py-3 font-medium text-gray-900">{user.username}</td>
                <td className="px-5 py-3">
                  <select
                    value={user.role}
                    onChange={(e) => handleRoleChange(user.id, e.target.value)}
                    className="rounded-md border border-gray-200 bg-transparent px-2 py-1 text-xs font-medium outline-none focus:border-primary-400"
                  >
                    <option value="admin">管理员</option>
                    <option value="teacher">教师</option>
                  </select>
                </td>
                <td className="px-5 py-3 font-mono text-xs text-gray-400">{user.id.slice(0, 8)}...</td>
                <td className="px-5 py-3 text-right">
                  <button
                    onClick={() => handleDelete(user.id, user.username)}
                    className="rounded-md px-2 py-1 text-xs text-red-500 transition hover:bg-red-50"
                  >
                    删除
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
