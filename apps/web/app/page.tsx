"use client";

import { useEffect, useState } from "react";

type Health = { status: string; checks?: Record<string, string> };

export default function HomePage() {
  const [health, setHealth] = useState<Health | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch("/api/health/ready")
      .then(async (res) => {
        const body = (await res.json()) as Health;
        setHealth(body);
      })
      .catch((err: Error) => setError(err.message));
  }, []);

  return (
    <main style={{ padding: 48, lineHeight: 1.7 }}>
      <h1 style={{ marginBottom: 8 }}>BizFlow AI</h1>
      <p style={{ color: "#666" }}>P0 骨架就绪：前端在同源下反代 <code>/api/*</code> 到 FastAPI。</p>

      <section style={{ marginTop: 24 }}>
        <h2 style={{ fontSize: 18 }}>后端健康检查</h2>
        {error && <p style={{ color: "#b00020" }}>请求失败：{error}</p>}
        {!error && !health && <p>检查中…</p>}
        {health && (
          <pre style={{ background: "#f5f5f5", padding: 16, borderRadius: 8 }}>
            {JSON.stringify(health, null, 2)}
          </pre>
        )}
      </section>
    </main>
  );
}
