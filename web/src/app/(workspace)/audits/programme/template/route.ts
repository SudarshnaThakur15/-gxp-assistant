import { forwardJson } from "@/lib/forward";

// The programme inputs workbook (suppliers and self-inspection areas).
export async function POST(request: Request) {
  return forwardJson(request, "/audits/programme/template", "The template could not be made.");
}
