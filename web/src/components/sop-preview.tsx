import type { SopBlock, SopSegment } from "@/lib/sop";

// The SOP preview: the same blocks the API builds the Word file from, laid out like the Word file
// (page header, document control, contents, tables), so what is previewed is what is recorded.
// Answers show as quiet highlights (click one to jump to its question), missing answers and
// procedures the client has not written yet show as visible gaps, never as invented text.

const NAVY = "text-[#1f3a5f]";
const cell = "border border-[#9aa8b5] px-2 py-1 align-top";
const headCell = `${cell} bg-[#e8eef4] text-left font-semibold text-[#1c252e]`;

function Seg({ s, onPick }: { s: SopSegment; onPick?: (field: string) => void }) {
  const base = s.strong ? "font-semibold" : "";
  if (s.kind === "gap") return <span className="rounded-[3px] bg-fail-bg px-0.5 font-medium text-fail-text">{s.text}</span>;
  if (!s.field) {
    return s.filled === false
      ? <span className="rounded-[3px] bg-accent-soft px-0.5 font-medium text-muted">{s.text}</span>
      : <span className={base}>{s.text}</span>;
  }
  const cls = s.filled
    ? "rounded-[3px] bg-brand-soft px-0.5 decoration-brand/40 underline-offset-2 hover:underline"
    : "rounded-[3px] bg-accent-soft px-0.5 font-medium text-muted";
  return onPick ? (
    <button type="button" onClick={() => onPick(s.field!)} className={`${cls} text-left`} title="Go to the question">
      {s.text}
    </button>
  ) : (
    <span className={cls}>{s.text}</span>
  );
}

function Line({ segs, onPick }: { segs: SopSegment[]; onPick?: (field: string) => void }) {
  return <>{segs.map((s, i) => <Seg key={i} s={s} onPick={onPick} />)}</>;
}

const slug = (text: string) => text.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");

function Table({ head, children, caption }: { head: string[]; children: React.ReactNode; caption?: string | null }) {
  return (
    <figure className="mb-3">
      {caption && <figcaption className={`mb-1 text-[12px] font-bold ${NAVY}`}>{caption}</figcaption>}
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-[12px] leading-snug">
          <thead><tr>{head.map((h) => <th key={h} scope="col" className={headCell}>{h}</th>)}</tr></thead>
          <tbody>{children}</tbody>
        </table>
      </div>
    </figure>
  );
}

