"""Uranium third batch: download the nine user-approved reports (1 Jan 2027: 'Yes, prepare it'), and list Cameco / Denison SEC filings to find copies of
five reports already summarised. SEC files use SEC_USER_AGENT (read by edgar_fetch.py; sent to sec.gov only). A refusal is reported, never retried."""
import sys, json
from concurrent.futures import ThreadPoolExecutor
import uranium_download_20261231 as D
D.ROOT = ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/uranium3_20270101"
S, X = D.S, D.X
F = {
 "Cameco_AIF_2025.htm": S + "1009001/000119312526116229/d34605dex991.htm",
 "Denison_AIF_2025.htm": S + "1063259/000110465926036912/dnn-20251231xex99d1.htm",
 "Waterbury_PEA_2020.htm": S + "1063259/000110465920140812/tm2039532d1_ex99-1.htm",
 "HorseshoeRaven_TRS_2022.htm": S + "1334933/000143774923001598/ex_465792.htm",
 "NicholsRanch_TR_amended_2023.htm": S + "1385849/000106299323005315/exhibit99-1.htm",
 "DeweyBurdock_TRS_20250106.htm": S + "1500881/000121390025004005/ea022753801ex96-1_encore.htm",
 "Tiris_BFS_Presentation_ASX_20261019.pdf": X + "20261019/pdf/075gl5hzfs365n.pdf",
 "Churchrock_PEA_Release_20240111.htm": "https://laramide.com/laramide-pea-confirms-potential-for-long-life-low-cost-in-situ-recovery-uranium-operation-at-churchrock-project-new-mexico-usa/",
 "Norasa_MDA_Q1_2026.pdf": "https://asarianenergy.com/wp-content/uploads/Q1ManagementDicsussionAndAnalysis2026.pdf",
}
PAGES = {"asarian_home": "https://asarianenergy.com/", "laramide_home": "https://laramide.com/",
         "sub_cameco": "https://data.sec.gov/submissions/CIK0001009001.json", "sub_denison": "https://data.sec.gov/submissions/CIK0001063259.json"}
if __name__ == "__main__":
    _get = D.get
    def get(n, u, f):
        if "data.sec.gov" in u:   # same User-Agent rule as www.sec.gov
            import os, urllib.request
            from edgar_fetch import UA
            p = f"{ROOT}/{f}/{n}"; os.makedirs(os.path.dirname(p), exist_ok=True)
            if not os.path.exists(p): open(p, "wb").write(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA}), timeout=60).read())
            return "ok    " + n
        return _get(n, u, f)
    with ThreadPoolExecutor(4) as ex:
        for m in ex.map(lambda j: get(*j), [(n, u, "") for n, u in F.items()] + [(n + ".html", u, "_pages") for n, u in PAGES.items()]): print(m, flush=True)
    import os
    open(f"{ROOT}/_source_urls.txt", "w", encoding="utf-8").write("".join(f"{n} {u}\n" for n, u in F.items() if os.path.exists(f"{ROOT}/{n}")))
