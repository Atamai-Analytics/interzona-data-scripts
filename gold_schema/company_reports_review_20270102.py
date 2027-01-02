"""Puts the facts pulled from the trial reports into one workbook for the user to review. Changes nothing in the database."""
import glob, json, os, openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from company_reports_check_20270102 import num, H, DOTS
NAME = {"Ivanhoe": "Ivanhoe Mines", "Capstone": "Capstone Copper", "NickelInd": "Nickel Industries", "Harita": "Harita Nickel", "Northam": "Northam Platinum", "Jupiter": "Jupiter Mines", "Champion": "Champion Iron"}
MAIN = ["revenue", "operating_income", "net_income", "total_assets", "cash_and_equivalents", "total_debt", "total_equity", "operating_cash_flow", "capital_expenditures"]
D = {os.path.basename(f)[:-5]: json.load(open(f, encoding="utf8")) for f in sorted(glob.glob(H + "/*.json"))}
yr = lambda m: str(m["period_end"])[:4]
wb = openpyxl.Workbook(); s0 = wb.active; s0.title = "Summary"; A, M, N, Q = [], [], [], []
s0.append(["Company", "Years of accounts", "Account figures", "Output figures", "Notes", "Gaps and problems listed"])
for c, J in D.items():
    n = NAME.get(c, c); s0.append([n, ", ".join(sorted(yr(s) for s in J["statements"])), sum(len(s["items"]) for s in J["statements"]), len(J["metrics"]), len(J["notes"]), len(J["problems"])])
    for s in sorted(J["statements"], key=lambda s: s["period_end"]):
        def v(k):
            x = s["items"].get(k); return None if not x else round(num(x["printed"], c in DOTS) * x.get("scale", s["scale"]) / 1e6, 2)
        A.append([n, s["period_end"], s["currency"]] + [v(k) for k in MAIN] + [s["basis"], s["file"]])
    M += [[n, m["period_end"], m["asset"], m["commodity"], m["metric"].replace("_", " "), num(m["printed"], c in DOTS), m["unit"], m.get("basis"), m["file"], m["page"]] for m in sorted(J["metrics"], key=lambda m: (m["asset"], m["commodity"], m["metric"], m["period_end"]))]
    N += [[n, x["topic"], x["text"], x["file"], x["page"]] for x in J["notes"]]; Q += [[n, x if isinstance(x, str) else json.dumps(x, ensure_ascii=False)] for x in J["problems"]]
def sheet(t, h, rows, w):
    s = wb.create_sheet(t); s.append(h); [s.append(r) for r in rows]; s.freeze_panes = "B2"; s.auto_filter.ref = s.dimensions
    for i, x in enumerate(w): s.column_dimensions[chr(65 + i)].width = x
sheet("Useful notes", ["Company", "Topic", "Note", "File", "Page"], N, [20, 12, 110, 40, 7])
sheet("Accounts (millions)", ["Company", "Year end", "Currency"] + [k.replace("_", " ").capitalize() for k in MAIN] + ["Basis", "File"], A, [20, 12, 9] + [14] * 9 + [50, 40])
sheet("Mine output and costs", ["Company", "Year end", "Mine or plant", "Mineral", "Measure", "Value", "Unit", "Basis", "File", "Page"], M, [20, 12, 28, 20, 22, 14, 18, 50, 40, 7])
sheet("Gaps and problems", ["Company", "What is missing or unclear"], Q, [20, 140])
for s in wb:
    for c in s[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F3864")
    for r in s.iter_rows():
        for c in r:
            c.alignment = Alignment(vertical="top", wrap_text=True)
            if isinstance(c.value, float): c.number_format = "#,##0.##"
for k, x in zip("ABCDEF", (22, 34, 16, 16, 10, 24)): s0.column_dimensions[k].width = x
wb.save("company_reports_review_20270102.xlsx")
for r in s0.iter_rows(values_only=True): print(*r, sep=" | ")
for r in A: print(*r[:12], sep=" | ")
