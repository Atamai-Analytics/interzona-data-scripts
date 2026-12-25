# Project track record: rules, written 24 Dec 2026 before any outcome was looked up

**Question.** Of projects that announced results of a scoping study / PEA, PFS or FS, what share reached commercial production within 10 years, and by 24 Dec 2026?

**Frame.** Company announcements (6-K, 8-K and exhibits) on SEC EDGAR, 1 Jan 2005 to 31 Dec 2015, found by the fixed searches in study_track_record_frame.py.

**A project is in if** a filing in the frame announces the results of its own study (not a plan to do one, and not a passing mention), copper or lithium is
the main product or the first- or second-largest by value, and it is a new mine or a restart of a closed one. Expansions of working mines are out.

**One row per project and study stage:** the first study of that stage announced in the window. Odds for a stage use each project once. A project with a PEA in
2008 and an FS in 2011 counts once under each. Studies are not pooled across stages.

**If more than 60 projects qualify,** take a random sample with seed 20261224. Otherwise take them all.

**Outcomes** (each needs a dated source other than the study itself)
- PRODUCED: commercial production declared, or sustained output reported. Record the year. A mine that produced and later closed still counts.
- BUILDING: construction decision made and work under way on 24 Dec 2026.
- NOT_BUILT: no production. Record the reason if stated (permit refused, cost or price, title or politics, merged into another plan, dormant).
- UNKNOWN: no source found. Never guessed; reported as its own count, with the odds shown both ways.

**Also recorded where a source gives them:** study capex, final capex, study start date, actual start date.

**Checks.** A second reader, who does not see the first answer, repeats at least 20% of the outcomes, including every PRODUCED found by one source only.

**Reported** as counts first, then share with a 95% Wilson interval. No odds shown for a stage with fewer than 15 projects.

**Known bias.** Firms that report in the US only: many Canadian, few Australian, almost no private or state firms. Firms that announce results tend to announce
good ones, so odds are for announced studies. 2005-2015 includes a price boom and a bust.

## Sample fixed, 24 Dec 2026 (study_track_record_sample.csv)

45 projects, 56 project-stage rows (22 scoping, 9 PFS, 25 FS), out of 1,881 filings. All qualify, so no random draw. Chosen by one reader with general knowledge of
the industry, so the choice was not blind to well-known outcomes; the written rules, not the outcome, decided each case.

Left out, with reasons: expansions or new phases of working mines (New Afton C-zone, La Arena Phase II, Ming, Chapada); studies mentioned without results
(Reko Diq, Cerro Casale PFS); another company's project quoted for comparison (Cauchari, Olaroz); an economic model that was not a study (Maricunga);
copper or lithium not in the top two by value (Drenthe, Prairie Creek, Turnagain, Penasquito, Navidad, Las Cristinas). No lithium project qualified.
Cerro Casale's 2006 "development appraisal" is not counted as a study stage; its 2010 FS is. Oyu Tolgoi's FS was filed after building began: odds are also shown without it.

## Result, 24 Dec 2026
FS: 10 of 25 produced to date (40%, range 23-59%), 7 within 10 years (28%, 14-48%). Scoping: 4 of 22 (18%, 7-39%), all within 10 years. PFS: 1 of 9, too few for odds.
16 of 45 projects were read twice, the second time blind; 15 agreed. El Pilar was settled as NOT_BUILT (no construction decision found). Production date is the declared
commercial date, or first production where no declaration was found (El Boleo, Kolwezi, Mirador, Tenke). Rerun: python study_track_record_odds.py
