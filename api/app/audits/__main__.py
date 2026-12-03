"""Audit documents from the command line.

    uv run python -m app.audits types                                         site types and areas
    uv run python -m app.audits checklist sterile_cmo GB,EU -o checklist.xlsx [--areas PQS,DOC] [--qp]
    uv run python -m app.audits report filled.xlsx -o audit.zip                 report, letter and CAPA form
"""

import argparse
import sys
from pathlib import Path

from app.audits import checklist, report, scope
from app.sow_workbook import WorkbookRefused


def main() -> int:
    ap = argparse.ArgumentParser(prog="python -m app.audits")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("types")
    c = sub.add_parser("checklist")
    c.add_argument("site_type")
    c.add_argument("markets")
    c.add_argument("--areas")
    c.add_argument("--qp", action="store_true", help="the site certifies batches through a QP")
    c.add_argument("-o", "--out", required=True)
    r = sub.add_parser("report")
    r.add_argument("workbook")
    r.add_argument("-o", "--out", required=True)
    a = ap.parse_args()
    if a.cmd == "types":
        for s in scope.config()["site_types"]:
            print(f"{s['id']:15} {s['title']}  [{', '.join(s['areas'])}]")
        print()
        for x in scope.config()["areas"]:
            print(f"{x['id']}  {x['title']}")
        return 0
    if a.cmd == "checklist":
        content = scope.build(a.site_type, a.markets.split(","), a.areas.split(",") if a.areas else None, qp_certification=a.qp)
        Path(a.out).write_bytes(checklist.build(content))
        print(f"{a.out}: {content['count']} requirements")
        return 0
    try:
        assembled = report.assemble(checklist.read(Path(a.workbook).read_bytes()))
    except WorkbookRefused as e:
        print(e)
        return 1
    except report.ReportRefused as e:
        print("\n".join(e.problems))
        return 1
    _, data = report.bundle(assembled)
    Path(a.out).write_bytes(data)
    print(f"{a.out}: {len(assembled['observations'])} observations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
