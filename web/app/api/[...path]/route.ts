import { NextRequest, NextResponse } from "next/server";

// Server-side proxy to the FastAPI service. The API token stays on the server.
const API_URL = process.env.API_URL ?? "http://localhost:8000";
const ALLOWED = new Set(["health", "documents", "stats", "exports.csv", "demo"]);

type Params = { params: Promise<{ path: string[] }> };

async function proxy(req: NextRequest, { params }: Params) {
  const { path } = await params;
  if (!ALLOWED.has(path[0])) {
    return NextResponse.json({ detail: "not found" }, { status: 404 });
  }
  const url = new URL(`${API_URL}/${path.map(encodeURIComponent).join("/")}`);
  url.search = req.nextUrl.search;

  const headers: Record<string, string> = { "x-api-token": process.env.API_TOKEN ?? "" };
  const contentType = req.headers.get("content-type");
  if (contentType) headers["content-type"] = contentType; // keeps the multipart boundary
  const reviewer = req.headers.get("x-reviewer");
  if (reviewer) headers["x-reviewer"] = reviewer;

  try {
    const res = await fetch(url, {
      method: req.method,
      headers,
      body: req.method === "GET" ? undefined : await req.arrayBuffer(),
      cache: "no-store",
    });
    const out = new Headers();
    for (const h of ["content-type", "content-disposition"]) {
      const v = res.headers.get(h);
      if (v) out.set(h, v);
    }
    return new NextResponse(await res.arrayBuffer(), { status: res.status, headers: out });
  } catch {
    return NextResponse.json({ detail: `API not reachable at ${API_URL}` }, { status: 502 });
  }
}

export { proxy as GET, proxy as POST, proxy as PUT };
