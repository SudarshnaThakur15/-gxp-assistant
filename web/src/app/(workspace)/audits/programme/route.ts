import { forwardUpload } from "@/lib/forward";

// Filled programme inputs in; the dated audit programme out (workbook and Word document, one zip).
export async function POST(request: Request) {
  return forwardUpload(request, "/audits/programme", "The programme inputs could not be read.", ["x-audits", "x-days", "x-overdue"]);
}
