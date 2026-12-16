"""Shared checks for facility capacity loaders (added 15 Dec 2026 after fix_facility_capacity_outliers_20261215.py).

thousand_label(commodity, value, unit, mult, form): USGS regional GIS files label some precious/minor-metal rows 'tmt' / 'kmt' / 'Thousand metric tons'
    when the figure is already in tonnes (Veladero gold 28 'tmt' = 28 t). When x1000 would put one site above CEILING for that commodity but the
    figure as published fits, keep it as tonnes and say so. Ore and alloy rows (product form) are left alone. Returns (mult, note or None).
reapply_logged_fixes(cursor, source_system): after a loader inserts capacity rows, re-apply the hand-checked fixes logged in
    core.facility_capacity_fixes (kg / troy-oz figures read as tonnes, ore or product tonnage tagged as content, removed figures),
    matched on source_system + source_row_id, so a reload does not bring the errors back. Returns the number of rows changed.
"""
import re

# largest plausible annual output of ONE site, tonnes of contained metal (world mine output is the hard limit; these are well below it)
CEILING = [(r"^silver", 3000), (r"^gold", 150), (r"^(platinum|palladium)", 150), (r"^rhodium", 30), (r"^antimony", 40000), (r"^tungsten", 30000),
           (r"^cobalt", 60000), (r"^bismuth", 10000), (r"^tantalum", 1000), (r"^germanium", 200), (r"^gallium", 500), (r"^indium", 500),
           (r"^tellurium", 500), (r"^rhenium", 50), (r"^beryllium", 500), (r"^mercury", 2000), (r"^selenium", 2000), (r"^cadmium", 10000),
           (r"^tin\b", 120000), (r"^vanadium", 50000)]


def ceiling(commodity):
    c = (commodity or "").strip().lower()
    return next((mx for rx, mx in CEILING if re.search(rx, c)), None)


def thousand_label(commodity, value, unit, mult, form=None):
    mx = ceiling(commodity)
    if value is None or mult != 1000 or unit != "mt" or mx is None or re.search(r"\bore\b|alloy|tinplate", (form or "").lower()):
        return mult, None
    if value * 1000 > mx and value <= mx:
        return 1, f"source labels this row thousand t, but {value:g} thousand t is not possible for one site; read as {value:g} t"
    return mult, None


def reapply_logged_fixes(c, source_system):
    c.execute("""UPDATE core.facility_capacity f SET annual_capacity = x.new_capacity, capacity_basis = x.new_basis,
                     capacity_notes = concat_ws('; ', nullif(f.capacity_notes, ''), 'Interzona fix 15 Dec 2026 (re-applied on load): ' || x.reason)
                 FROM core.facility_capacity_fixes x
                 WHERE x.source_system = %s AND f.source_system = x.source_system AND f.source_row_id = x.source_row_id AND f.is_active
                   AND (f.annual_capacity IS DISTINCT FROM x.new_capacity OR f.capacity_basis IS DISTINCT FROM x.new_basis)""", (source_system,))
    return c.rowcount
