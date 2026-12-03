import { postRaw } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// The internal estimate workbook for a draft in progress (cost and margin included). The API checks that
// the person may draft for the client and recomputes every number from the rate card.
export async function POST(request: Request) {
  const body = await request.json().catch(() => null) as
    { template?: string; client?: string; inputs?: unknown; estimate?: unknown; revises?: number } | null;
  if (!body?.template || !body.client) return new Response("Missing template or client.", { status: 400 });
  const { current } = await getCurrentPersona();
  const res = await postRaw("/drafting/workbook", {
    persona: current.id, template: body.template, client: body.client, inputs: body.inputs ?? {},
    estimate: body.estimate ?? null, revises: body.revises ?? null,
  });
  if (!res.ok) return new Response("The workbook could not be built.", { status: res.status === 403 ? 403 : 502 });
  return new Response(res.body, {
    headers: {
      "content-type": res.headers.get("content-type") ?? "application/octet-stream",
      "content-disposition": res.headers.get("content-disposition") ?? "attachment",
    },
  });
}
