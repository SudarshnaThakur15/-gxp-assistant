import { forwardJson } from "@/lib/forward";

// The audit plan (Word) for one audit.
export async function POST(request: Request) {
  return forwardJson(request, "/audits/plan", "The audit plan could not be made.");
}
