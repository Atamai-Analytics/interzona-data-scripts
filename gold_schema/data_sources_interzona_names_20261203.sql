-- 3 Dec 2026: public credits page (/credits) - replace remaining "Atamai Analytics" credits with Interzona.ai (Atamai being dissolved).
UPDATE core.data_sources SET
  publisher = CASE source_system WHEN 'LIBRARY_DOC_450' THEN 'Interzona.ai (compilation of published literature)'
                                 WHEN 'INTERZONA_CURATED_LITHIUM' THEN 'Interzona.ai (own compilation)' ELSE publisher END,
  attribution_text = CASE
    WHEN source_system = 'GREENLAND_GEUS' THEN replace(attribution_text, 'Adapted by Atamai Analytics.', 'Adapted by Interzona.ai.')
    WHEN attribution_text = 'Cite the source named in each row''s comments.' THEN 'Each record cites the public source it was taken from.'
    ELSE attribution_text END
WHERE source_system IN ('LIBRARY_DOC_450','INTERZONA_CURATED_LITHIUM','GREENLAND_GEUS')
   OR attribution_text = 'Cite the source named in each row''s comments.';
