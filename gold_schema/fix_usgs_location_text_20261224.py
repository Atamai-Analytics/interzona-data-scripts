"""Put the published location text back into 5,147 USGS facility comments (China, Southwest Asia, Indo-Pacific, Latin America; loaded 10 Nov 2026).

load_usgs_regional_gis.py wrote r0.loc, which is pandas' own .loc indexer, so the comments read
'Location: <pandas.core.indexing._LocIndexer object at 0x...>'. Each record is matched to its USGS row by the source id stored at load
(core.external_ids), using the loader's own reading code. Only that piece of the comment changes; where USGS gives no location text the piece is removed.
Usage: python fix_usgs_location_text_20261224.py [--dry | --undo]      Backup: core.usgs_location_text_bak_20261224
"""
import collections, os, re, sys
import pandas as pd
import psycopg2
from psycopg2.extras import execute_values

HERE = os.path.dirname(os.path.abspath(__file__))
BAK = "core.usgs_location_text_bak_20261224"
JUNK = re.compile(r"Location: <pandas\.core\.indexing\._LocIndexer object at 0x[0-9A-Fa-f]+>")
SRC = {"CHINA": "USGS_CHINA_GIS", "SWASIA": "USGS_SWASIA_GIS", "INDOPAC": "USGS_INDOPAC_GIS", "LAC": "USGS_LAC_GIS"}


def env():
    out = {}
    for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def source_locations(region):
    """source id -> (name, location text), built by the loader's own code up to its database section and grouped the way it groups."""
    code = open(os.path.join(HERE, "load_usgs_regional_gis.py"), encoding="utf-8").read()
    code = code[:code.index("# ------------------------------------------------------------------ database helpers")]
    argv, sys.argv = sys.argv, ["load_usgs_regional_gis.py", region, "--dry"]
    ns = {"__name__": "loader", "__file__": os.path.join(HERE, "load_usgs_regional_gis.py")}
    try: exec(compile(code, "load_usgs_regional_gis.py", "exec"), ns)
    finally: sys.argv = argv
    fdf = pd.DataFrame(ns["FAC"]); fdf["loc"] = fdf["loc"].astype(object).where(fdf["loc"].notna(), None)
    out, used = {}, set()
    for (name, _, _), grp in fdf.groupby(["name", "lat", "lon"], sort=False):
        base = "fac:" + "+".join(dict.fromkeys(grp.uid)); sid, k = base, 1
        while sid in used: k += 1; sid = f"{base}#{k}"
        used.add(sid); out[sid] = (name, grp.iloc[0]["loc"])
    return out


def main():
    e = env()
    g = psycopg2.connect(host=e["LITHODAT_DB_HOST"], port=e["LITHODAT_DB_PORT"], dbname="interzona_cm", user=e["LITHODAT_DB_USER"], password=e["LITHODAT_DB_PASSWORD"])
    c = g.cursor()
    if "--undo" in sys.argv:
        c.execute(f"UPDATE core.occurrences o SET comments = b.old_comments FROM {BAK} b WHERE o.occurrence_id = b.occurrence_id AND o.comments = b.new_comments")
        n = c.rowcount; c.execute(f"SELECT count(*) FROM {BAK}"); total = c.fetchone()[0]
        if n != total: g.rollback(); sys.exit(f"{total - n} comments were edited after the fix: nothing undone")
        c.execute(f"DROP TABLE {BAK}"); g.commit(); print("undone", n); return
    c.execute("""SELECT o.occurrence_id, o.name, o.comments, x.source_system, x.source_id FROM core.occurrences o
                 LEFT JOIN core.external_ids x ON x.entity_type = 'OCCURRENCE' AND x.entity_id = o.occurrence_id AND x.source_system = ANY(%s) AND x.source_id LIKE 'fac:%%'
                 WHERE o.comments LIKE '%%_LocIndexer%%'""", (list(SRC.values()),))
    recs = collections.defaultdict(list)
    for oid, name, com, src, sid in c.fetchall(): recs[(oid, name, com)].append((src, sid))
    loc = {(SRC[r], sid): v for r in SRC for sid, v in source_locations(r).items()}
    out, bad, stats = [], [], collections.Counter()
    for (oid, name, com), ids in recs.items():
        uids = re.search(r"USGS Minerals Yearbook facility (.+?) \(data year", com).group(1).split(", ")
        # a record can carry ids from several USGS lists (merged twins): take the one its own comment names
        hit = [loc[i] for i in ids if i in loc and re.sub(r"#\d+$", "", i[1])[4:].split("+") == uids]
        if not hit and ids == [(None, None)]:
            # retired duplicate: its ids moved to the record that replaced it, so use the list and facility number in its own comment, and the name
            tag = SRC[re.search(r"Load tag migration_usgs_([a-z]+)_20261110", com).group(1).upper()]
            hit = [v for (src, sid), v in loc.items() if src == tag and v[0] == name and re.sub(r"#\d+$", "", sid)[4:].split("+") == uids]
            stats["matched by facility number"] += len(hit) == 1
        if len(hit) != 1 or len(JUNK.findall(com)) != 1: bad.append((oid, name, ids, len(hit))); continue
        # the Latin America files are Windows-1252 read as Latin-1: turn stray control characters back into quotes and dashes
        text = re.sub(r"[\x80-\x9f]", lambda m: m.group().encode("latin-1").decode("cp1252", "ignore"), hit[0][1] or "")
        text = re.sub(r"\s+", " ", text).strip()
        new = JUNK.sub(lambda _: f"Location: {text}", com) if text else re.sub(r" \| " + JUNK.pattern, "", com)
        stats["text restored" if text else "no text at USGS: piece removed"] += 1; stats["renamed since load"] += hit[0][0] != name
        assert "_LocIndexer" not in new
        out.append((oid, com, new, text))
    print(len(recs), "records;", dict(stats), "| unmatched", len(bad)); print(*bad[:10], sep="\n")
    if "--dry" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8")
        odd = [x[3] for x in out if re.search(r"[\ufffd\x80-\x9f]|Ã.|Â.", x[3])]; print("badly encoded:", len(odd), odd[:12])
        for oid, _, new, text in out[:: max(1, len(out) // 14)]: print(oid, "|", text[:200])
        lens = sorted(len(x[3]) for x in out); print("text length median/max", lens[len(lens) // 2], lens[-1]); return
    if bad: sys.exit("unmatched records: nothing written")
    c.execute(f"CREATE TABLE {BAK} (occurrence_id int PRIMARY KEY, old_comments text NOT NULL, new_comments text NOT NULL)")
    execute_values(c, f"INSERT INTO {BAK} VALUES %s", [x[:3] for x in out], page_size=1000)
    c.execute(f"UPDATE core.occurrences o SET comments = b.new_comments FROM {BAK} b WHERE o.occurrence_id = b.occurrence_id AND o.comments = b.old_comments")
    if c.rowcount != len(out): g.rollback(); sys.exit(f"updated {c.rowcount}, expected {len(out)}: rolled back")
    g.commit(); print("COMMITTED", len(out))


if __name__ == "__main__":
    main()
