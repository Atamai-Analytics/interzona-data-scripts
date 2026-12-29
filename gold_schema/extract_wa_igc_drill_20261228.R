# WA drill holes with critical-mineral assays: picks the holes and the best sample per hole and element. Writes CSV files only, no database.
# Source: DRILLHOLES_Geochem_IGC_GDA2020.csv (Geoscience Australia / GSWA industry geochemistry compilation pilot, CC BY 4.0) +
#         MINERAL_DRILLHOLES_OpenFile_GDA2020 collars. Args: <folder with wa.duckdb (tables igc, col)> <output folder>
suppressMessages(library(duckdb)); options(width=170, scipen=20)
a <- commandArgs(TRUE); con <- dbConnect(duckdb(), paste0(a[1], "/wa.duckdb")); OUT <- a[2]; dir.create(OUT, showWarnings=FALSE)
x <- function(s) invisible(dbExecute(con, s)); g <- function(s) dbGetQuery(con, s); q <- function(t, s) { cat("\n--", t, "\n"); print(g(s), row.names=FALSE) }
REE <- c("La","Ce","Pr","Nd","Sm","Eu","Gd","Tb","Dy","Ho","Er","Tm","Yb","Lu","Y")
SPEC <- c("Li","Cs","Ta","Nb","Be","Sc","Ga","Ge","In","Re","Hf","Pt","Pd")
EL <- c(SPEC, REE, "Co","W","Sb","Bi","Mo","V","Cr","Sn","Te","Mn","TiO2","Ni","Cu","Zn")
col <- function(e) ifelse(e == "TiO2", "TiO2_pct", paste0(e, "_ppm"))
x(sprintf("create or replace table col as select * from '%s/collars2.parquet'", a[1]))   # collars with PERIOD_FROM / PERIOD_TO as yyyy-mm-dd text
# Long table. -9999 = not assayed; other negatives = below detection. Left out: impossible depths; Pt / Pd of exactly 1 ppm (pile-up at the source's upper limit).
val <- function(e) if (e %in% c("Pt","Pd")) sprintf("case when %1$s=1 then null else %1$s end", col(e)) else col(e)   # wrong units, columns and placeholders were already taken out by clean_wa_igc_drill_20261228.R (igc2)
x(paste0("create or replace table best as with s as (select * from igc2 where DEPTH_TO_M>DEPTH_FR_M and DEPTH_FR_M>=0) ",
  paste(sprintf("select HOLEID,'%1$s' el,max(%2$s) filter(where %2$s>0) grade,arg_max(DEPTH_FR_M,%2$s) filter(where %2$s>0) d_from,arg_max(DEPTH_TO_M,%2$s) filter(where %2$s>0) d_to,count(*) n_samples,count(*) filter(where %2$s<0) n_below,min(-%2$s) filter(where %2$s<0) low_limit from (select HOLEID,WAMEX_A_NO,DEPTH_FR_M,DEPTH_TO_M,%3$s %2$s from s) where %2$s>-9000 group by 1", EL, col(EL), sapply(EL, val)), collapse=" union all ")))
x(paste0("create or replace table reeh as select HOLEID,max(", paste(sprintf("greatest(%s,0)", col(REE)), collapse="+"), ") ree from igc2 where La_ppm>0 and Ce_ppm>0 and Nd_ppm>0 and DEPTH_TO_M>DEPTH_FR_M and DEPTH_FR_M>=0 group by 1"))
G <- c(Li=2000,Ta=100,Nb=1000,Cs=500,W=1000,Sn=500,V=2000,Co=500,Sb=400,Mo=300,Mn=100000,Ga=50,Sc=60)
scr <- paste(sprintf("(el='%s' and grade>=%s)", names(G), format(G, scientific=FALSE, trim=TRUE)), collapse=" or ")
x(paste0("create or replace table pick as with k as (select HOLEID,bool_or(el in (", paste(sprintf("'%s'", c(SPEC, "La","Ce","Nd","Y")), collapse=","), ")) spec,coalesce(bool_or(", scr, "),false) hi,coalesce(sum(grade) filter(where el in ('Pt','Pd')),0)>=0.5 pge from best group by 1) ",
  "select k.HOLEID,k.spec,(k.hi or k.pge or coalesce(r.ree>=1000,false)) screen,c.TARGET_COMMODITY t,trim(upper(coalesce(c.TARGET_COMMODITY,'')))='GOLD' gold,c.COLLARID is not null has_collar from k left join reeh r using(HOLEID) left join col c on c.COLLARID=k.HOLEID"))
