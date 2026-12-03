import { postJson } from "@/lib/api";
import { getCurrentPersona } from "@/lib/persona";

// Upload a reference template (Word or PDF) to a pack. The API checks the type, stores the file and
// records the upload; the page then shows the result.
export async function POST(request: Request, ctx: RouteContext<"/library/[id]/references">) {
  const { id } = await ctx.params;
  const back = new URL(`/library/${encodeURIComponent(id)}`, request.url);
  const form = await request.formData();
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0) {
    back.searchParams.set("error", "Choose a Word or PDF file to upload.");
    return Response.redirect(back, 303);
  }
  const { current } = await getCurrentPersona();
  const content = Buffer.from(await file.arrayBuffer()).toString("base64");
  const res = await postJson(`/library/packs/${encodeURIComponent(id)}/references`, {
    persona: current.id, filename: file.name, content_type: file.type || "application/octet-stream",
    content_base64: content, note: String(form.get("note") ?? "") || null,
  });
  if (!res.ok) {
    const detail = res.detail as { message?: string } | null;
    back.searchParams.set("error", detail?.message ?? `The file was not uploaded (${res.status}).`);
  } else {
    back.searchParams.set("uploaded", file.name);
  }
  return Response.redirect(back, 303);
}
