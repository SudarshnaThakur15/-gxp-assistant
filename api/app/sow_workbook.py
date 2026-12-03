"""The statement of work's internal workbook: the estimate as a live spreadsheet.

Sheets: Estimate (who does what, where, for how long, cost, fee and margin), SOW Contract Sheet (what
the client sees: work, deliverables, dependencies, days and fees), Payment schedule, Pro forma (the
budget, with columns for actuals) and Rates. Every total is a formula, so changing an hour or a rate
in Excel updates the fee, the margin and the budget; the yellow cells are the inputs."""

from app.estimate import xround
from app.xlsx import F, Sheet, col, workbook


def build(result: dict, *, title: str, client: str, reference: str, author: str) -> bytes:
    hpd = result["hours_per_day"]
    roles = {r["code"]: r for r in result["roles"]}
    used = result["used_roles"]
    pm_role = result["pm_role"]
    cur = result["currency"]

    # --- Rates -------------------------------------------------------------------------------------
    rates = Sheet("Rates", widths={1: 8, 2: 32, 3: 14, 4: 16, 5: 20, 6: 16}, freeze="A4", tab="7A7E58")
    rates.put(1, 1, f"Rate card ({cur}): {result['rate_label']}", "title")
    for c, h in enumerate(["Code", "Role", "Discipline", "Cost per hour", "Client list rate per hour", "List day rate"], 1):
        rates.put(3, c, h, "header")
    rate_row = {}
    for i, r in enumerate(result["roles"]):
        row = 4 + i
        rate_row[r["code"]] = row
        rates.put(row, 1, r["code"], "text")
        rates.put(row, 2, r["name"], "text")
        rates.put(row, 3, r["discipline"], "text")
        rates.put(row, 4, r["cost"], "input_money")
        rates.put(row, 5, r["list_rate"], "input_money")
        rates.put(row, 6, F(f"E{row}*{hpd}", r["list_rate"] * hpd), "money")

    # --- Estimate ----------------------------------------------------------------------------------
    n = len(used)
    R0 = 8                                   # first role column
    FX, FC = R0 + n, R0 + n + 1              # fixed fee, fixed cost
    HR, FE, CO, MA, MP, CM = (R0 + n + k for k in range(2, 8))
    IDC = CM + 1                             # hidden: which line or bucket each row is, for importing edits back
    role_col = {code: R0 + i for i, code in enumerate(used)}
    est = Sheet("Estimate", widths={1: 38, 2: 34, 3: 30, 4: 9, 5: 7, 6: 12, 7: 9} | {c: 11 for c in range(R0, R0 + n)}
                | {FX: 11, FC: 11, HR: 9, FE: 12, CO: 12, MA: 12, MP: 9, CM: 30}, freeze="B7",
                tab="0E3D26", hidden_cols={IDC}, print_titles="$6:$6")
    est.put(1, 1, f"{title} {reference} · {client} · internal estimate, not for the client", "title")
    est.put(2, 1, "Rate profile", "label")
    est.put(2, 2, result["profile"]["label"], "text")
    est.put(2, 3, "Client rate multiplier", "label")
    est.put(2, 4, result["profile"]["multiplier"], "input_hours")
    est.put(2, 5, "Project management", "label")
    est.put(2, 6, result["input"]["pm_share"], "input_percent")
    est.put(2, 7, "Discount", "label")
    est.put(2, 8, result["totals"]["discount_rate"], "input_percent")
    est.put(2, 9, "Minimum margin", "label")
    est.put(2, 10, result["minimum_margin"], "input_percent")
    est.put(3, 1, "Yellow cells are inputs. Effort is in hours per unit of each line; the fee, cost and margin update.", "note")
    est.put(4, 1, "Client rate per hour", "label")
    est.put(5, 1, "Cost per hour", "label")
    for code, c in role_col.items():
        est.put(4, c, F(f"ROUND(Rates!E{rate_row[code]}*$D$2,2)", roles[code]["rate"]), "money")
        est.put(5, c, F(f"Rates!D{rate_row[code]}", roles[code]["cost"]), "money")
    headers = ["Bucket / work item", "Deliverable", "Client provides", "Where", "Qty", "Unit", "Optional"] \
        + [f"{roles[c]['name']} ({c})" for c in used] \
        + ["Fixed fee", "Fixed cost", "Hours", f"Fee ({cur})", f"Cost ({cur})", "Margin", "Margin %", "Comment",
           "Row ID (do not edit)"]
    for c, h in enumerate(headers, 1):
        est.put(6, c, h, "header")
    est.heights[6] = 42
    first_role, last_role = col(R0), col(R0 + n - 1)
    pm_c = col(role_col[pm_role])

    def line_row(row: int, line: dict, kind: str) -> None:
        est.put(row, 1, line["name"], "wrap")
        est.put(row, 2, line.get("deliverable", ""), "wrap")
        est.put(row, 3, line.get("dependency", "") or "", "wrap")
        est.put(row, 4, "On site" if line.get("where") == "onsite" else "Remote", "text")
        est.put(row, 5, line["qty"], "input_hours")
        est.put(row, 6, line.get("unit", ""), "text")
        est.put(row, 7, kind, "text")
        for code, c in role_col.items():
            h = line["effort"].get(code)
            est.put(row, c, h if h else None, "input_hours")
        est.put(row, FX, line.get("fixed_price", 0) or None, "input_money")
        est.put(row, FC, line.get("fixed_cost", 0) or None, "input_money")
        roles_rng = f"{first_role}{row}:{last_role}{row}"
        pm_extra = (f'+IF(G{row}="Yes",ROUND(ROUND(E{row}*SUM({roles_rng})*$F$2,2)*${pm_c}$4,0),0)')
        pm_extra_c = (f'+IF(G{row}="Yes",ROUND(ROUND(E{row}*SUM({roles_rng})*$F$2,2)*${pm_c}$5,0),0)')
        est.put(row, HR, F(f"ROUND(E{row}*SUM({roles_rng}),2)", line["hours"]), "hours")
        est.put(row, FE, F(f"ROUND(E{row}*SUMPRODUCT({roles_rng},${first_role}$4:${last_role}$4),0){pm_extra}+N({col(FX)}{row})",
                           line["price"]), "money")
        est.put(row, CO, F(f"ROUND(E{row}*SUMPRODUCT({roles_rng},${first_role}$5:${last_role}$5),0){pm_extra_c}+N({col(FC)}{row})",
                           line["cost"]), "money")
        est.put(row, MA, F(f"{col(FE)}{row}-{col(CO)}{row}", line["price"] - line["cost"]), "money")
        est.put(row, MP, F(f"IF({col(FE)}{row}=0,0,{col(MA)}{row}/{col(FE)}{row})",
                           (line["price"] - line["cost"]) / line["price"] if line["price"] else 0), "percent")
        est.put(row, CM, line.get("comment", ""), "wrap")

    row = 7
    first_data = row
    bucket_rows = []   # (bucket, first line row, last line row incl. PM, total row, line rows)
    editable = []      # line rows, for the dropdowns
    for b in result["buckets"]:
        for c in range(1, CM + 1):
            est.put(row, c, b["name"] if c == 1 else None, "group")
        est.put(row, IDC, f"bucket:{b['id']}")
        row += 1
        start, line_rows = row, []
        for line in [x for x in b["lines"] if x["active"]]:
            line_row(row, line, "Yes" if line["optional"] else "No")
            est.put(row, IDC, line["id"])
            est.outline[row] = 1
            editable.append(row)
            line_rows.append((row, line))
            row += 1
        last_line = row - 1
        if line_rows:
            pm = b["pm"]
            line_row(row, {"name": "Project management", "deliverable": "Planning, coordination and reporting",
                           "where": "remote", "qty": 1, "unit": "", "effort": {}, "hours": pm["hours"],
                           "price": pm["price"], "cost": pm["cost"]}, "PM")
            est.put(row, role_col[pm_role],
                    F(f'ROUND($F$2*SUMIFS({col(HR)}{start}:{col(HR)}{last_line},G{start}:G{last_line},"No"),2)', pm["hours"]),
                    "hours")
            est.put(row, IDC, f"pm:{b['id']}")
            est.outline[row] = 1
            row += 1
        end = row - 1
        est.put(row, 1, f"Total: {b['name']}", "total")
        for c in range(2, CM + 1):
            est.put(row, c, None, "total")
        for c, key, style in ((HR, "hours", "total_hours"), (FE, "price", "total_money"), (CO, "cost", "total_money")):
            est.put(row, c, F(f'SUMIFS({col(c)}{start}:{col(c)}{end},G{start}:G{end},"<>Yes")', b[key]), style)
        est.put(row, MA, F(f"{col(FE)}{row}-{col(CO)}{row}", b["margin"]), "total_money")
        est.put(row, MP, F(f"IF({col(FE)}{row}=0,0,{col(MA)}{row}/{col(FE)}{row})",
                           b["margin"] / b["price"] if b["price"] else 0), "total_percent")
        est.put(row, IDC, f"total:{b['id']}")
        bucket_rows.append((b, start, end, row, line_rows))
        row += 2
    last_data = row - 1
    if editable:
        spans = " ".join(f"{{c}}{r}" for r in editable)
        est.validations += [(spans.replace("{c}", "D"), ["Remote", "On site"]), (spans.replace("{c}", "G"), ["No", "Yes"])]
        est.highlights.append((f"{col(MP)}{first_data}:{col(MP)}{last_data}",
                               f"AND(ISNUMBER({col(MP)}{first_data}),{col(FE)}{first_data}>0,{col(MP)}{first_data}<$J$2)"))

    t = result["totals"]
    summary = {}
    for label, key, formula, value, style in [
        ("List price", "list", "+".join(f"{col(FE)}{r}" for *_, r, _ in bucket_rows) or "0", t["list_price"], "total_money"),
        ("Discount", "disc", "ROUND({list}*$H$2,0)", t["discount"], "money"),
        ("Fee", "fee", "{list}-{disc}", t["price"], "total_money"),
        ("Cost", "cost", "+".join(f"{col(CO)}{r}" for *_, r, _ in bucket_rows) or "0", t["cost"], "money"),
        ("Margin", "margin", "{fee}-{cost}", t["margin"], "total_money"),
        ("Margin %", "pct", "IF({fee}=0,0,{margin}/{fee})", t["margin_pct"], "total_percent"),
    ]:
        est.put(row, 1, label, "label")
        summary[key] = f"$B${row}"
        est.put(row, 2, F(formula.format(**summary), value), style)
        row += 1
    est.put(row, 1, "Check", "label")
    est.put(row, 2, F(f'IF({summary["pct"]}<$J$2,"Below the minimum margin: needs commercial approval","At or above the minimum margin")',
                      "Below the minimum margin: needs commercial approval" if result["below_minimum"] else "At or above the minimum margin"),
            "warn" if result["below_minimum"] else "label")
    row += 1
    est.put(row, 1, "Optional extras (not in the fee)", "label")
    est.put(row, 2, F(f'SUMIFS({col(FE)}{first_data}:{col(FE)}{last_data},G{first_data}:G{last_data},"Yes")', t["optional_price"]), "money")
    row += 1
    est.put(row, 1, "Travel and expenses budget (billed at cost)", "label")
    est.put(row, 2, t["travel_budget"], "input_money")
    travel_ref = f"Estimate!$B${row}"

    # --- SOW Contract Sheet (the client's view) ---------------------------------------------------
    cs = Sheet("SOW Contract Sheet", widths={1: 40, 2: 40, 3: 34, 4: 10, 5: 9, 6: 14}, freeze="A5", tab="D6006F",
               print_titles="$4:$4")
    cs.put(1, 1, f"{title} {reference} · {client}", "title")
    cs.put(2, 1, f"What the client sees: the work, what it delivers, what the client provides, days and fees in {cur}. "
                 "No internal cost or margin.", "note")
    for c, h in enumerate(["Work item", "Deliverable", "Client provides", "Where", "Days", f"Fee ({cur})"], 1):
        cs.put(4, c, h, "header")
    r = 5
    fee_rows = []
    for b, start, end, total_row, line_rows in bucket_rows:
        for c in range(1, 7):
            cs.put(r, c, b["name"] if c == 1 else None, "group")
        r += 1
        for src in range(start, end + 1):
            kind = est.rows.get(src, {}).get(7, ("",))[0]
            if kind == "Yes":
                continue
            line = next((x for rr, x in line_rows if rr == src), None)
            name = line["name"] if line else "Project management"
            cs.put(r, 1, name, "wrap")
            cs.put(r, 2, line.get("deliverable", "") if line else "Planning, coordination and reporting", "wrap")
            cs.put(r, 3, (line.get("dependency") or "") if line else "", "wrap")
            cs.put(r, 4, "On site" if line and line.get("where") == "onsite" else "Remote", "text")
            hours = line["hours"] if line else b["pm"]["hours"]
            price = line["price"] if line else b["pm"]["price"]
            cs.put(r, 5, F(f"ROUND(Estimate!{col(HR)}{src}/{hpd},1)", xround(hours / hpd, 1)), "hours")
            cs.put(r, 6, F(f"Estimate!{col(FE)}{src}", price), "money")
            r += 1
        cs.put(r, 1, f"Total: {b['name']}", "total")
        for c in (2, 3, 4):
            cs.put(r, c, None, "total")
        cs.put(r, 5, F(f"ROUND(Estimate!{col(HR)}{total_row}/{hpd},1)", b["days"]), "total_hours")
        cs.put(r, 6, F(f"Estimate!{col(FE)}{total_row}", b["price"]), "total_money")
        fee_rows.append(r)
        r += 2
    if t["discount"]:
        cs.put(r, 1, "List price", "label")
        cs.put(r, 6, F(f"Estimate!{summary['list']}", t["list_price"]), "money")
        r += 1
        cs.put(r, 1, "Discount", "label")
        cs.put(r, 6, F(f"-Estimate!{summary['disc']}", -t["discount"]), "money")
        r += 1
    cs.put(r, 1, "Total fee", "total")
    for c in (2, 3, 4, 5):
        cs.put(r, c, None, "total")
    cs.put(r, 6, F(f"Estimate!{summary['fee']}", t["price"]), "total_money")
    r += 2
    optional_rows = [(rr, x) for *_, line_rows in bucket_rows for rr, x in line_rows if x["optional"]]
    if optional_rows:
        cs.put(r, 1, "Optional extras, priced separately", "group")
        for c in range(2, 7):
            cs.put(r, c, None, "group")
        r += 1
        for src, line in optional_rows:
            cs.put(r, 1, line["name"], "wrap")
            cs.put(r, 2, line.get("deliverable", ""), "wrap")
            cs.put(r, 3, line.get("dependency") or "", "wrap")
            cs.put(r, 4, "On site" if line["where"] == "onsite" else "Remote", "text")
            cs.put(r, 5, F(f"ROUND(Estimate!{col(HR)}{src}/{hpd},1)", xround(line["hours"] / hpd, 1)), "hours")
            cs.put(r, 6, F(f"Estimate!{col(FE)}{src}", line["price"]), "money")
            r += 1
    if t["onsite_days"]:
        r += 1
        cs.put(r, 1, "Travel and expenses: charged at cost as incurred", "label")
        cs.put(r, 6, F(travel_ref, t["travel_budget"]), "money")
        cs.put(r, 2, "Estimate", "note")

    # --- Payment schedule --------------------------------------------------------------------------
    pay = Sheet("Payment schedule", widths={1: 46, 2: 16}, tab="D6006F")
    pay.put(1, 1, f"Payment schedule ({cur})", "title")
    pay.put(3, 1, "Invoice" if result["payments"]["kind"] == "milestones" else "Month", "header")
    pay.put(3, 2, "Amount", "header")
    rows = result["payments"]["rows"]
    p = 4
    if result["payments"]["kind"] == "milestones" and rows:
        fees_by_bucket = {b["id"]: f"Estimate!{col(FE)}{tr}" for b, _, _, tr, _ in bucket_rows}
        for i, item in enumerate(rows):
            pay.put(p, 1, item["label"], "wrap")
            if i == len(rows) - 1:
                formula = f"Estimate!{summary['fee']}" + ("-SUM(B4:B{})".format(p - 1) if i else "")
            else:
                ids = item.get("buckets", [])
                parts = "+".join(fees_by_bucket[x] for x in ids if x in fees_by_bucket) or "0"
                formula = f"ROUND(({parts})*(1-Estimate!$H$2),0)"
            pay.put(p, 2, F(formula, item["amount"]), "money")
            p += 1
    else:
        for item in rows:
            pay.put(p, 1, item["label"], "text")
            pay.put(p, 2, item["amount"], "money")
            p += 1
        pay.put(p + 1, 1, "Spread from each bucket's weeks when the workbook was exported; edit the amounts if the plan changes.", "note")
    pay.put(p, 1, "Total", "total")
    pay.put(p, 2, F(f"SUM(B4:B{p - 1})" if p > 4 else "0", t["price"]), "total_money")

    # --- Pro forma (budget) ------------------------------------------------------------------------
    pf = Sheet("Pro forma", widths={1: 40, 2: 13, 3: 14, 4: 14, 5: 14, 6: 13, 7: 14, 8: 12, 9: 14, 10: 12}, freeze="B5",
               tab="0E3D26")
    pf.put(1, 1, f"Pro forma: the budget for {reference} · internal", "title")
    pf.put(2, 1, "The budget comes from the estimate. Fill in the yellow actuals as the work is done to see what is left.", "note")
    for c, h in enumerate(["Bucket", "Budget hours", f"Budget cost ({cur})", f"Fee ({cur})", "Planned margin",
                           "Actual hours", f"Actual cost ({cur})", "Hours left", "Cost left", "Budget used"], 1):
        pf.put(4, c, h, "header")
    pf.heights[4] = 30
    q = 5
    for b, _, _, tr, _ in bucket_rows:
        pf.put(q, 1, b["name"], "text")
        pf.put(q, 2, F(f"Estimate!{col(HR)}{tr}", b["hours"]), "hours")
        pf.put(q, 3, F(f"Estimate!{col(CO)}{tr}", b["cost"]), "money")
        pf.put(q, 4, F(f"Estimate!{col(FE)}{tr}", b["price"]), "money")
        pf.put(q, 5, F(f"D{q}-C{q}", b["margin"]), "money")
        pf.put(q, 6, None, "input_hours")
        pf.put(q, 7, None, "input_money")
        pf.put(q, 8, F(f"B{q}-F{q}", b["hours"]), "hours")
        pf.put(q, 9, F(f"C{q}-G{q}", b["cost"]), "money")
        pf.put(q, 10, F(f"IF(C{q}=0,0,G{q}/C{q})", 0), "percent")
        q += 1
    pf.put(q, 1, "Travel and expenses (billed at cost)", "text")
    pf.put(q, 3, F(travel_ref, t["travel_budget"]), "money")
    pf.put(q, 7, None, "input_money")
    pf.put(q, 9, F(f"C{q}-G{q}", t["travel_budget"]), "money")
    q += 1
    pf.put(q, 1, "Total", "total")
    for c, style in ((2, "total_hours"), (3, "total_money"), (4, "total_money"), (5, "total_money"), (6, "total_hours"),
                     (7, "total_money"), (8, "total_hours"), (9, "total_money")):
        pf.put(q, c, F(f"SUM({col(c)}5:{col(c)}{q - 1})", None), style)
    pf.put(q, 10, F(f"IF(C{q}=0,0,G{q}/C{q})", 0), "total_percent")
    q += 3
    for c, h in enumerate(["Role", "Budget hours", f"Budget cost ({cur})", "Actual hours", "Hours left"], 1):
        pf.put(q, c, h, "header")
    q += 1
    rng = lambda c: f"Estimate!{col(c)}{first_data}:{col(c)}{last_data}"
    for code in used:
        c = role_col[code]
        hours = next((x["hours"] for x in result["by_role"] if x["code"] == code), 0)
        pf.put(q, 1, f"{roles[code]['name']} ({code})", "text")
        pf.put(q, 2, F(f'SUMPRODUCT({rng(5)},{rng(c)},--({rng(7)}<>"Yes"))', hours), "hours")
        pf.put(q, 3, F(f"ROUND(B{q}*Estimate!{col(c)}$5,0)", xround(hours * roles[code]["cost"])), "money")
        pf.put(q, 4, None, "input_hours")
        pf.put(q, 5, F(f"B{q}-D{q}", hours), "hours")
        q += 1

    role_rows = {code: q - len(used) + i for i, code in enumerate(used)}   # the Pro forma's role rows
    summary_sheet = _summary(result, title=title, client=client, reference=reference, summary=summary, hr=HR, fe=FE,
                             co=CO, bucket_rows=bucket_rows, role_rows=role_rows, roles=roles, hpd=hpd)
    return workbook([summary_sheet, est, cs, pay, pf, rates], title=f"{title} {reference}", author=author, currency=cur)


