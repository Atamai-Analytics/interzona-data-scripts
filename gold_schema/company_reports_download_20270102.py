"""Downloads the reports the user approved on 2 Jan 2027 for the producer trial. One file at a time per site, pauses between files, no retries on refusal.
Usage: python company_reports_download_20270102.py [Company ...]   (files already there are skipped)"""
import json, os, re, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
ROOT = r"D:\CriticalMineralsDB\Documents\Company_Reports_Trial_20270102"
R = json.load(open("data/company_report_links_20270102.json"))
P = {}
def pick(n, pat, skip=r"$^"): P[n] = [x for x, t in R[n] if re.search(pat, x, re.I) and not re.search(skip, x, re.I)]
B = "https://investors.boliden.com/sites/boliden-ir/files/pr/"
P["Boliden"] = [B + f + "-1.pdf" for f in ("202603040118", "202503192744", "202403050637", "202303076693", "202203086784")]
pick("Harita", r"\.pdf"); pick("Northam", r"download\.send")
pick("NickelInd", r"2025-Annual|-2020-Annual-Report"); pick("Champion", r"annual-report-fy20(2[2-6])|fy2025-annual")
pick("Jupiter", r"cproot/(1365|1317|1239|1164|1155|1100)/"); pick("Tharisa", r"annual-reports/202[2-6]/(tharisa-iar-202\d\.pdf|tharisa-ir-2024-web|tharisa-ir-2023\.pdf|annual-report-2022|tharisa-mineral)")
pick("Capstone", r"Q4-Report|Year-end-Report|Annual-Information|Annual-Information-Form|Cozamin")
P["Champion"].append("https://www.championiron.com/wp-content/uploads/2023/10/cia-technical-report-ni-43-101-2023-3813138-000000-40-era-0002-r00.pdf")
P["AMG"] = ["https://amg-nv.com/wp-content/uploads/AMG-2025-Annual-Report-1.pdf"]
P["Harita_more"] = ["https://api.tbpnickel.com/storage/images/investor/laporan%20keuangan/Laporan%20Keuangan%2031%20Desember%202025.pdf"]
N = "https://northam.co.za/downloads"
P["Northam_more"] = [N + "?task=download.send&id=%d&catid=%d&m=0" % x for x in ((1625, 189), (1609, 186), (1552, 99), (1643, 96))] + [N + "/send/" + x for x in ("173-2023/1522-annual-integrated-report-2023", "173-2023/1523-annual-financial-statements-2023", "162-2022/1462-annual-integrated-report-2022", "162-2022/1463-annual-financial-statements-2022")]
if os.path.exists("data/ivanhoe_links_20270102.json"): P["Ivanhoe"] = json.load(open("data/ivanhoe_links_20270102.json"))
def site(n):
    d = os.path.join(ROOT, n.split("_")[0]); os.makedirs(d, exist_ok=True); out = []
    for k, u in enumerate(P[n]):
        if k: time.sleep(10 if n in ("Capstone", "AMG") else 3)
        m = re.search(r"[?&]id=(\d+)", u); f = os.path.join(d, f"northam_{m.group(1)}.pdf" if m else urllib.request.unquote(u.split("/")[-1].split("?")[0]))
        if not f.lower().endswith(".pdf"): f += ".pdf"
        if os.path.exists(f): out.append((u, f, "had")); continue
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (compatible; research-reader/1.0)"}), timeout=120) as r: b = r.read()
            if b[:5] != b"%PDF-": out.append((u, "", "not a PDF: " + repr(b[:40]))); continue
            open(f + ".part", "wb").write(b); os.replace(f + ".part", f); out.append((u, f, f"{len(b)/1e6:.1f} MB"))
        except Exception as e:
            out.append((u, "", "FAILED " + str(e)[:80]))
            if re.search("403|429", str(e)): break
        print(n, out[-1][2], os.path.basename(f), flush=True)
    return n, out
if __name__ == "__main__":
    w = sys.argv[1:] or list(P)
    with ThreadPoolExecutor(5) as ex: res = dict(ex.map(site, w))
    log = os.path.join(ROOT, "downloads.json"); old = json.load(open(log)) if os.path.exists(log) else {}
    old.update(res); json.dump(old, open(log, "w"), indent=1)
    print("TOTAL", sum(len(v) for v in res.values()), "failed", [x for v in res.values() for x in v if not x[1]])
