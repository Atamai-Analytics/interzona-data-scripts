-- 2026-12-03 IGME Spain (SPAIN_IGME_GEOCHEMISTRY) reporting-floor fix for Cu and W loaded 8-10 Nov.
-- IGME reports non-detects AT a floor value. Rule (same as load_igme_element.py from 2026-12-03): if a package's lowest value holds >= 30 % of its
-- rows, values <= max(lowest value, stated DL) are non-detects: qualifier '<', lower_detection_limit = that floor, classification BELOW_DL_QUALIFIED.
-- Sn was loaded with the rule already. Undo: rows changed carry the comment suffix '; values at or below ... reporting floor (fixed 2026-12-03)'.

CREATE TEMP TABLE igme_floor AS
WITH s AS (
  SELECT analyte_symbol el, package_id, count(*) n, min(value) lo, max(lower_detection_limit) dl
  FROM geochem.analytical_results_spain_igme_geochemistry WHERE analyte_symbol IN ('Cu','W','Li') GROUP BY 1,2)
SELECT s.el, s.package_id, greatest(s.lo, coalesce(s.dl, 0)) AS floor
FROM s WHERE (SELECT count(*) FROM geochem.analytical_results_spain_igme_geochemistry r
              WHERE r.analyte_symbol = s.el AND r.package_id = s.package_id AND r.value = s.lo) >= 0.30 * s.n;

UPDATE geochem.analytical_results_spain_igme_geochemistry r
SET qualifier_code = '<', qualifier_id = (SELECT qualifier_id FROM geochem.qualifiers WHERE qualifier_code = '<'),
    lower_detection_limit = f.floor,
    result_comment = r.result_comment || '; values at or below ' || f.floor || ' ' || r.unit_code || ' are IGME non-detects (reporting floor, fixed 2026-12-03)'
FROM igme_floor f
WHERE r.analyte_symbol = f.el AND r.package_id = f.package_id AND r.value <= f.floor
  AND (r.qualifier_code IS DISTINCT FROM '<' OR r.lower_detection_limit IS DISTINCT FROM f.floor);

UPDATE geochem.result_classifications_spain_igme_geochemistry c
SET result_status = 'BELOW_DL_QUALIFIED', dl_value = r.lower_detection_limit, dl_source = 'QUALIFIER_LDL', use_in_statistics = false
FROM geochem.analytical_results_spain_igme_geochemistry r
WHERE c.result_id = r.result_id AND r.qualifier_code = '<' AND r.result_comment LIKE '%fixed 2026-12-03%';
