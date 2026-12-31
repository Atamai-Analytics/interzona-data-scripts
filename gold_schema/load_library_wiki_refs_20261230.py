"""Library batch from the Wikipedia reference check, 30 Dec 2026 (RAG/Ingest/wiki_refs_20261230 -> RAG/Ingested/wiki_refs_20261230): USGS Professional Paper 1802
(2017, 22 chapters, one document each), USGS Open-File Report 2017-1155 (cobalt deposit styles), Benson et al. 2017 (lithium in calderas, CC BY 4.0) and
Galliski et al. 2022 (Pampean pegmatites, CC BY 4.0). Text only: the photographs in PP 1802 belong to others and are not loaded. Reference lists, contents and
notices are typed so that default searches skip them; the data tables printed after the reference lists stay searchable.
Usage: python -X utf8 load_library_wiki_refs_20261230.py --dry | --apply | --undo   (--apply expects the folder to have been moved to RAG/Ingested)"""
import json, re, subprocess, sys
from pathlib import Path
import pymupdf
from load_gbase_grids_20261222 import connect
HERE = Path(__file__).resolve().parent; RAG = Path("D:/CriticalMineralsDB/Documents/RAG"); TAG = "claude_wiki_refs_20261230"; SUB = "wiki_refs_20261230"
MODE = [a for a in sys.argv[1:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
MODE = MODE[0]; ROOT = RAG / ("Ingested" if MODE == "--apply" else "Ingest") / SUB
CH = {"a": ("Critical mineral resources of the United States: an introduction", 15), "b": ("Environmental considerations related to mining of nonfuel minerals", 24), "c": ("Antimony", 23), "d": ("Barite (barium)", 22),
      "e": ("Beryllium", 36), "f": ("Cobalt", 30), "g": ("Fluorine (fluorspar)", 48), "h": ("Gallium", 36), "i": ("Germanium and indium", 30), "j": ("Graphite", 32), "k": ("Lithium", 27), "l": ("Manganese", 34),
      "m": ("Niobium and tantalum", 38), "n": ("Platinum-group elements", 57), "o": ("Rare-earth elements", 34), "p": ("Rhenium", 36), "q": ("Selenium", 43), "r": ("Tellurium", 28), "s": ("Tin", 34), "t": ("Titanium", 28),
      "u": ("Vanadium", 37), "v": ("Zirconium and hafnium", 29)}   # chapter: (subject, page where its reference list starts)


def types(path, ref, front):
    """Section types by page. The page a reference list starts on stays BODY (it carries the end of the text)."""
    out = {"LEGAL": [], "TABLE_OF_CONTENTS": [], "REFERENCES": []}; d = pymupdf.open(path)
    for i, p in enumerate(d, 1):
        t = p.get_text(); w = max(len(t.split()), 1)
        if t.strip().startswith("For more information concerning this"): out["LEGAL"].append(i)
        elif front and i <= 4: out["LEGAL"].append(i)
        elif i <= 8 and re.search(r"^\s*(Contents|Figures|Tables)\s*$", t, re.M): out["TABLE_OF_CONTENTS"].append(i)
        elif ref and i > ref and 100 * len(re.findall(r"(?:19|20)\d\d[a-z]?, |accessed|, v\. \d|doi|https?://", t)) / w >= 2.5: out["REFERENCES"].append(i)
    return {k: v for k, v in out.items() if v}


def manifest():
    M = [{"file": f"pp1802{k}.pdf", "title": f"U.S. Geological Survey - Critical Mineral Resources of the United States (Professional Paper 1802, 2017), chapter {k.upper()}: {n} (US Government work, public domain; geology, deposits and resources, most figures date from about 2011-2013)",
          "domain": "RESEARCH", "dtype": "Government report", "pdate": "2017-12-19", "url": f"https://doi.org/10.3133/pp1802{k}", "label": f"USGS critical minerals 2017: {n}", "types": types(ROOT / f"pp1802{k}.pdf", r, True)} for k, (n, r) in CH.items()]
    for f, t, dt, date, url, label, ref in [
        ("ofr20171155.pdf", "Hitzman, Bookstrom, Slack and Zientek (USGS) - Cobalt: styles of deposits and the search for primary deposits (Open-File Report 2017-1155; US Government work, public domain)", "Government report", "2017-11-30", "https://doi.org/10.3133/ofr20171155", "USGS cobalt deposit styles 2017", (50, 53)),
        ("benson_2017_lithium_caldera.pdf", "Benson, Coble, Rytuba and Mahood - Lithium enrichment in intracontinental rhyolite magmas leads to Li deposits in caldera basins (Nature Communications 8, 270, 2017; CC BY 4.0)", "Journal article", "2017-08-16", "https://doi.org/10.1038/s41467-017-00234-y", "Lithium in caldera basins 2017", (9, 9)),
        ("galliski_2022_pampean_pegmatites.pdf", "Galliski, Marquez-Zavalia, Roda-Robles and von Quadt - The Li-bearing pegmatites from the Pampean Pegmatite Province, Argentina: metallogenesis and resources (Minerals 12, 841, 2022; CC BY 4.0)", "Journal article", "2022-06-30", "https://doi.org/10.3390/min12070841", "Pampean lithium pegmatites, Argentina 2022", (15, 17))]:
        M.append({"file": f, "title": t, "domain": "RESEARCH", "dtype": dt, "pdate": date, "url": url, "label": label, "types": {**types(ROOT / f, None, False), "REFERENCES": [list(ref)]}})
    return M


def main():
    g, c = connect()
    if MODE == "--undo":
        c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (TAG,)); c.execute("DELETE FROM docs.documents WHERE created_by = %s", (TAG,)); print("documents removed:", c.rowcount); g.commit(); return
    M = manifest(); man = ROOT / "manifest_wiki_refs_20261230.json"; man.write_text(json.dumps(M, ensure_ascii=False, indent=1), encoding="utf-8")
    c.execute("SELECT document_id, title FROM docs.documents WHERE source_url = ANY(%s)", ([m["url"] for m in M],)); print("already in the library:", c.fetchall())
    r = subprocess.run([sys.executable, "-X", "utf8", "rag_ingest_manifest.py", str(man), "--root", str(ROOT), "--by", TAG, *(["--dry"] if MODE == "--dry" else [])], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    print((r.stdout + r.stderr).strip()); assert r.returncode == 0


if __name__ == "__main__": main()
