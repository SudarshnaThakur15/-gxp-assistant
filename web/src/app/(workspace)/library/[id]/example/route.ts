import { postJson, postRaw } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";
import type { SopProcedure } from "@/lib/sop";
import { layoutProcedure } from "@/lib/sop-layout";

// The worked example as a file: a Word file (SOP packs and SOW templates; an SOP's flowchart is laid out here,
// as for every SOP draft), a zip of every audit document (the audit pack) or a PowerPoint deck (training topics).
export async function GET(request: Request, ctx: RouteContext<"/library/[id]/example">) {
  const { id } = await ctx.params;
  const region = new URL(request.url).searchParams.get("region") ?? "";
  const { current } = await getCurrentPersona();
  const path = `/library/packs/${encodeURIComponent(id)}/example`;
  let layout = null;
  if (id.startsWith("sop.")) {   // only an SOP needs its flowchart laid out before the file is built
    const first = await postJson<{ kind: string; procedure?: SopProcedure }>(path, { persona: current.id, region });
    if (!first.ok) return new Response("This worked example is not available.", { status: first.status === 404 ? 404 : 502 });
    layout = first.data.procedure ? await layoutProcedure(first.data.procedure) : null;
  }
  const res = await postRaw(`${path}.docx`, { persona: current.id, region, layout });
  if (!res.ok) return new Response("This worked example could not be built.", { status: 502 });
  return new Response(res.body, {
    headers: {
      "content-type": res.headers.get("content-type") ?? "application/octet-stream",
      "content-disposition": res.headers.get("content-disposition") ?? "attachment",
    },
  });
}