x("create or replace table holes as with i as (select HOLEID,min(HOLETYPE) ht,count(*) n,max(DEPTH_TO_M) deepest from igc2 where DEPTH_TO_M>DEPTH_FR_M and DEPTH_FR_M>=0 group by 1)
   select p.*,c.HOLEID hole_name,c.LATITUDE lat,c.LONGITUDE lon,c.HOLETYPE collar_type,i.ht,i.n,i.deepest,c.MAXDEPTH maxdepth,c.OPERATOR op,c.PROJECT project,c.ANUMBER anumber,c.PERIOD_FROM p_from,c.PERIOD_TO p_to
   from pick p join i using(HOLEID) join col c on c.COLLARID=p.HOLEID where (p.spec and not p.gold) or p.screen")
q("holes by reason", "select count(*) holes,count(*) filter(where spec and not gold) specialist_not_gold_only,count(*) filter(where screen and gold) gold_only_with_grade,count(*) filter(where screen and not spec and not gold) other_with_grade from holes")
q("left out", "select count(*) filter(where not has_collar and ((spec and not gold) or screen)) no_collar_record,count(*) filter(where spec and gold and not screen) gold_only_no_grade,count(*) filter(where not spec and not screen) no_specialist_no_grade from pick")
q("same name and place reported more than once", "select count(*) n_groups,sum(k-1) extra_holes from (select count(*) k from holes group by upper(trim(hole_name)),round(lat,4),round(lon,4) having count(*)>1)")
q("depth: samples deeper than the hole", "select count(*) filter(where deepest>maxdepth+1 and maxdepth>0) deeper,count(*) filter(where maxdepth is null or maxdepth<=0) no_depth from holes")
# The same hole is often sent in again with later reports (new COLLARID). Same name within about 10 m = one hole: keep the record with most samples, best grade over all records.
x("create or replace table grp as select HOLEID,first_value(HOLEID) over(partition by upper(trim(hole_name)),round(lat,4),round(lon,4) order by n desc,HOLEID) keep from holes")
q("do repeats agree? best Cu / Ni in the repeat against the kept record", "select r.el,count(*) pairs,count(*) filter(where abs(r.grade-k.grade)<=0.02*k.grade) same from grp join best r using(HOLEID) join best k on k.HOLEID=grp.keep and k.el=r.el where grp.HOLEID<>grp.keep and r.el in ('Cu','Ni','Li') and r.grade>0 and k.grade>0 group by 1")
x("create or replace table holes2 as select h.*,(select count(*) from grp z where z.keep=h.HOLEID) n_records from holes h join grp on grp.HOLEID=h.HOLEID and grp.keep=h.HOLEID")
x("create or replace table best2 as select grp.keep HOLEID,el,max(grade) grade,arg_max(d_from,grade) d_from,arg_max(d_to,grade) d_to,max(n_samples) n_samples,max(least(n_below,n_samples)) n_below,min(low_limit) low_limit from best join grp on grp.HOLEID=best.HOLEID group by 1,2")
q("after merging repeats", "select count(*) holes,count(*) filter(where spec and not gold) specialist,count(*) filter(where screen) with_notable_grade,count(distinct op) companies,min(nullif(p_to[:4],'')) first_y,max(p_to[:4]) last_y from holes2")
x(sprintf("copy holes2 to '%s/wa_holes.csv' (header)", OUT))
x(sprintf("copy best2 to '%s/wa_best.csv' (header)", OUT))
q("best rows", "select count(*) all_rows,count(b.grade) with_grade,count(*)-count(b.grade) all_below_detection from best2 b")
q("targets", "select t,count(*) n from holes2 group by 1 order by 2 desc limit 12")
q("collar types", "select collar_type,ht,count(*) n from holes2 group by 1,2 order by 3 desc limit 20")
