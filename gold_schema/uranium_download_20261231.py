"""Uranium build-out: download the user-approved study documents (31 Dec 2026: 'Batch 1 + missing six'). SEC files use the SEC_USER_AGENT that edgar_fetch.py reads;
that value goes to sec.gov only. A refusal (401/403/429) is reported and not retried. Files that exist are not fetched again."""
import os, sys, time, urllib.request, urllib.error, urllib.parse
from concurrent.futures import ThreadPoolExecutor
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/uranium_20261231"
S = "https://www.sec.gov/Archives/edgar/data/"; X = "https://announcements.asx.com.au/asxpdf/"
F = {
 "RookI_CostUpdate_20240801.htm": S + "1698535/000127956924000951/ex991.htm",
 "WheelerRiver_CapexUpdate_20260102.pdf": "https://denisonmines.com/site/assets/files/7275/dmc-pr-2026_01_02_-_capex_update.pdf",
 "PLS_EngineeringReview_ASX_20250828.pdf": X + "20250828/pdf/06nhbvp3gs629s.pdf",
 "McArthurRiver_TR_NI43101_20260930.pdf": "https://www.cameco.com/sites/default/files/documents/cameco-2026-mcarthur-technical-report_0.pdf",
 "CigarLake_TR_NI43101_20240322.pdf": "https://www.cameco.com/sites/default/files/documents/cameco-2023-cigar-lake-technical-report.pdf",
 "PinyonPlain_PFS_amended_20240306.htm": S + "1385849/000106299324006946/exhibit99-1.htm",
 "Honeymoon_AnnualReport_ASX_20260827.pdf": X + "20260827/pdf/0738ycshbghw8h.pdf",
 "Tumas_CorporateUpdate_20250520.pdf": "https://deepyellow.com.au/wp-content/uploads/CorporateUpdate2025CanaccordConferenceRevised20May25.pdf",
 "Tumas_DFSReview_20231212.pdf": "https://deepyellow.com.au/wp-content/uploads/DFSReviewStrengthensTumasProjectsFlagshipStatus12Dec23.pdf",
 "Roughrider_IA_SK1300_20241105.pdf": "https://www.uraniumenergy.com/_resources/reports/UEC-SK-1300-Technical-Report-November-2024.pdf",
 "Midwest_PEA_Release_20250806.htm": S + "1063259/000165495425009107/dmc-pr20250806midwestproj.htm",
 "Westmoreland_PEA_ASX_20260723.pdf": X + "20260723/pdf/071z6m4klzx78r.pdf",
 "Samphire_Scoping_ASX_20231214.pdf": X + "20231214/pdf/05ykb50nx0pkyp.pdf",
 "Inkai_TR_NI43101_20241112.pdf": "https://cameco.com/sites/default/files/documents/Cameco-2024-Inkai-Technical%20Report.pdf",
 "RocaHonda_TR_2022.htm": S + "1385849/000106299322007378/exhibit99-6.htm",
 "Etango_DFS_ASX_20221206.pdf": X + "20221206/pdf/45jhfb63s09hlj.pdf",
 "Etango_FID_ASX_20261023.pdf": X + "20261023/pdf/075p49pcb9dz29.pdf",
 "Dasa_FS_NI43101_amended_20260113.pdf": "https://s29.q4cdn.com/426815530/files/doc_downloads/technical-reports/2026/2024-03-22-Global-Atomic-Dasa-Feasibility-Report-Final-Review-amended-January-13-2026-final.pdf",
 "Letlhakane_Scoping_ASX_202503.pdf": "https://wcsecure.weblink.com.au/pdf/LOT/02923539.pdf",
 "Kayelekera_Restart_ASX_202410.pdf": "https://wcsecure.weblink.com.au/pdf/LOT/02869427.pdf",
 "LostCreek_TRS_20251231.htm": S + "1375205/000110465926025923/urg-20251231xex96d1.htm",
}
PAGES = {   # pages read only to find a document link
 "honeymoon": "https://bossenergy.com/honeymoon-project", "cameco_mcarthur": "https://www.cameco.com/invest/financial-information/technical-reports",
 "cigar": "https://www.cameco.com/media/media-library/documents/cigar-lake-2023-technical-report", "toro": "https://www.toroenergy.com.au/investors/asx-announcements/",
 "tumas": "https://deepyellow.com.au/projects/namibia/tumas-project/", "pinyon": S + "1385849/000106299324006946/",
}


def get(name, url, folder):
    path = os.path.join(ROOT, folder, name)
    if os.path.exists(path): return f"have  {name}"
    if urllib.parse.urlparse(url).hostname == "www.sec.gov":
        from edgar_fetch import UA
    else: UA = "document-fetch/1.0"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=90) as r: b, ct = r.read(), r.headers.get("content-type", "")
    except urllib.error.HTTPError as e: return f"REFUSED/ERROR {e.code} {name}"
    except Exception as e: return f"ERROR {type(e).__name__} {name}"
    if name.endswith(".pdf") and b[:5] != b"%PDF-": return f"NOT A PDF ({ct}, {len(b)} bytes) {name}"
    os.makedirs(os.path.dirname(path), exist_ok=True); open(path, "wb").write(b); return f"ok    {name} {len(b):,} bytes"


if __name__ == "__main__":
    jobs = [(n, u, "") for n, u in F.items()] + [(n + ".html", u, "_pages") for n, u in PAGES.items()]
    with ThreadPoolExecutor(4) as ex:
        for m in ex.map(lambda j: get(*j), jobs): print(m, flush=True)
    open(f"{ROOT}/_source_urls.txt", "w", encoding="utf-8").write("".join(f"{n} {u}\n" for n, u in F.items() if os.path.exists(f"{ROOT}/{n}")))
