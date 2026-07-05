"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { clearAuth } from "@/lib/auth";

export default function Home() {
  const router = useRouter();

  useEffect(() => {
    clearAuth();
    router.replace("/login");
  }, [router]);

  return (
    <div className="flex h-screen items-center justify-center bg-slate-50">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-primary-600 border-t-transparent" />
    </div>
  );
}
