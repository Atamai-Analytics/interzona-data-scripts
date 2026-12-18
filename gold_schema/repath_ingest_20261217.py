"""After moving everything from D:/CriticalMineralsDB/Documents/RAG/Ingest to RAG/Ingested (17 Dec 2026, log Ingested/ingest_move_log_20261217.tsv),
rewrites stored paths: docs.documents.file_path and core.data_sources.evidence_location. Subfolders kept their names; the five 13 Dec top-level PDFs
went to Ingested/library_20261213; top-level json files to Ingested/ingest_records. Old values saved to repath_ingest_20261217_backup.csv for --undo.
Usage: python repath_ingest_20261217.py [--dry | --undo]
"""
import sys, re, csv, psycopg2
from pathlib import Path
from rag_ingest_manifest import ENV as DOCENV
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
HERE = Path(__file__).resolve().parent
BAK = HERE / "repath_ingest_20261217_backup.csv"
CORE = {k.strip(): v.strip().strip('"').strip("'") for k, v in (l.split("=", 1) for l in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines() if "=" in l and not l.startswith("#"))}
TOP = {"1771624050040.pdf", "hree_deepdive.pdf", "hree_deepdivereferences.pdf", "lree_deepdive.pdf", "lree_deepdivereferences.pdf"}
ROOT = Path("D:/CriticalMineralsDB/Documents/RAG/Ingested")
INDEX = {}
for f in ROOT.rglob("*"):
    if f.is_file(): INDEX.setdefault(f.name.lower(), []).append(f)
RX = re.compile(r"(RAG[\\/])Ingest([\\/])([^\\/]+)(.*)$", re.I)

def newpath(p):
    m = RX.search(p or "")
    if not m: return None
    pre, sep, first, rest = m.group(1), m.group(2), m.group(3), m.group(4)
    if rest:                                   # inside a subfolder: same name under Ingested
        return p[:m.start()] + f"{pre}Ingested{sep}{first}{rest}"
    sub = "library_20261213" if first.lower() in TOP else "ingest_records" if first.lower().endswith(".json") else None
    return p[:m.start()] + f"{pre}Ingested{sep}{sub}{sep}{first}" if sub else None

conns = {"docs": psycopg2.connect(host=DOCENV["PGHOST"], port=DOCENV["PGPORT"], dbname=DOCENV["PGDATABASE"], user=DOCENV["PGUSER_WRITE"], password=DOCENV["PGPASSWORD_WRITE"]),
         "core": psycopg2.connect(host=CORE["LITHODAT_DB_HOST"], port=CORE["LITHODAT_DB_PORT"], dbname="interzona_cm", user=CORE["LITHODAT_DB_USER"], password=CORE["LITHODAT_DB_PASSWORD"])}
TARGETS = [("docs", "docs.documents", "document_id", "file_path"), ("core", "core.data_sources", "source_system", "evidence_location")]
if UNDO:
    rows = list(csv.reader(BAK.open(encoding="utf-8")))[1:]
    for db, tbl, key, col, kv, old, new in rows:
        c = conns[db].cursor(); c.execute(f"UPDATE {tbl} SET {col} = %s WHERE {key}::text = %s AND {col} = %s", (old, kv, new))
    for g in conns.values(): g.commit()
    print("restored", len(rows)); sys.exit()
changes, missing = [], []
for db, tbl, key, col in TARGETS:
    c = conns[db].cursor()
    c.execute(rf"SELECT {key}::text, {col} FROM {tbl} WHERE {col} ~* 'RAG[/\\]Ingest[/\\]'")
    for kv, old in c.fetchall():
        new = newpath(old)
        if not new or not Path(new.replace("\\", "/")).exists():   # stale path from an earlier move: find the file by name under Ingested
            last = re.split(r"[\\/]", old)[-1]
            m2 = re.match(r"(.+?\.\w{2,5})(\s+\(.*\))?$", last)          # e.g. 'file.xlsx (About sheet)'
            fname, suffix = (m2.group(1), m2.group(2) or "") if m2 else (last, "")
            hits = INDEX.get(fname.lower(), [])
            if len(hits) == 1: new = str(hits[0]).replace("/", "\\") + suffix
            elif new: missing.append((tbl, kv, new, "original file no longer on disk - path moved anyway"))
            else: missing.append((tbl, kv, old, f"{len(hits)} files with this name under Ingested - left as is")); continue
        c.execute(f"UPDATE {tbl} SET {col} = %s WHERE {key}::text = %s AND {col} = %s", (new, kv, old))
        changes.append((db, tbl, key, col, kv, old, new))
print("paths rewritten:", len(changes), "| docs:", sum(1 for x in changes if x[0] == "docs"), "| data_sources:", sum(1 for x in changes if x[0] == "core"))
print("problems:", len(missing)); [print("  ", m) for m in missing[:15]]
if DRY:
    for g in conns.values(): g.rollback()
    print("DRY - rolled back")
else:
    with BAK.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["db", "table", "key", "column", "key_value", "old", "new"]); w.writerows(changes)
    for g in conns.values(): g.commit()
    print("committed; backup", BAK.name)
