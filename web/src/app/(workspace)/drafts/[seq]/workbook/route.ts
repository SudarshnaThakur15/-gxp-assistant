import { getRaw } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// The recorded draft's estimate workbook: internal, served only to people who may see the draft.
export async function GET(_request: Request, ctx: RouteContext<"/drafts/[seq]/workbook">) {
  const { seq } = await ctx.params;
  const { current } = await getCurrentPersona();
  const res = await getRaw(`/drafts/${encodeURIComponent(seq)}/workbook?persona=${encodeURIComponent(current.id)}`);
  if (!res.ok) return new Response("This workbook is not available to you.", { status: res.status === 404 ? 404 : 502 });
  return new Response(res.body, {
    headers: {
      "content-type": res.headers.get("content-type") ?? "application/octet-stream",
      "content-disposition": res.headers.get("content-disposition") ?? "attachment",
    },
  });
}
