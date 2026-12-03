import "server-only";

import { postRaw } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// Route handlers that pass a request to the API as the current person and stream the file back.
function fileResponse(res: Response, extra: string[] = []) {
  const headers: Record<string, string> = {
    "content-type": res.headers.get("content-type") ?? "application/octet-stream",
    "content-disposition": res.headers.get("content-disposition") ?? "attachment",
  };
  for (const h of extra) headers[h] = res.headers.get(h) ?? "";
  return new Response(res.body, { headers });
}

async function failure(res: Response, fallback: string) {
  const detail = (await res.json().catch(() => null))?.detail;
  const message = typeof detail === "string" ? detail : detail?.message ?? fallback;
  return Response.json({ error: message, issues: detail?.issues ?? [] }, { status: res.status });
}

export async function forwardJson(request: Request, path: string, fallback: string) {
  const body = await request.json().catch(() => null);
  if (!body || typeof body !== "object") return Response.json({ error: fallback }, { status: 400 });
  const { current } = await getCurrentPersona();
  const res = await postRaw(path, { ...body, persona: current.id });
  return res.ok ? fileResponse(res) : failure(res, fallback);
}

export async function forwardUpload(request: Request, path: string, fallback: string, extra: string[] = []) {
  const form = await request.formData().catch(() => null);
  const file = form?.get("file");
  if (!(file instanceof File)) return Response.json({ error: "Attach the workbook." }, { status: 400 });
  if (file.size > 8 * 1024 * 1024) return Response.json({ error: "The workbook must be 8 MB or smaller." }, { status: 413 });
  const { current } = await getCurrentPersona();
  const res = await postRaw(path, { persona: current.id, content_base64: Buffer.from(await file.arrayBuffer()).toString("base64") });
  return res.ok ? fileResponse(res, extra) : failure(res, fallback);
}
