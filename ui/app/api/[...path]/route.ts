// Forwards /api/* to the chart assistant API. API_URL is read at request time, so
// one image works in compose, Helm and local dev. The body is passed through as a
// stream, so Server-Sent Events reach the browser as they are written.

import type { NextRequest } from "next/server";

const API_URL = () => process.env.API_URL ?? "http://localhost:8000";

async function forward(request: NextRequest, ctx: RouteContext<"/api/[...path]">) {
  const { path } = await ctx.params;
  const target = `${API_URL()}/${path.map(encodeURIComponent).join("/")}${request.nextUrl.search}`;
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  const upstream = await fetch(target, {
    method: request.method,
    headers: { "content-type": request.headers.get("content-type") ?? "application/json" },
    body: hasBody ? await request.text() : undefined,
    cache: "no-store",
  });
  return new Response(upstream.body, {
    status: upstream.status,
    headers: {
      "content-type": upstream.headers.get("content-type") ?? "application/json",
      "cache-control": "no-cache, no-transform",
    },
  });
}

export const GET = forward;
export const POST = forward;