def _summary(result: dict, *, title: str, client: str, reference: str, summary: dict, hr: int, fe: int, co: int,
             bucket_rows: list, role_rows: dict, roles: dict, hpd: float) -> Sheet:
    """The first sheet: the price, the margin against the minimum, and where the days and money go."""
    t = result["totals"]
    sh = Sheet("Summary", widths={1: 3, 2: 34, 3: 16, 4: 16, 5: 16, 6: 14, 7: 14}, grid=False, tab="FAE35F")
    sh.put(1, 2, f"{title} {reference}", "kpi_text")
    sh.put(2, 2, f"{client} · {result['profile']['label']} · internal: cost and margin are not for the client", "kpi_label")
    total_hours = "+".join(f"Estimate!{col(hr)}{r}" for *_, r, _ in bucket_rows) or "0"
    kpis = [("Fee", F(f"Estimate!{summary['fee']}", t["price"]), "kpi_money"),
            ("Cost", F(f"Estimate!{summary['cost']}", t["cost"]), "kpi_money"),
            ("Margin", F(f"Estimate!{summary['margin']}", t["margin"]), "kpi_money"),
            ("Margin %", F(f"Estimate!{summary['pct']}", t["margin_pct"]), "kpi_percent"),
            ("Days of effort", F(f"ROUND(({total_hours})/{hpd},1)", t["days"]), "kpi_text")]
    for i, (label, value, style) in enumerate(kpis):
        sh.put(4, 2 + i, label, "kpi_label")
        sh.put(5, 2 + i, value, style)
    sh.heights[5] = 26
    sh.put(6, 2, F(f'IF(Estimate!{summary["pct"]}<Estimate!$J$2,"Below the minimum margin of "&TEXT(Estimate!$J$2,"0%")&": needs commercial approval",'
                   f'"At or above the minimum margin of "&TEXT(Estimate!$J$2,"0%"))',
                   ("Below" if result["below_minimum"] else "At or above") + f" the minimum margin of {result['minimum_margin']:.0%}"
                   + (": needs commercial approval" if result["below_minimum"] else "")),
           "warn" if result["below_minimum"] else "label")
    r = 8
    for c, h in enumerate(["Stage", "Days", "Fee", "Cost", "Margin %"], 2):
        sh.put(r, c, h, "header")
    first = r + 1
    for b, _, _, tr, _ in bucket_rows:
        r += 1
        sh.put(r, 2, b["name"], "text")
        sh.put(r, 3, F(f"ROUND(Estimate!{col(hr)}{tr}/{hpd},1)", xround(b["hours"] / hpd, 1)), "hours")
        sh.put(r, 4, F(f"Estimate!{col(fe)}{tr}", b["price"]), "money")
        sh.put(r, 5, F(f"Estimate!{col(co)}{tr}", b["cost"]), "money")
        sh.put(r, 6, F(f"IF(D{r}=0,0,(D{r}-E{r})/D{r})", b["margin"] / b["price"] if b["price"] else 0), "percent")
    r += 1
    sh.put(r, 2, "Total before discount", "total")
    stage_days = sum(xround(b["hours"] / hpd, 1) for b, *_ in bucket_rows)
    for c, style, value in ((3, "total_hours", stage_days), (4, "total_money", t["list_price"]), (5, "total_money", t["cost"])):
        sh.put(r, c, F(f"SUM({col(c)}{first}:{col(c)}{r - 1})", value), style)
    sh.put(r, 6, None, "total")
    r += 3
    for c, h in enumerate(["Role", "Days", "Cost"], 2):
        sh.put(r, c, h, "header")
    for code, pr in role_rows.items():
        r += 1
        hours = next((x["hours"] for x in result["by_role"] if x["code"] == code), 0)
        sh.put(r, 2, f"{roles[code]['name']} ({code})", "text")
        sh.put(r, 3, F(f"ROUND('Pro forma'!B{pr}/{hpd},1)", xround(hours / hpd, 1)), "hours")
        sh.put(r, 4, F(f"'Pro forma'!C{pr}", xround(hours * roles[code]["cost"])), "money")
    return sh


