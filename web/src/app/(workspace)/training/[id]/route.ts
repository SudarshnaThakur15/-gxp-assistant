import { getRaw } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// One core GxP training topic as an editable PowerPoint deck.
export async function GET(_request: Request, ctx: RouteContext<"/training/[id]">) {
  const { id } = await ctx.params;
  const { current } = await getCurrentPersona();
  const res = await getRaw(`/training/topics/${encodeURIComponent(id)}/file?persona=${encodeURIComponent(current.id)}`);
  if (!res.ok) return new Response("This training deck is not available to you.", { status: res.status === 404 ? 404 : 502 });
  return new Response(res.body, {
    headers: {
      "content-type": res.headers.get("content-type") ?? "application/octet-stream",
      "content-disposition": res.headers.get("content-disposition") ?? "attachment",
    },
  });
}
