// Command-line layout for tests and print checks: reads a procedure model (the `procedure` object the
// API's /sop/evaluate returns) on stdin and writes its layout as JSON. Same code as the web server.
//   node web/scripts/sop-layout.mjs < procedure.json > layout.json
import { layoutProcedure } from "../src/lib/sop-layout.ts";

const chunks = [];
for await (const chunk of process.stdin) chunks.push(chunk);
const model = JSON.parse(Buffer.concat(chunks).toString("utf8"));
process.stdout.write(JSON.stringify(await layoutProcedure(model)));
