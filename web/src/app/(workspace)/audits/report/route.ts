import { forwardUpload } from "@/lib/forward";

// A filled checklist in; the draft report, observation letter and CAPA response form out (one zip).
export async function POST(request: Request) {
  return forwardUpload(request, "/audits/report", "The checklist could not be read.", ["x-observations"]);
}
