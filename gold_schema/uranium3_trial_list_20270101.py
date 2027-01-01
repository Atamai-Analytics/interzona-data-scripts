"""Review list of the third uranium batch (reads the spec and the database; writes an xlsx, changes nothing)."""
import uranium3_report_spec_20270101 as S
from load_gbase_grids_20261222 import connect
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
g, c = connect(); W = Workbook(); W.remove(W.active)
def sheet(name, head, rows, widths):
    w = W.create_sheet(name); w.append(head); [w.append(r) for r in rows]; w.freeze_panes = "A2"; w.auto_filter.ref = w.dimensions
    for x in w[1]: x.font = Font(bold=True, color="FFFFFF"); x.fill = PatternFill("solid", fgColor="1F3A4D")
    for i, v in enumerate(widths, 1): w.column_dimensions[get_column_letter(i)].width = v
    for r in w.iter_rows(min_row=2):
        for x in r: x.alignment = Alignment(wrap_text=True, vertical="top")
c.execute("SELECT project_id, name, status FROM core.projects WHERE project_id=ANY(%s)", ([d["prj"] for d in S.DOCS if d["prj"] != "NEW"],)); N = {r[0]: r[1:] for r in c.fetchall()}
nm = lambda d: d["pname"] if d["prj"] == "NEW" else N[d["prj"]][0]
sheet("Summaries", ["Project", "New project?", "Report", "Report date", "Summary for the library"], [[nm(d), "yes" if d["prj"] == "NEW" else "", d["title"], d["pdate"], d["text"]] for d in S.DOCS], [34, 10, 46, 12, 120])
sheet("Resources", ["Project", "Deposit", "Class", "Tonnage", "Unit", "Grade", "Unit", "Million lb U3O8", "Standard", "Where in the report"], [[nm(d), r[2], r[1], r[3], d["tu"], r[4], d["gu"], r[5], "JORC 2004" if r[2] in d.get("old", ()) else d["std"], d["page"]] for d in S.DOCS for r in d["rows"]], [34, 26, 12, 12, 13, 9, 12, 14, 12, 44])
sheet("Study figures", ["Project", "Figure", "Value", "Unit", "Explanation"], [[nm(d), f[0], f[1], f[2], f[3]] for d in S.DOCS for f in d["facts"]], [40, 24, 10, 18, 95])
sheet("Notes and warnings", ["Project", "Kind", "Note"], [[nm(d), k, n] for d in S.DOCS for k, n in d["notes"]], [40, 14, 130])
ch = []
for d in S.DOCS:
    if d["prj"] != "NEW" and d.get("status") and d["status"] != N[d["prj"]][1]: ch.append([nm(d), "Project status", N[d["prj"]][1] or "empty", d["status"], d["title"]])
for p in (4206, 4212, 4213): ch.append([N[p][0], "Map site", "none", {4206: "Valhalla (each deposit's figures go to its own site)", 4212: "Kintyre Group", 4213: "Yeelirrie"}[p], "Matched by name and position"])
ch += [["McClean Lake Mine", "Map site", "McClean Lake South (not mined)", "McClean Lake deposit (McClean North, Sue D, E, F)", "The figures are for these deposits"],
       ["Dewey Burdock Mine (site)", "Position", "centre of Edgemont town", "13 miles north-northwest of Edgemont, approximate", "January 2025 report"],
       ["Rabbit Lake Mine (site)", "Site status", "PRODUCER", "CARE_AND_MAINTENANCE", "No production since 2016"], ["Nichols Ranch ISL (site)", "Site status", "PROSPECT", "CARE_AND_MAINTENANCE", "Operations ceased in 2019"],
       ["Church Rock Mine (site)", "Site status", "PRODUCER", "PAST_PRODUCER", "Old underground mine; now part of the planned project"]]
for d in S.DOCS:
    for o in d["own"]:
        if o[0] == "fix":
            c.execute("SELECT owner_name, share_pct FROM core.project_ownership WHERE project_ownership_id=%s", (o[1],)); a = c.fetchone(); ch.append([nm(d), "Owner share", f"{a[0]}: {a[1] if a[1] is not None else 'not given'}", f"{o[3]}%", d["title"]])
        else: ch.append([nm(d), "New owner", "", f"{o[2]}: {str(o[3]) + '%' if o[3] is not None else 'share not stated'}", d["title"]])
c.execute("SELECT o.name, r.zone_name, r.classification, r.effective_date, r.tonnage, r.tonnage_unit, r.grade, r.grade_unit FROM core.resource_estimates r JOIN core.occurrences o USING(occurrence_id) WHERE r.resource_estimate_id=ANY(%s) ORDER BY 1,4,3", (S.GA_OLD,))
ch += [[r[0], "Older estimate switched off", f"{r[1]}, {r[2]}, {r[3]}: {float(r[4]) if r[4] is not None else '-'} {r[5] or ''} at {float(r[6]) if r[6] is not None else '-'} {r[7] or ''}", "kept but hidden", "Replaced by the owner's current statement"] for r in c.fetchall()]
for i, u in S.SEC.items():
    c.execute("SELECT title, source_url FROM docs.documents WHERE document_id=%s", (i,)); a = c.fetchone(); ch.append([f"Document {i}: {a[0][:80]}", "Source address", a[1], u, "Company site allows personal, non-commercial use only; same figures checked in the SEC copy"])
sheet("Changes to records", ["Record", "What", "Now", "After loading", "Reason"], ch, [48, 24, 60, 60, 60])
W.save("uranium3_trial_list_20270101.xlsx"); print({w.title: w.max_row - 1 for w in W}); 
c.execute("SELECT (SELECT count(*) FROM docs.documents WHERE created_by LIKE '%%uranium3%%'), (SELECT count(*) FROM core.companies WHERE created_by LIKE '%%uranium3%%'), (SELECT count(*) FROM core.resource_estimates WHERE resource_estimate_id=ANY(%s) AND is_active), (SELECT source_url FROM docs.documents WHERE document_id=1215)", (S.GA_OLD,)); print("nothing saved check:", c.fetchone()); g.rollback()
