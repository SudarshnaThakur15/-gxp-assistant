import { postJson } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// An estimate workbook edited in Excel, read back by the API (which prices it again from PQP's rate card).
export async function POST(request: Request) {
  const form = await request.formData().catch(() => null);
  const file = form?.get("file");
  const state = JSON.parse(String(form?.get("state") ?? "{}")) as { template?: string; client?: string; inputs?: unknown; estimate?: unknown };
  if (!(file instanceof File) || !state.template || !state.client) return Response.json({ error: "Attach the workbook." }, { status: 400 });
  if (file.size > 8 * 1024 * 1024) return Response.json({ error: "The workbook must be 8 MB or smaller." }, { status: 413 });
  const { current } = await getCurrentPersona();
  const res = await postJson<{ estimate: unknown; changes: string[] }>("/drafting/workbook/import", {
    persona: current.id, template: state.template, client: state.client, inputs: state.inputs ?? {}, estimate: state.estimate ?? null,
    content_base64: Buffer.from(await file.arrayBuffer()).toString("base64"),
  });
  if (!res.ok) return Response.json({ error: typeof res.detail === "string" ? res.detail : "The workbook could not be read." }, { status: res.status });
  return Response.json(res.data);
}
