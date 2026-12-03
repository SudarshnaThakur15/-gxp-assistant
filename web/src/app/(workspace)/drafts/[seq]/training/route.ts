import { getRaw } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// A PowerPoint training deck made from the recorded SOP draft (its answers and flowchart as recorded).
export async function GET(_request: Request, ctx: RouteContext<"/drafts/[seq]/training">) {
  const { seq } = await ctx.params;
  const { current } = await getCurrentPersona();
  const res = await getRaw(`/drafts/${encodeURIComponent(seq)}/training?persona=${encodeURIComponent(current.id)}`);
  if (!res.ok) {
    const detail = await res.json().catch(() => null);
    const message = detail?.detail?.message ?? "The training deck for this draft is not available.";
    return new Response(message, { status: res.status === 404 ? 404 : res.status === 409 ? 409 : 502 });
  }
  return new Response(res.body, {
    headers: {
      "content-type": res.headers.get("content-type") ?? "application/octet-stream",
      "content-disposition": res.headers.get("content-disposition") ?? "attachment",
    },
  });
}
