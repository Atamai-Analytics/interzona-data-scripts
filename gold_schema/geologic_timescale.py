"""Geologic time scale lookup: unit name -> (base Ma, top Ma), after the ICS International Chronostratigraphic Chart (v2023/09;
values rounded as on the chart). Used to give numeric ages to map units that only carry ICS / INSPIRE age names
(Geoscience Australia GeoSciML URIs like .../ischart/LowerCretaceous, EGDI INSPIRE titles like 'upperTriassic', 'calymmian2').

age_range(name) -> (max_ma, min_ma) or None. Names are matched case- and punctuation-insensitively; 'early'/'late' map to
'lower'/'upper'; numbered INSPIRE sub-periods ('calymmian2', 'neoarchean1') fall back to the whole period.
"""
import re

_T = """
precambrian 4567 538.8
hadean 4567 4031
archean 4031 2500
eoarchean 4031 3600
paleoarchean 3600 3200
mesoarchean 3200 2800
neoarchean 2800 2500
proterozoic 2500 538.8
paleoproterozoic 2500 1600
siderian 2500 2300
rhyacian 2300 2050
orosirian 2050 1800
statherian 1800 1600
mesoproterozoic 1600 1000
calymmian 1600 1400
ectasian 1400 1200
stenian 1200 1000
neoproterozoic 1000 538.8
tonian 1000 720
cryogenian 720 635
ediacaran 635 538.8
phanerozoic 538.8 0
paleozoic 538.8 251.902
cambrian 538.8 486.85
terreneuvian 538.8 521
fortunian 538.8 529
cambrianstage2 529 521
cambrianseries2 521 506.5
cambrianstage3 521 514.5
cambrianstage4 514.5 506.5
miaolingian 506.5 497
cambrianseries3 506.5 497
wuliuan 506.5 504.5
cambrianstage5 506.5 504.5
drumian 504.5 500.5
cambrianstage6 504.5 500.5
guzhangian 500.5 497
cambrianstage7 500.5 497
furongian 497 486.85
paibian 497 494.2
jiangshanian 494.2 491
cambrianstage9 494.2 491
cambrianstage10 491 486.85
ordovician 486.85 443.1
lowerordovician 486.85 471.3
tremadocian 486.85 477.08
floian 477.08 471.3
middleordovician 471.3 458.2
dapingian 471.3 469.4
darriwilian 469.4 458.2
upperordovician 458.2 443.1
sandbian 458.2 452.8
katian 452.8 445.2
hirnantian 445.2 443.1
silurian 443.1 419.62
llandovery 443.1 432.9
rhuddanian 443.1 440.49
aeronian 440.49 438.59
telychian 438.59 432.9
wenlock 432.9 426.7
sheinwoodian 432.9 430.6
homerian 430.6 426.7
ludlow 426.7 422.7
gorstian 426.7 425.0
ludfordian 425.0 422.7
pridoli 422.7 419.62
devonian 419.62 358.86
lowerdevonian 419.62 393.47
lochkovian 419.62 412.4
pragian 412.4 410.5
emsian 410.5 393.47
middledevonian 393.47 382.31
eifelian 393.47 387.95
givetian 387.95 382.31
upperdevonian 382.31 358.86
frasnian 382.31 372.15
famennian 372.15 358.86
carboniferous 358.86 298.9
mississippian 358.86 323.4
lowermississippian 358.86 346.7
tournaisian 358.86 346.7
middlemississippian 346.7 330.3
visean 346.7 330.3
uppermississippian 330.3 323.4
serpukhovian 330.3 323.4
pennsylvanian 323.4 298.9
lowerpennsylvanian 323.4 315.2
bashkirian 323.4 315.2
middlepennsylvanian 315.2 307.0
moscovian 315.2 307.0
upperpennsylvanian 307.0 298.9
kasimovian 307.0 303.7
gzhelian 303.7 298.9
permian 298.9 251.902
cisuralian 298.9 273.01
asselian 298.9 293.52
sakmarian 293.52 290.1
artinskian 290.1 283.3
kungurian 283.3 273.01
guadalupian 273.01 259.51
roadian 273.01 266.9
wordian 266.9 264.28
capitanian 264.28 259.51
lopingian 259.51 251.902
wuchiapingian 259.51 254.14
changhsingian 254.14 251.902
mesozoic 251.902 66.0
triassic 251.902 201.4
lowertriassic 251.902 246.7
induan 251.902 251.2
olenekian 251.2 246.7
middletriassic 246.7 237
anisian 246.7 241.464
ladinian 241.464 237
uppertriassic 237 201.4
carnian 237 227
norian 227 208.5
rhaetian 208.5 201.4
jurassic 201.4 143.1
lowerjurassic 201.4 174.7
hettangian 201.4 199.5
sinemurian 199.5 192.9
pliensbachian 192.9 184.2
toarcian 184.2 174.7
middlejurassic 174.7 161.5
aalenian 174.7 170.9
bajocian 170.9 168.2
bathonian 168.2 165.3
callovian 165.3 161.5
upperjurassic 161.5 143.1
oxfordian 161.5 154.8
kimmeridgian 154.8 149.2
tithonian 149.2 143.1
cretaceous 143.1 66.0
lowercretaceous 143.1 100.5
berriasian 143.1 137.7
valanginian 137.7 132.6
hauterivian 132.6 126.5
barremian 126.5 121.4
aptian 121.4 113.2
albian 113.2 100.5
uppercretaceous 100.5 66.0
cenomanian 100.5 93.9
turonian 93.9 89.8
coniacian 89.8 86.3
santonian 86.3 83.6
campanian 83.6 72.1
maastrichtian 72.1 66.0
cenozoic 66.0 0
tertiary 66.0 2.58
paleogene 66.0 23.04
paleocene 66.0 56.0
danian 66.0 61.6
selandian 61.6 59.2
thanetian 59.2 56.0
eocene 56.0 33.9
ypresian 56.0 47.8
lutetian 47.8 41.2
bartonian 41.2 37.71
priabonian 37.71 33.9
oligocene 33.9 23.04
rupelian 33.9 27.3
chattian 27.3 23.04
neogene 23.04 2.58
miocene 23.04 5.333
lowermiocene 23.04 15.98
aquitanian 23.04 20.44
burdigalian 20.44 15.98
middlemiocene 15.98 11.63
langhian 15.98 13.82
serravallian 13.82 11.63
uppermiocene 11.63 5.333
tortonian 11.63 7.246
messinian 7.246 5.333
pliocene 5.333 2.58
zanclean 5.333 3.6
piacenzian 3.6 2.58
quaternary 2.58 0
pleistocene 2.58 0.0117
lowerpleistocene 2.58 0.774
gelasian 2.58 1.8
calabrian 1.8 0.774
middlepleistocene 0.774 0.129
chibanian 0.774 0.129
ionian 0.774 0.129
upperpleistocene 0.129 0.0117
holocene 0.0117 0
"""
TABLE = {}
for _l in _T.strip().splitlines():
    _n, _a, _b = _l.split()
    TABLE[_n] = (float(_a), float(_b))


def _norm(name):
    s = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    s = s.replace("earlyorlower", "lower").replace("lateorupper", "upper")
    s = re.sub(r"^early", "lower", s); s = re.sub(r"^late", "upper", s)
    return s


def age_range(name):
    """(max_ma, min_ma) for an ICS/INSPIRE age name, or None if not recognised."""
    s = _norm(name)
    if not s: return None
    if s in TABLE: return TABLE[s]
    m = re.match(r"^(stage|series)(\d+)$", s)
    if m: return TABLE.get("cambrian" + s)
    if s.startswith("cambrian") and s in TABLE: return TABLE[s]
    s2 = re.sub(r"\d+$", "", s)  # INSPIRE numbered sub-periods: calymmian2 -> calymmian
    return TABLE.get(s2)


def pretty(name):
    """'upperTriassic' -> 'Upper Triassic', 'cambrianStage2' -> 'Cambrian Stage 2'."""
    if not name: return None
    s = re.sub(r"([a-z])([A-Z0-9])", r"\1 \2", name.strip())
    return s[:1].upper() + s[1:]