function Control({ rows }: { rows: { label: string; text: string; wide?: boolean }[] }) {
  // two items to a row, long ones across the whole width, as in the Word file
  const lines: { label: string; text: string; wide?: boolean }[][] = [];
  let pair: typeof rows = [];
  for (const r of rows) {
    if (r.wide) {
      if (pair.length) lines.push(pair);
      lines.push([r]);
      pair = [];
    } else {
      pair.push(r);
      if (pair.length === 2) { lines.push(pair); pair = []; }
    }
  }
  if (pair.length) lines.push(pair);
  return (
    <table className="mb-4 w-full table-fixed border-collapse text-[12px] leading-snug">
      <colgroup><col className="w-[18%]" /><col className="w-[32%]" /><col className="w-[18%]" /><col className="w-[32%]" /></colgroup>
      <tbody>
        {lines.map((line, i) => (
          <tr key={i}>
            {line.map((r) => (
              <Pair key={r.label} r={r} span={line.length === 1 ? 3 : 1} />
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function Pair({ r, span }: { r: { label: string; text: string }; span: number }) {
  return (
    <>
      <th scope="row" className={`${headCell} text-[11.5px]`}>{r.label}</th>
      <td colSpan={span} className={`${cell} ${r.label === "Title" ? "font-semibold" : ""}`}>{r.text}</td>
    </>
  );
}

export function SopPreview({ blocks, stamp, onPick, onStep, activeNode }: {
  blocks: SopBlock[];
  stamp: string;
  onPick?: (field: string) => void;
  onStep?: (node: string) => void;
  activeNode?: string | null;
}) {
  const title = blocks.find((b) => b.kind === "title");
  const control = blocks.find((b) => b.kind === "control");
  const notice = blocks.find((b) => b.kind === "notice");
  const version = control?.kind === "control" ? control.rows.find((r) => r.label === "Version")?.text ?? "" : "";
  const number = version.match(/\(([^)]+)\)/)?.[1] ?? "Draft";
  // pages as in the Word file: title and document control, then the contents on a page of their own,
  // then the content itself
  const toc = blocks.findIndex((b) => b.kind === "toc");
  const pages = (toc < 0 ? [blocks] : [blocks.slice(0, toc), [blocks[toc]], blocks.slice(toc + 1)])
    .filter((page) => page.some((b) => b.kind !== "notice"));
  return (
    <article className="flex flex-col gap-5">
      {pages.map((page, n) => (
        <div key={n} aria-label={`Page ${n + 1}`} role="group"
          className="rounded-xl border border-line bg-white px-5 pb-7 pt-4 font-sans text-[13.5px] leading-relaxed text-[#1c252e] shadow-card sm:px-8 print:break-after-page [&>h3:first-of-type]:mt-0">
          {/* the page header the Word file repeats on every page */}
          <header className="mb-4 border-b border-[#9aa8b5] pb-1.5 text-[11px] leading-snug">
            <p className="flex flex-wrap justify-between gap-x-3 text-muted">
              <span>{title?.kind === "title" ? `${title.sub} · ${title.text}` : ""}</span>
              <span className="font-bold text-[#1c252e]">{number}</span>
            </p>
            <p className="font-bold tracking-[0.04em] text-fail-text">{stamp}</p>
            {/* the pack's notice, which the Word file also carries: one quiet line with the stamp, not a second banner */}
            {notice?.kind === "notice" && <p role="note" className="text-fail-text">{notice.text}</p>}
          </header>
          {page.map((b, i) => <Block key={i} b={b} onPick={onPick} onStep={onStep} activeNode={activeNode} />)}
        </div>
      ))}
    </article>
  );
}

function Block({ b, onPick, onStep, activeNode }: {
  b: SopBlock;
  onPick?: (field: string) => void;
  onStep?: (node: string) => void;
  activeNode?: string | null;
}) {
  switch (b.kind) {
    case "notice":
      return null;
    case "title":
      return (
        <header className="mb-3">
          {b.label && <p className="text-[11px] font-bold uppercase tracking-[0.14em] text-muted">{b.label}</p>}
          <h2 className={`text-[24px] font-bold leading-tight ${NAVY}`}>{b.text}</h2>
          <p className="text-[14px] text-muted">{b.sub}</p>
        </header>
      );
    case "control":
      return <Control rows={b.rows} />;
    case "toc":
      return (
        <nav aria-label="Contents" className="mb-5">
          <p className={`mb-1 text-[16px] font-bold ${NAVY}`}>Contents</p>
          <ol className="space-y-0.5 text-[12.5px]">
            {b.items.map((t) => (
              <li key={t.text} className={t.level === 1 ? "font-semibold" : "pl-5"}>
                <a href={`#${t.section ? `sop-${t.section}` : `sop-h-${slug(t.text)}`}`} className="hover:underline">{t.text}</a>
              </li>
            ))}
          </ol>
        </nav>
      );
    case "h2":
      return (
        <h3 id={b.section ? `sop-${b.section}` : undefined}
          className={`mb-2 mt-6 scroll-mt-4 border-b border-[#9aa8b5] pb-0.5 text-[16px] font-bold ${NAVY}`}>
          {b.text}
        </h3>
      );
    case "h3":
      return <h4 id={"section" in b && b.section ? `sop-${b.section}` : `sop-h-${slug(b.text)}`} className={`mb-1 mt-3.5 scroll-mt-4 text-[14px] font-bold ${NAVY}`}>{b.text}</h4>;
    case "p":
      return <p className="mb-2.5"><Line segs={b.segments} onPick={onPick} /></p>;
    case "bullets":
      return (
        <ul className="mb-2.5 list-disc pl-5">
          {b.items.map((item, j) => <li key={j}><Line segs={item} onPick={onPick} /></li>)}
        </ul>
      );
    case "roles":
      return (
        <Table head={["Role", "Responsibilities", "Steps"]}>
          {b.items.map((r) => (
            <tr key={r.title + r.role}>
              <td className={`${cell} w-[27%]`}><span className="font-semibold">{r.title}</span><span className="block text-[11px] text-muted">{r.role}</span></td>
              <td className={cell}><Line segs={r.duties} /></td>
              <td className={`${cell} w-[13%]`}>{r.steps.join(", ") || "None"}</td>
            </tr>
          ))}
        </Table>
      );
    case "terms":
      return (
        <Table head={["Term", "Definition", "Source"]}>
          {b.items.map((t) => (
            <tr key={t.term}>
              <td className={`${cell} w-[21%] font-semibold`}>{t.term}</td>
              <td className={cell}>{t.definition}</td>
              <td className={`${cell} w-[20%] text-[11px] text-muted`}>{t.source}</td>
            </tr>
          ))}
        </Table>
      );
    case "records":
      return (
        <Table head={["Record", "Made at step"]}>
          {b.items.map((r) => (
            <tr key={r.record}><td className={cell}>{r.record}</td><td className={`${cell} w-[24%]`}>{r.steps.join(", ") || "Throughout"}</td></tr>
          ))}
        </Table>
      );
    case "refs":
      return (
        <Table head={["Document", "Version", "Applies in"]}>
          {b.items.map((r) => (
            <tr key={r.title}>
              <td className={cell}>{r.title}{r.note && <span className="block text-[11px] italic text-muted">{r.note}</span>}</td>
              <td className={`${cell} w-[24%] text-[11.5px]`}>{r.version}</td>
              <td className={`${cell} w-[16%] text-[11.5px]`}>{r.where}</td>
            </tr>
          ))}
        </Table>
      );
    case "related":
      return (
        <Table head={["Procedure", "The client's document"]}>
          {b.items.map((r) => (
            <tr key={r.title}><td className={cell}>{r.title}</td><td className={cell}><Seg s={r.doc} /></td></tr>
          ))}
        </Table>
      );
    case "table":
      return (
        <Table head={b.header} caption={b.caption}>
          {b.rows.map((row, r) => (
            <tr key={r}>{row.map((c, j) => <td key={j} className={cell}>{c}</td>)}</tr>
          ))}
        </Table>
      );
    case "steps":
      // one table per phase, as in the Word file: who, which step, what to do and where it leads
      return (
        <Table head={["Responsible role", "Step", "Action"]}>
          {b.items.map((s) => {
            const active = activeNode === s.node;
            return (
              <tr key={s.node} id={`step-${s.node}`}
                className={`scroll-mt-4 ${active ? "bg-brand-soft" : ""} ${onStep ? "cursor-pointer hover:bg-page" : ""}`}
                onClick={onStep ? () => onStep(s.node) : undefined} title={onStep ? "Show this step in the flowchart" : undefined}>
                <td className={`${cell} w-[22%] font-semibold`}>{s.role}</td>
                <td className={`${cell} w-[10%] font-bold ${NAVY}`}>
                  {onStep ? (
                    <button type="button" onClick={(e) => { e.stopPropagation(); onStep(s.node); }} className="hover:underline">{s.step}</button>
                  ) : s.step}
                </td>
                <td className={cell}>
                  <Line segs={s.segments} onPick={onPick} />
                  {s.then.length > 0 && (
                    <ul className="mt-1 list-disc pl-4 text-[11.5px] text-muted">
                      {s.then.map((t) => <li key={t}>{t}</li>)}
                    </ul>
                  )}
                </td>
              </tr>
            );
          })}
        </Table>
      );
    case "diagram":
      return b.status === "ready" && b.svg ? (
        <figure className="mb-3">
          {/* drawn by the API from the stored layout: the same drawing as the Word file */}
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`data:image/svg+xml;charset=utf-8,${encodeURIComponent(b.svg)}`} alt={b.caption}
            width={b.width} height={b.height} className="h-auto w-full rounded border border-line-soft" />
          <figcaption className="mt-1 text-center text-[11.5px] italic text-muted">
            {b.caption}{b.key ? ` ${b.key}` : ""}
            {b.print_pt ? ` Prints on ${b.print_pages === 1 ? "one A4 landscape page" : `${b.print_pages} A4 landscape pages`}, labels ${b.print_pt} pt.` : ""}
          </figcaption>
        </figure>
      ) : (
        <div className="mb-3 rounded-lg border border-dashed border-line-strong p-3 text-sm text-muted">
          The flowchart appears here once the procedure is complete.
          {b.issues?.length ? <span className="block text-xs">{b.issues[0]}</span> : null}
        </div>
      );
  }
}
