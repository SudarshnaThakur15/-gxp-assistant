import { postJson } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// Files attached to a client's request: read to text by the API (PDF, Word, plain text), up to five at once.
export async function POST(request: Request) {
  const form = await request.formData().catch(() => null);
  const files = (form?.getAll("file") ?? []).filter((f): f is File => f instanceof File).slice(0, 5);
  if (!files.length) return Response.json({ error: "Attach a file." }, { status: 400 });
  if (files.some((f) => f.size > 8 * 1024 * 1024)) return Response.json({ error: "Each file must be 8 MB or smaller." }, { status: 413 });
  const { current } = await getCurrentPersona();
  const payload = await Promise.all(files.map(async (f) => ({ name: f.name, content_base64: Buffer.from(await f.arrayBuffer()).toString("base64") })));
  const res = await postJson<{ name: string; chars: number; text: string }[]>("/drafting/files", { persona: current.id, files: payload });
  if (!res.ok) {
    const detail = typeof res.detail === "string" ? res.detail : "The files could not be read.";
    return Response.json({ error: detail }, { status: res.status });
  }
  return Response.json({ files: res.data });
}
