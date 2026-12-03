import { getRaw } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// The API serves the file only to people who may see the draft, and only if it still matches its recorded hash.
export async function GET(request: Request, ctx: RouteContext<"/drafts/[seq]/file">) {
  const { seq } = await ctx.params;
  const kind = new URL(request.url).searchParams.get("kind") === "approved" ? "approved" : "draft";
  const { current } = await getCurrentPersona();
  const res = await getRaw(`/drafts/${encodeURIComponent(seq)}/file?persona=${encodeURIComponent(current.id)}&kind=${kind}`);
  if (!res.ok) return new Response("This file is not available to you.", { status: res.status === 404 ? 404 : 502 });
  return new Response(res.body, {
    headers: {
      "content-type": res.headers.get("content-type") ?? "application/octet-stream",
      "content-disposition": res.headers.get("content-disposition") ?? "attachment",
    },
  });
}
