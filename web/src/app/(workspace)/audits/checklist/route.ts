import { forwardJson } from "@/lib/forward";

// The audit checklist workbook for the chosen kind of site, markets and areas.
export async function POST(request: Request) {
  return forwardJson(request, "/audits/checklist", "The checklist could not be made.");
}
