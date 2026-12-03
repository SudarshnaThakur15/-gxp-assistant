import { getRaw } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// A reference template, for PQP staff only. The API records every opening.
export async function GET(_request: Request, ctx: RouteContext<"/library/references/[rid]">) {
  const { rid } = await ctx.params;
  if (!/^\d+$/.test(rid)) return new Response("Not found.", { status: 404 });
  const { current } = await getCurrentPersona();
  const res = await getRaw(`/library/references/${rid}?persona=${encodeURIComponent(current.id)}`);
  if (!res.ok) return new Response("This file is not available to you.", { status: res.status === 404 ? 404 : 403 });
  return new Response(res.body, {
    headers: {
      "content-type": res.headers.get("content-type") ?? "application/octet-stream",
      "content-disposition": res.headers.get("content-disposition") ?? "attachment",
      "cache-control": "no-store",
    },
  });
}