# --- reading an edited workbook back --------------------------------------------------------------------

import io as _io
import re as _re
import zipfile as _zipfile
from xml.etree import ElementTree as _ET

_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}Relationship"


class WorkbookRefused(Exception):
    pass


def _sheet_cells(content: bytes, sheet_name: str) -> dict[tuple[int, int], object]:
    """Cell values of one sheet as {(row, column): value}, as Excel saved them (shared or inline strings,
    numbers, the cached results of formulas)."""
    try:
        z = _zipfile.ZipFile(_io.BytesIO(content))
        book = _ET.fromstring(z.read("xl/workbook.xml"))
        rels = {r.get("Id"): r.get("Target") for r in _ET.fromstring(z.read("xl/_rels/workbook.xml.rels")).iter(_REL)}
        sheet = next((s for s in book.find("m:sheets", _NS) if s.get("name") == sheet_name), None)
        if sheet is None:
            raise WorkbookRefused(f"The workbook has no “{sheet_name}” sheet: import the workbook downloaded from this draft.")
        target = rels[sheet.get(f"{{{_NS['r']}}}id")].lstrip("/")
        path = target if target.startswith("xl/") else f"xl/{target}"
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in _ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")))
        cells = {}
        for c in _ET.fromstring(z.read(path)).iter(f"{{{_NS['m']}}}c"):
            letters, number = _re.match(r"([A-Z]+)(\d+)", c.get("r")).groups()
            column = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(letters)))
            kind, v = c.get("t"), c.find("m:v", _NS)
            if kind == "inlineStr":
                value = "".join(t.text or "" for t in c.iter(f"{{{_NS['m']}}}t"))
            elif v is None:
                continue
            elif kind == "s":
                value = shared[int(v.text)]
            elif kind in ("str", "e"):
                value = v.text or ""
            elif kind == "b":
                value = v.text == "1"
            else:
                value = float(v.text)
            cells[(int(number), column)] = value
        return cells
    except WorkbookRefused:
        raise
    except Exception as e:
        raise WorkbookRefused(f"The file could not be read as an Excel workbook ({type(e).__name__}).") from e


