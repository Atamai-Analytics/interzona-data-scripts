"""Wikipedia background pages for the 20 minerals on the final 2025 US list that USGS PP 1802 does not cover (30 Dec 2026).
Selected sections only, CC BY-SA 4.0: each document names the article, version, link, licence and that sections were selected; no images or tables.
Paragraphs with dated or stale production, reserve and price figures, and health/biology sections, are left out.
Usage: python -X utf8 load_library_wikipedia_20_20261230.py <folder with index.json + txt files> --dry | --apply | --undo"""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from load_gbase_grids_20261222 import connect
HERE = Path(__file__).resolve().parent; TAG = "claude_wikipedia_20_20261230"; ROOT = Path(sys.argv[1])
MODE = [a for a in sys.argv[2:] if a in ("--dry", "--apply", "--undo")]; assert len(MODE) == 1, __doc__
g, c = connect()
if MODE == ["--undo"]:
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (TAG,)); c.execute("DELETE FROM docs.documents WHERE created_by = %s", (TAG,)); print(c.rowcount, "documents removed"); g.commit(); sys.exit()
ix = json.loads((ROOT / "index.json").read_text(encoding="utf-8")); assert len(ix) == 20
c.execute("SELECT document_id, title FROM docs.documents WHERE title ILIKE 'Wikipedia%' OR source_url ILIKE '%wikipedia.org%'"); print("Wikipedia documents already in the library:", c.fetchall()); g.rollback()


def one(r):
    t = f"Wikipedia - {r['page']}{'' if r['us'] == r['page'].lower() else ' (' + r['us'] + ')'}: general background, selected sections, version of {r['ver']} (CC BY-SA 4.0; not a source for current figures)"
    p = subprocess.run([sys.executable, "-X", "utf8", "load_text_summary.py", str(ROOT / r["file"]), "--title", t, "--label", f"Wikipedia background: {r['us']}", "--by", TAG, "--domain", "RESEARCH", "--dtype", "Encyclopedia article",
                        "--pdate", r["ver"], "--url", r["url"], *(["--dry"] if MODE == ["--dry"] else [])], cwd=HERE, capture_output=True, text=True, encoding="utf-8")
    return r["page"], p.returncode == 0 or "SKIP" in p.stderr, (p.stdout + p.stderr).strip()[-150:]


with ThreadPoolExecutor(4) as ex: res = list(ex.map(one, ix))   # four pages at a time
for r in res: print(*r, sep=" | ")
assert all(r[1] for r in res)
