import type { PreviewBlock, Segment } from "@/lib/api";

// The Word preview uses quiet highlights for editable fields and placeholders.
// The same blocks build the Word file on the server, so what is previewed is what is signed.
function Seg({ s, onPick }: { s: Segment; onPick?: (field: string) => void }) {
  if (!s.field) return <>{s.text}</>;
  const cls = s.filled
    ? "rounded-[3px] bg-brand-soft px-0.5 text-strong decoration-brand/40 underline-offset-2 hover:underline"
    : "rounded-[3px] bg-accent-soft px-0.5 font-medium text-muted";
  return onPick ? (
    <button type="button" onClick={() => onPick(s.field!)} className={`${cls} text-left`} title="Go to this field">
      {s.text}
    </button>
  ) : (
    <span className={cls}>{s.text}</span>
  );
}

function Line({ segs, onPick }: { segs: Segment[]; onPick?: (field: string) => void }) {
  return <>{segs.map((s, i) => <Seg key={i} s={s} onPick={onPick} />)}</>;
}

// The same house style as the Word file (app/drafting.py build_docx): dark green headings and table
// headers, bucket headings on a green band, subtotals on white under a rule, the total in solid ink.
export function DraftPreview({ blocks, stamp, onPick }: {
  blocks: PreviewBlock[];
  stamp: string;
  onPick?: (field: string) => void;
}) {
  const stampTone = stamp === "APPROVED" ? "text-ok-text"
    : stamp === "DRAFT · REJECTED" ? "text-fail-text"
    : onPick ? "text-muted" : "text-wait-text";
  const titleEnd = blocks.findIndex((b, i) => b.kind === "p" && blocks.slice(0, i).some((x) => x.kind === "h1"));
  const head = "border-b border-white/20 bg-ink px-2 py-1.5 text-left text-[11px] font-semibold text-white";
  return (
    <article className="relative rounded-xl border border-line bg-white px-6 py-7 font-sans text-[13px] leading-relaxed text-body shadow-card sm:px-9">
      <p className={`mb-5 border-b border-line pb-2 text-right text-xs font-semibold ${stampTone}`}>
        {stamp}
      </p>
      {blocks.map((b, i) => {
        const divider = i === titleEnd ? "mt-4 border-t-2 border-line-strong pt-4" : "";
        switch (b.kind) {
          case "h1":
            return <h2 key={i} className="mb-1 text-2xl font-semibold text-ink"><Line segs={b.segments} onPick={onPick} /></h2>;
          case "h2":
            return <h3 key={i} className="mb-2 mt-6 border-b border-line pb-1 text-[15px] font-semibold text-ink"><Line segs={b.segments} onPick={onPick} /></h3>;
          case "h3":
            return <h4 key={i} className="mb-1 mt-3 text-[13px] font-semibold text-ink-2"><Line segs={b.segments} onPick={onPick} /></h4>;
          case "center": {
            const confidential = b.segments.map((x) => x.text).join("").toLowerCase() === "confidential";
            return (
              <p key={i} className={confidential ? "text-[11px] font-semibold text-fail-text" : "text-xs text-muted"}>
                <Line segs={b.segments} onPick={onPick} />
              </p>
            );
          }
          case "p":
            return <p key={i} className={`mb-2.5 ${divider}`}><Line segs={b.segments} onPick={onPick} /></p>;
          case "bullets":
            return (
              <ul key={i} className="mb-2.5 list-disc pl-5 marker:text-line-strong">
                {b.items.map((item, j) => <li key={j}><Line segs={item} onPick={onPick} /></li>)}
              </ul>
            );
          case "table":
            return (
              <div key={i} className="mb-4 overflow-x-auto">
                <table className="w-full border-collapse border-y-2 border-line-strong text-[12px]">
                  <thead>
                    <tr>{b.header.map((h, j) => <th key={j} scope="col" className={head}><Line segs={h} /></th>)}</tr>
                  </thead>
                  <tbody>
                    {b.rows.map((row, r) => (
                      <tr key={r}>{row.map((c, j) => <td key={j} className="border-b border-line px-2 py-1.5 align-top"><Line segs={c} onPick={onPick} /></td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          case "grid": {
            if (b.variant === "summary") {
              return (
                <dl key={i} className="mb-4 grid grid-cols-[8rem_minmax(0,1fr)] border-y-2 border-ink text-[12.5px]">
                  {b.rows.map((row, r) => (
                    <div key={r} className="contents">
                      <dt className="border-b border-line bg-page px-2 py-1.5 font-semibold text-ink">{row.cells[0]}</dt>
                      <dd className={`border-b border-line px-2 py-1.5 ${row.cells[0] === "Fee" ? "font-semibold text-strong" : ""}`}>{row.cells[1]}</dd>
                    </div>
                  ))}
                </dl>
              );
            }
            const numeric = new Set(b.numeric ?? []);
            const align = (j: number) => (numeric.has(j) ? "text-right tabular-nums" : "");
            return (
              <div key={i} className="mb-4 overflow-x-auto">
                <table className={`w-full border-collapse border-y-2 border-line-strong text-[12px] ${b.widths ? "table-fixed" : ""}`}>
                  {b.widths && <colgroup>{b.widths.map((w, j) => <col key={j} style={{ width: `${w}%` }} />)}</colgroup>}
                  <thead>
                    <tr>{b.header.map((h, j) => <th key={j} scope="col" className={`${head} ${numeric.has(j) ? "text-right" : ""}`}>{h}</th>)}</tr>
                  </thead>
                  <tbody>
                    {b.rows.map((row, r) => {
                      if (row.style === "group") {
                        return (
                          <tr key={r}>
                            <th scope="colgroup" colSpan={b.header.length}
                              className="border-t-2 border-line-strong bg-sunken px-2 py-1.5 text-left text-[12.5px] font-semibold text-ink">
                              {row.cells[0]}
                            </th>
                          </tr>
                        );
                      }
                      if (row.style === "stage") {
                        return (
                          <tr key={r} className="border-t-2 border-line-strong bg-sunken font-semibold text-ink">
                            <th scope="rowgroup" colSpan={row.span ?? 4} className="px-2 py-1.5 text-left text-[12.5px]">{row.cells[0]}</th>
                            {row.cells.slice(row.span ?? 4).map((c, j) => (
                              <td key={j} className="px-1.5 py-1.5 text-right tabular-nums">{c}</td>
                            ))}
                          </tr>
                        );
                      }
                      const tone = row.style === "grand" ? "bg-ink font-semibold text-white"
                        : row.style === "total" ? "border-t-2 border-line-strong font-semibold text-ink"
                        : row.style === "pm" ? "text-[11.5px] text-muted" : "";
                      const span = row.span && row.span > 1 ? row.span : 1;
                      const cells = row.cells.map((c, j) => ({ c, j })).filter(({ j }) => j === 0 || j >= span);
                      return (
                        <tr key={r} className={tone}>
                          {cells.map(({ c, j }) => (
                            <td key={j} colSpan={j === 0 ? span : undefined}
                              className={`border-b border-line px-1.5 py-1.5 align-top ${align(j)} ${row.style === "row" && (c === "—" || (j === 3 && c === "Remote")) ? "text-muted" : ""}`}>{c}</td>
                          ))}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            );
          }
          case "signatures":
            return (
              <div key={i} className="mt-8 grid gap-8 text-[13px] sm:grid-cols-2">
                {b.parties.map((p, j) => (
                  <div key={j}>
                    <p className="text-xs text-muted">For and on behalf of</p>
                    <p className="font-semibold text-strong"><Line segs={p.party} onPick={onPick} /></p>
                    <div className="mb-2 mt-8 border-b border-line-strong" />
                    <p><span className="text-xs text-muted">Signature:</span></p>
                    <p><span className="text-xs text-muted">Name:</span> <Line segs={p.name} onPick={onPick} /></p>
                    <p><span className="text-xs text-muted">Title:</span> <Line segs={p.title} onPick={onPick} /></p>
                    <p><span className="text-xs text-muted">Date:</span></p>
                  </div>
                ))}
              </div>
            );
        }
      })}
    </article>
  );
}