def _num(value, default: float = 0.0) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    try:
        return float(str(value).replace(",", "")) if str(value).strip() else default
    except ValueError:
        return default


def read_back(content: bytes, current: dict, computed: dict, card: dict) -> tuple[dict, list[str]]:
    """The estimate as edited in Excel: hours, quantities, lines added or removed, wording, optional extras,
    project management share and discount. Rates and every price are recalculated by the app; a rate changed in
    the workbook is not used. `current` is the estimate input in the app, `computed` its worked-out result."""
    cells = _sheet_cells(content, "Estimate")
    text = lambda r, c: " ".join(str(cells.get((r, c), "") or "").split())
    header_row = next((r for (r, c), v in cells.items() if c == 1 and str(v).strip() == "Bucket / work item"), None)
    if header_row is None:
        raise WorkbookRefused("The Estimate sheet's header row is missing: import the workbook downloaded from this draft.")
    heads = {c: str(v).strip() for (r, c), v in cells.items() if r == header_row}
    by_head = {h: c for c, h in heads.items()}
    need = ["Deliverable", "Client provides", "Where", "Qty", "Unit", "Optional", "Fixed fee", "Fixed cost",
            "Row ID (do not edit)"]
    missing = [h for h in need if h not in by_head]
    if missing:
        raise WorkbookRefused(f"The Estimate sheet is missing the column(s): {', '.join(missing)}.")
    roles = {c: m.group(1) for c, h in heads.items() if (m := _re.search(r"\(([A-Z][A-Z0-9]{0,5})\)$", h))
             and m.group(1) in card["roles"]}
    idc = by_head["Row ID (do not edit)"]
    comment_c = by_head.get("Comment")

    old_lines = {x["id"]: (b["id"], x) for b in current["buckets"] for x in b["lines"]}
    shown = {x["id"]: x for b in computed["buckets"] for x in b["lines"] if x["active"]}
    est = {"profile": current.get("profile"), "discount": current.get("discount", 0),
           "pm_share": current.get("pm_share", 0.1),
           "buckets": [{k: v for k, v in b.items() if k != "lines"} | {"lines": []} for b in current["buckets"]]}
    buckets = {b["id"]: b for b in est["buckets"]}
    changes: list[str] = []
    seen: set[str] = set()
    bucket = None
    last = max(r for r, _ in cells)
    for r in range(header_row + 1, last + 1):
        rid, name = text(r, idc), text(r, 1)
        if name in ("List price",) and not rid:
            break
        if rid.startswith("bucket:"):
            bucket = buckets.get(rid[7:])
            if bucket and name and name != bucket["name"]:
                changes.append(f"Renamed “{bucket['name']}” to “{name}”")
                bucket["name"] = name
            continue
        if rid.startswith(("pm:", "total:")) or bucket is None or not name:
            continue
        effort = {code: _num(cells.get((r, c))) for c, code in roles.items() if _num(cells.get((r, c))) > 0}
        row = {"name": name, "deliverable": text(r, by_head["Deliverable"]),
               "dependency": text(r, by_head["Client provides"]),
               "where": "onsite" if text(r, by_head["Where"]).lower().startswith("on") else "remote",
               "qty": _num(cells.get((r, by_head["Qty"])), 1), "unit": text(r, by_head["Unit"]),
               "optional": text(r, by_head["Optional"]).lower() in ("yes", "y", "true", "1"),
               "effort": effort, "fixed_price": round(_num(cells.get((r, by_head["Fixed fee"])))),
               "fixed_cost": round(_num(cells.get((r, by_head["Fixed cost"])))),
               "comment": text(r, comment_c) if comment_c else ""}
        if rid in old_lines and rid not in seen:
            seen.add(rid)
            old, was = old_lines[rid][1], shown.get(rid, old_lines[rid][1])
            line = dict(old) | {k: row[k] for k in ("name", "deliverable", "dependency", "unit", "optional", "effort",
                                                  "fixed_price", "fixed_cost", "comment")}
            if old.get("qty_from") and row["qty"] != was.get("qty"):
                line.pop("qty_from")          # the person set the quantity by hand
            line["qty"] = row["qty"] if not line.get("qty_from") else old.get("qty", 1)
            if old.get("where_from") and row["where"] != was.get("where"):
                line.pop("where_from")
            line["where"] = row["where"] if not line.get("where_from") else old.get("where", "remote")
            if row["effort"] != old.get("effort") or row["qty"] != was.get("qty"):
                line["suggested"] = False     # the person's own numbers
            what = [label for key, label in (("name", "name"), ("effort", "hours"), ("qty", "quantity"),
                                             ("deliverable", "deliverable"), ("dependency", "what the client provides"),
                                             ("optional", "optional"), ("where", "where"), ("fixed_price", "fixed fee"))
                    if (row[key] if key in row else None) != (was.get(key) if key in ("qty", "where") else old.get(key))]
            if what:
                changes.append(f"“{name}”: {', '.join(what)} changed")
            buckets[old_lines[rid][0]]["lines"].append(line) if old_lines[rid][0] in buckets else bucket["lines"].append(line)
        else:   # a row added in Excel
            new_id = _re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30] or "line"
            n, ids = 2, set(old_lines) | {x["id"] for b in est["buckets"] for x in b["lines"]}
            base = new_id
            while new_id in ids or not new_id[0].isalnum():
                new_id, n = f"{base}-{n}", n + 1
            bucket["lines"].append(row | {"id": new_id, "suggested": False, "basis": "Added in Excel"})
            changes.append(f"Added “{name}” to {bucket['name']}")
    for rid, (bid, old) in old_lines.items():   # lines in the workbook before, gone now
        if rid not in seen and rid in shown:
            changes.append(f"Removed “{old['name']}”")
        elif rid not in seen and bid in buckets:  # not written to the workbook (does not apply now): kept
            buckets[bid]["lines"].append(old)
    for key, column, label in (("pm_share", 6, "Project management share"), ("discount", 8, "Discount")):
        value = cells.get((2, column))
        if isinstance(value, float) and abs(value - (current.get(key) or 0)) > 1e-6:
            est[key] = value
            changes.append(f"{label} set to {value:.0%}")
    rate_changed = False
    try:
        rates = _sheet_cells(content, "Rates")
        for (r, c), v in rates.items():
            if c == 1 and isinstance(v, str) and v in card["roles"]:
                if _num(rates.get((r, 4))) != card["roles"][v]["cost"] or _num(rates.get((r, 5))) != card["roles"][v]["rate"]:
                    rate_changed = True
    except WorkbookRefused:
        pass
    if rate_changed:
        changes.append("Rate changes in the workbook were not used: rates come from PQP's rate card (Rates page)")
    return est, changes
