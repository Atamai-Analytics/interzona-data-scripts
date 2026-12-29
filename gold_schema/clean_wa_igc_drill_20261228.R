# WA industry drilling, step 0: find report + element pairs whose values are in the wrong unit or column, or stuck on a placeholder, and leave them out.
# Writes table igc2 (igc with those values set to -9999) for the two extract scripts, and wa_left_out.csv with every rule hit. Args: <folder with wa.duckdb> <output folder>
suppressMessages(library(duckdb)); options(width=180, scipen=20)
a <- commandArgs(TRUE); con <- dbConnect(duckdb(), paste0(a[1], "/wa.duckdb")); x <- function(s) invisible(dbExecute(con, s)); g <- function(s) dbGetQuery(con, s)
EL <- c("Li","Cs","Ta","Nb","Be","Sc","Ga","Ge","In","Re","Hf","Pt","Pd","La","Ce","Pr","Nd","Sm","Eu","Gd","Tb","Dy","Ho","Er","Tm","Yb","Lu","Y",
        "Co","W","Sb","Bi","Mo","V","Cr","Sn","Te","Mn","TiO2","Ni","Cu","Zn","Au","Ag","Pb","As","U")
col <- function(e) ifelse(e == "TiO2", "TiO2_pct", paste0(e, "_ppm"))
st <- do.call(rbind, lapply(EL, function(e) g(sprintf("with v as (select WAMEX_A_NO anum,%1$s v from igc where %1$s>-9000 and %1$s<>0), m as (select anum,v,count(*) k from v where v>0 group by 1,2),
  t as (select anum,max(k) k,arg_max(v,k) md from m group by 1), s as (select anum,count(*) n,count(*) filter(where v>0) npos,median(v) filter(where v>0) med,avg((v=round(v))::int) filter(where v>0) whole,avg((v<=-0.5)::int) biglim from v group by 1)
  select '%2$s' el,s.*,t.k,t.md,(select median(v) from v where v>0) usual from s left join t using(anum)", col(e), e))))
m <- function(e) { z <- st[st$el == e, ]; setNames(z$med, z$anum) }
bad <- list(); add <- function(el, anum, why) if (length(anum)) bad[[length(bad)+1]] <<- data.frame(el=el, anum=anum, reason=why)
# gold and platinum metals: parts per billion written as parts per million (whole numbers, medians of 1 ppm or more, or limits of 0.5 ppm or more)
for (e in c("Au","Pt","Pd")) { z <- st[st$el == e & st$n >= 5, ]; add(e, z$anum[(!is.na(z$med) & (z$med >= 1 | (z$med >= 0.4 & z$whole >= 0.2))) | z$biglim >= 0.2], "unit: looks like ppb written as ppm, or limits of 0.5 ppm and more") }
# cobalt: background of 400 ppm or more and above nickel; Sulphur Springs (A101577, massive sulphide) is real
z <- st[st$el == "Co" & st$npos >= 20 & !is.na(st$med) & st$med >= 400, ]; ni <- m("Ni")[as.character(z$anum)]; add("Co", setdiff(z$anum[is.na(ni) | z$med > ni], 101577), "cobalt background over 400 ppm and above nickel: wrong column or contamination")
# rhenium and tellurium far above anything natural as a background: limits written as values
for (r in list(c("Re",0.1), c("Te",3))) add(r[1], with(st, anum[el == r[1] & npos >= 10 & !is.na(med) & med >= as.numeric(r[2])]), "background far above natural levels: detection limits written as values")
# reviewed one by one, 28 Dec 2026
add("Nb", 79597, "nickel report with 0.5-4 % Nb"); add("Sn", 73654, "iron-ore report, tin about 690 ppm throughout"); add("Zn", 112165, "Roy Hill iron-ore report, zinc about 3.8 % throughout")
add("Cu", 86000, "nickel report, copper about 1.7 % in 1,900 samples while nickel is 11 ppm"); add("Cs", c(66337, 105177, 104967, 136195), "caesium 100-320 ppm throughout, no pegmatite")
add("Ce", c(110257, 100536), "cerium 0.8-1.1 % throughout, no rare-earth deposit"); add("La", c(128458, 121358), "lanthanum 1,400 ppm throughout, no rare-earth deposit")
add("W", c(95142, 99050), "tungsten throughout lignite and sand: contamination"); for (e in c("W","Co")) add(e, c(109146, 109251), "tungsten carbide mill: cobalt about 7 % of tungsten")
for (e in c("Ag","Sb","W","Sn","Bi")) add(e, 89558, "same number in most samples: placeholder"); for (e in c("Ag","Bi","U")) add(e, 91229, "portable XRF noise"); for (e in c("Ag","Bi","Sn")) add(e, 92270, "portable XRF noise")
add("Bi", c(112014, 124182), "bismuth at the instrument limit throughout"); add("Ag", c(79324, 101799, 108580, 94954, 96612, 80108, 118773, 94923), "silver 30-100 ppm throughout: portable XRF noise")
add("Sb", 52417, "mineral sands report, antimony 735 ppm throughout"); add("Mo", c(67842, 72973), "molybdenum 400-530 ppm throughout, no molybdenum deposit")
# tungsten carbide from bits or mills: in high-tungsten samples cobalt is a fixed 4-16 % of tungsten and rises with it, which tungsten ore does not do
wc <- g("select WAMEX_A_NO anum from igc where W_ppm>=300 and Co_ppm>0 group by 1 having count(*)>=5 and median(Co_ppm/W_ppm) between 0.04 and 0.16 and corr(Co_ppm,W_ppm)>0.85")$anum
add("W", wc, "tungsten carbide contamination: cobalt a fixed share of tungsten")
bad <- unique(do.call(rbind, bad)); bad <- bad[!duplicated(bad[, 1:2]), ]
# one value makes up most of a report's results and is 5 or more times the usual level: a detection limit or placeholder. Only that value is left out.
stk <- st[!is.na(st$k) & st$npos >= 10 & st$k >= 0.6*st$npos & st$md >= 5*st$usual, c("el","anum","md","k")]; stk <- stk[!paste(stk$el, stk$anum) %in% paste(bad$el, bad$anum), ]
one <- function(e) { b <- bad$anum[bad$el == e]; s <- stk[stk$el == e, ]; cc <- c(if (length(b)) sprintf("WAMEX_A_NO in (%s)", paste(b, collapse=",")), if (nrow(s)) sprintf("(WAMEX_A_NO=%s and %s=%s)", s$anum, col(e), format(s$md, digits=15, trim=TRUE)))
  if (e == "Co") cc <- c(cc, sprintf("(WAMEX_A_NO in (%s) and W_ppm>=300)", paste(wc, collapse=",")))
  if (length(cc)) sprintf("case when %s then -9999 else %s end as %s", paste(cc, collapse=" or "), col(e), col(e)) }
rep <- unlist(lapply(EL, one)); x(paste0("create or replace table igc2 as select * replace (", paste(rep, collapse=","), ") from igc"))
cnt <- g(paste("select", paste(sprintf("sum((%1$s>-9000)::int) \"%2$s\"", col(EL), EL), collapse=","), "from igc2")); was <- g(paste("select", paste(sprintf("sum((%1$s>-9000)::int) \"%2$s\"", col(EL), EL), collapse=","), "from igc"))
d <- data.frame(el=EL, before=as.numeric(was[1,]), left_out=as.numeric(was[1,]) - as.numeric(cnt[1,])); d$pct <- round(100*d$left_out/d$before, 2)
cat("reports + element pairs left out whole:", nrow(bad), "| stuck values:", nrow(stk), "| values left out:", sum(d$left_out), "of", sum(d$before), "\n"); print(d[d$left_out > 0, ][order(-d$left_out[d$left_out > 0]), ], row.names=FALSE)
print(table(bad$reason, bad$el)[, c("Au","Pt","Pd","Co","Re","Te")]); cat("\nCo reports:", sort(bad$anum[bad$el == "Co"]), "\n")
stk$reason <- paste("value", stk$md, "is most of the report: limit or placeholder"); write.csv(rbind(bad, stk[, c("el","anum","reason")]), paste0(a[2], "/wa_left_out.csv"), row.names=FALSE)
cat("tungsten carbide reports:", length(wc), "\n")
