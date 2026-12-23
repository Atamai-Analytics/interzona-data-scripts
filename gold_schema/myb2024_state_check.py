"""Is a point inside the state (or county) that the USGS Minerals Yearbook table publishes?  Shared by the MYB 2024 placement and load scripts.

Why (23 Dec 2026): a town name with a single hit in the country was accepted even when it lay in another state, and UK counties (GeoNames
admin2) were compared with 'England', so ~140 facilities were plotted at the wrong same-named town.

areas = StateAreas({(iso2, published state), ...})
  areas.codes(iso2, adm1)               official GeoNames areas (ADM1-ADM3) with that name, alternate names included; empty = not resolved
  areas.within(iso2, adm1, a1, a2, a3)  True / False from a GeoNames row's admin codes; None when the state is not resolved
  areas.check(iso2, adm1, lat, lon)     'inside' | 'near' (< 15 km from the area, or < 100 km from the centre of a state
                                        abolished since, e.g. Vietnam 2025) | 'outside' | 'unresolved' | 'nostate' | 'remote' (no place
                                        within ~40 km to test against)
"""
import bisect, collections, csv, math, os, re, unicodedata

GN = "D:/CriticalMineralsDB/World/geonames_20261113/allCountries.txt"
REVIEWED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "myb2024_reviewed_positions.csv")
WORDS = r"\b(province|state|region|oblast|prefecture|governorate|county|sheng|shi|of|the|municipality|autonomous|department|district|canton|" \
        r"voivodeship|krai|republic|changwat|muhafazat|ken|departamento|provincia|ostan|wilaya|city)\b"


def fold(s):
    s = unicodedata.normalize("NFD", str(s or "").replace("ı", "i").replace("ø", "o").replace("ł", "l").replace("đ", "d"))
    return re.sub(r"[^a-z0-9]+", " ", s.encode("ascii", "ignore").decode().lower()).strip()


bare = lambda s: re.sub(r"\s+", " ", re.sub(WORDS, " ", fold(s))).strip()


def km(a, b, x, y):
    a, b, x, y = map(math.radians, (a, b, x, y))
    return 12742 * math.asin(math.sqrt(math.sin((x - a) / 2) ** 2 + math.cos(a) * math.cos(x) * math.sin((y - b) / 2) ** 2))


class StateAreas:
    def __init__(self, wanted, near_km=15):
        self.near_km = near_km
        want = collections.defaultdict(set)
        for cc, adm in wanted:
            if cc and adm: want[cc] |= {x for x in (fold(adm), bare(adm)) if x}
        self._old = collections.defaultdict(list)       # centres of areas that hold no places any more (merged provinces)
        self._codes, self._ppl = collections.defaultdict(set), collections.defaultdict(list)
        with open(GN, encoding="utf-8") as fh:
            for line in fh:
                p = line.split("\t", 15)
                if p[8] not in want: continue
                if p[6] == "P": self._ppl[p[8]].append((float(p[4]), float(p[5]), p[10], p[11], p[12]))
                elif p[7] in ("ADM1", "ADM2", "ADM3", "ADM1H", "ADM2H"):
                    lv = int(p[7][3])
                    for nm in {p[1], p[2], *p[3].split(",")}:
                        for k in {fold(nm), bare(nm)} & want[p[8]]:
                            self._codes[(p[8], k)].add((lv, *(p[10:13][:lv]))); self._old[(p[8], k)].append((float(p[4]), float(p[5]), (lv, *(p[10:13][:lv]))))
        for v in self._ppl.values(): v.sort()
        live = {(cc, n, *x[2:2 + n]) for cc, v in self._ppl.items() for x in v for n in (1, 2, 3)}
        self._old = {k: [o for o in v if (k[0], *o[2]) not in live] for k, v in self._old.items()}

    def codes(self, cc, adm):
        return self._codes.get((cc, fold(adm)), set()) | self._codes.get((cc, bare(adm)), set()) if adm else set()

    def within(self, cc, adm, *admin):
        cs = self.codes(cc, adm)
        return any(tuple(admin[:k[0]]) == k[1:] for k in cs) if cs else None

    def check(self, cc, adm, lat, lon):
        if not adm: return "nostate"
        if not self.codes(cc, adm): return "unresolved"
        P = self._ppl[cc]; box = 0.4
        near = sorted((km(lat, lon, x[0], x[1]), x) for x in P[bisect.bisect(P, (lat - box,)):bisect.bisect(P, (lat + box,))] if abs(x[1] - lon) < box * 3)
        if not near: return "remote"
        if any(self.within(cc, adm, *x[2:]) for _, x in near[:3]): return "inside"
        if any(km(lat, lon, o[0], o[1]) < 100 for k in {fold(adm), bare(adm)} for o in self._old.get((cc, k), [])): return "near"
        return "near" if any(d < self.near_km and self.within(cc, adm, *x[2:]) for d, x in near) else "outside"


def reviewed():
    """facility id -> (decision, lat, lon): positions checked by hand; KEEP = the plotted town is right although the state disagrees."""
    if not os.path.exists(REVIEWED): return {}
    return {r["fid"]: (r["decision"], float(r["lat"]), float(r["lon"])) for r in csv.DictReader(open(REVIEWED, encoding="utf-8"))}
