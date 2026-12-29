# WA drill holes with critical-mineral assays, step 2: EVERY sample interval of the chosen holes (needed for intercepts). Writes CSV files only.
# Run clean_... and extract_wa_igc_drill_20261228.R first (tables grp, holes2 in wa.duckdb). Args: <folder with wa.duckdb> <output folder>
# wa_values.csv: one line per source row that supplies values: interval number, method, then one column per element (negative = below that limit).
suppressMessages(library(duckdb)); options(width=170, scipen=20)
a <- commandArgs(TRUE); con <- dbConnect(duckdb(), paste0(a[1], "/wa.duckdb")); OUT <- a[2]
x <- function(s) invisible(dbExecute(con, s)); q <- function(t, s) { cat("\n--", t, "\n"); print(dbGetQuery(con, s), row.names=FALSE) }
EL <- c("Li","Cs","Ta","Nb","Be","Sc","Ga","Ge","In","Re","Hf","Pt","Pd","La","Ce","Pr","Nd","Sm","Eu","Gd","Tb","Dy","Ho","Er","Tm","Yb","Lu","Y",
        "Co","W","Sb","Bi","Mo","V","Cr","Sn","Te","Mn","TiO2","Ni","Cu","Zn","Au","Ag","Pb","As","U")
col <- function(e) ifelse(e == "TiO2", "TiO2_pct", paste0(e, "_ppm"))
# -9999 and 0 = no value; Pt / Pd of exactly 1 ppm = pile-up at the source's limit; the rest was cleaned in step 0 (igc2)
val <- function(e) { c <- col(e); r <- sprintf("%s<=-9000 or %s=0", c, c); if (e %in% c("Pt","Pd")) r <- paste0(r, sprintf(" or %s=1", c));
  sprintf("case when %s then null else %s end \"%s\"", r, c, e) }
E <- sprintf('"%s"', EL)
x(paste0("create or replace table iv0 as with s as (select g.keep,i.HOLEID,i.SAMPLEID,i.WAMEX_A_NO anum,i.DEPTH_FR_M f,i.DEPTH_TO_M t,coalesce(i.ANALY_METH,'-') meth,coalesce(i.DIGESTMETH,'-') dig,",
  paste(sapply(EL, val), collapse=","), " from igc2 i join grp g using(HOLEID) where DEPTH_TO_M>DEPTH_FR_M and DEPTH_FR_M>=0), n as (select *,",
  paste(sprintf("(%s is not null)::int", E), collapse="+"), " nv from s) select *,row_number() over(partition by keep,f,t order by (HOLEID=keep)::int desc,nv desc,HOLEID,SAMPLEID) rk,count(*) over(partition by keep,f,t) nr from n where nv>0"))
# repeats of an interval: the kept record's value wins, another record only fills elements it does not have
W <- "over(partition by keep,f,t)"
x(paste0("create or replace table iv as select keep,HOLEID,SAMPLEID,anum,f,t,meth,dig,rk,nr,", paste(sprintf("%1$s", E), collapse=","), " from iv0 where nr=1 union all select keep,HOLEID,SAMPLEID,anum,f,t,meth,dig,rk,nr,",
  paste(sprintf("case when rk=min(rk) filter(where %1$s is not null) %2$s then %1$s end %1$s", E, W), collapse=","), " from iv0 where nr>1"))
x("create or replace table ivk as select row_number() over(order by keep,f,t) k,keep,f,t,any_value(SAMPLEID) filter(where rk=1) sid,any_value(anum) filter(where rk=1) anum,max(nr) nr from iv group by keep,f,t")
cnt <- paste(sprintf("(%s is not null)::int", E), collapse="+"); neg <- paste(sprintf("coalesce((%s<0)::int,0)", E), collapse="+")
x(sprintf("copy (select k,keep hole,f,t,sid,anum,nr from ivk order by k) to '%s/wa_intervals.csv' (header)", OUT))
x(sprintf("copy (select k.k,meth,dig,%s from iv join ivk k using(keep,f,t) where %s>0 order by k.k,rk) to '%s/wa_values.csv' (header)", paste(E, collapse=","), cnt, OUT))
q("totals", sprintf("select count(*) value_rows,sum(%s) vals,sum(%s) below_detection from iv where %s>0", cnt, neg, cnt))
q("intervals", "select count(*) intervals,count(distinct keep) holes,count(*) filter(where nr>1) merged,count(distinct sid) distinct_sample_ids,max(t) deepest from ivk")
q("repeat intervals: how far do other records agree with the kept one?", paste(sprintf("select '%1$s' el,count(*) pairs,round(100.0*count(*) filter(where abs(b.\"%1$s\"-a.\"%1$s\")<=0.02*abs(a.\"%1$s\"))/count(*),1) pct_same,round(100.0*count(*) filter(where b.\"%1$s\">0 and a.\"%1$s\"<0)/count(*),2) pct_kept_below_other_detected from iv0 a join iv0 b using(keep,f,t) where a.rk=1 and b.rk>1 and a.\"%1$s\" is not null and b.\"%1$s\" is not null", c("Li","Ni","Co","Ta","Nd","Pd","Cu","Au")), collapse=" union all "))
q("is an unrecorded digestion partial? medians per method (Al, Cr, Ti fall in a partial leach)", "select coalesce(ANALY_METH,'-') meth,coalesce(DIGESTMETH,'-') dig,count(*) n,median(Al2O3_pct) filter(where Al2O3_pct>0) al2o3,median(TiO2_pct) filter(where TiO2_pct>0) tio2,median(Cr_ppm) filter(where Cr_ppm>0) cr,median(Ni_ppm) filter(where Ni_ppm>0) ni,median(Zr_ppm) filter(where Zr_ppm>0) zr from igc join grp using(HOLEID) group by 1,2 having count(*)>1000 order by 3 desc")
