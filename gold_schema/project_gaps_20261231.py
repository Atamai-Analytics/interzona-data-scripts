"""Fill gaps on existing projects: map position, main mineral, owner record.
  python project_gaps_20261231.py          trial: makes the changes, checks them, rolls back, writes project_gaps_trial_20261231.xlsx
  python project_gaps_20261231.py --run    saves (only after the user's yes); old values go to project_gaps_backup_20261231.json
  python project_gaps_20261231.py --undo   puts the old values back
Only empty fields are filled; nothing existing is overwritten."""
import sys, re, json, os, datetime
from load_gbase_grids_20261222 import connect
TAG = "claude_project_gaps_20261231"; BK = "project_gaps_backup_20261231.json"
# project -> (site, grade, evidence). sure = name/mineral/operator or district agree; likely = right place, one point still open
POS = {
9:(1274236,"sure","Kazatomprom 2025 report names the Southern Karamurun site as RU-6's"),
19:(1274207,"likely","Kazatomprom 2025 report: KATCO works Southern Moinkum and Tortkuduk; this is the Tortkuduk block"),
23:(1223942,"sure","operator Lynas Malaysia Sdn. Bhd."),40:(1227321,"sure","operator Glencore Copper Chile"),
42:(1276747,"sure","catalogue site is named Agua Rica (MARA)"),43:(575132,"sure","copper prospect 9 km from Antapaccay; Glencore's 2025 report puts Quechua in the Antapaccay district"),
45:(1198201,"sure","operator Mutanda Mining"),48:(1275724,"sure","same name; ICMM group Kazzinc, high confidence"),49:(1096048,"sure","company Glencore"),
50:(1224679,"sure","operator Koniambo Nickel"),51:(528796,"sure","nickel-copper-cobalt refinery at Kristiansand"),53:(611493,"sure","same name; operator Glencore Canada"),
54:(570061,"sure","zinc plant at Nordenham"),55:(1247223,"sure","operator Asturiana de Zinc"),57:(1248812,"sure","operator Britannia Refined Metals"),
60:(1095330,"sure","coal mine, same name"),61:(1095789,"sure","coal mine, company Glencore"),62:(1095614,"sure","coal mine, company Glencore"),63:(1095890,"sure","coal mine, company Glencore"),
64:(1095843,"sure","coal mine, company Glencore"),65:(1094806,"sure","coal mine, same name"),71:(1227226,"sure","operator Mineracao Rio do Norte"),77:(1227226,"sure","operator Mineracao Rio do Norte"),
72:(1226884,"likely","alumina plant at Barcarena, but the source names a different operator there"),
76:(1198879,"sure","operator South32"),78:(1244774,"sure","Alumar refinery: Alcoa-South32-Rio Tinto joint venture"),79:(1244775,"sure","Alumar smelter: Alcoa-South32 joint venture"),
80:(1198695,"sure","operator Mozambique Aluminum"),83:(1094931,"sure","manganese mine, company South32"),86:(302921,"sure","copper-zinc deposit in the Ambler district, Alaska"),
87:(1244458,"sure","operator Queensland Alumina"),88:(1244774,"sure","Alumar refinery: Alcoa-South32-Rio Tinto joint venture"),89:(1248013,"sure","operator Rio Tinto"),
92:(611485,"sure","Rio Tinto's Arvida complex"),96:(1244459,"sure","operator Boyne Smelters"),97:(1248015,"sure","operator Tomago Aluminium"),99:(1248280,"sure","operator Rio Tinto Iceland"),
100:(1246681,"sure","operator Sohar Aluminium"),104:(1197741,"sure","Sangaredi bauxite deposit; the other 'Sangaredi Mine' entry is about 100 km away"),105:(578221,"sure","boron mine at Boron, California"),
111:(798946,"sure","iron mine, Hope Downs joint venture"),114:(611464,"sure","operator Iron Ore Company of Canada"),118:(3823,"sure","owner QIT Madagascar Minerals"),
122:(3083,"sure","lithium salt lake, same name"),124:(1248041,"sure","operator Iluka"),126:(1121223,"sure","West Balranald heavy mineral deposit"),
127:(376908,"likely","Eneabba mineral sands area; the refinery itself has no site of its own"),128:(578754,"sure","White Mesa plant at Blanding, Utah: uranium, vanadium, rare earths"),
131:(575357,"sure","in-situ uranium site, Campbell County, Wyoming"),133:(1197802,"sure","Ranobe titanium-zirconium deposit, Toliary"),135:(1197793,"sure","titanium-zirconium deposit, same name"),
140:(782945,"sure","uranium deposit, company Paladin"),141:(814062,"sure","uranium deposit, same name")}
NOPOS = {8:"several mines far apart",12:"two mines (Central Mynkuduk, Zhalpak) about 65 km apart",13:"two mines (Irkol, Semizbai) over 1,000 km apart",14:"its own blocks (6 and 7) are not in the catalogue",20:"two mines (Akdala, Inkai South) about 90 km apart",
22:"plant not in the catalogue",47:"company group, several sites",58:"several mines and smelters",59:"several mines",66:"company holding, not one mine",67:"company holding, not one mine",68:"several mines",69:"company holding",70:"mine not in the catalogue",
73:"company holding",74:"company with several smelters",84:"two mines (Mamatwan, Wessels)",110:"several mines",116:"two salt sites over 200 km apart",134:"exact site not confirmed",778:"plant not in the catalogue",779:"plant not in the catalogue",780:"plant not in the catalogue"}
C = dict(Fe=1111,Nb=1092,V=1114,He=1155,Coal=961,Li=1089,Au=1116,Cu=1106,Diamond=987,Lime=1045,Aggregate=931,Zn=1109,Potash=1047,Ti=1113,SilicaSand=974,Co=1105,Pd=1119,Graphite=994,Al=1078,Ni=1107,Salt=1042,Gypsum=1041,Alumina=1051,REE=1123)
MIN = {"Fe":[3270,3271,3275,3326,3327,3336,3352,3549,3568,3572,3582],"Nb":[3340,3574],"V":[3400],"He":[3460,3462,3463,3464,3465,3466,3467,3468,3473,3475,3476],
"Coal":[3550,3552,3553,3557,3564,3566,3580,3585,3586,3606],"Li":[3554,3600],"Cu":[3556,3592],"Diamond":[3561,3576],"Lime":[3569],"Aggregate":[3573],"Zn":[3575],"Potash":[3584],"Ti":[3587],
"SilicaSand":[3591],"Co":[3593],"Pd":[3595],"Graphite":[3601],"Al":[3604],"Ni":[3607],"Salt":[3608],"Gypsum":[3609],"Alumina":[776],"REE":[790],
"Au":[3551,3555,3558,3559,3560,3562,3563,3565,3567,3570,3571,3578,3581,3583,3588,3589,3590,3594,3596,3597,3598,3599,3602,3603,3605,3610,3611]}
MINWHY = {3555:"linked site Detour Lake Mine: gold",3558:"linked site: gold",3560:"company Seabridge Gold; Courageous site: gold",3583:"company Gold Fields; Windfall site: gold",3588:"linked site: gold",3596:"Eskay Creek site: gold, silver",3598:"Canadian Malartic site: gold",
3599:"linked site: gold",3602:"company Probe Gold",3603:"company Galleon Gold",3605:"linked site: gold",3610:"company Eldorado Gold; linked site: gold",3611:"linked site: gold",3567:"company NexGold; linked site: gold",3562:"company Spanish Mountain Gold; the title also says copper",
3568:"company Labrador Iron Mines",3582:"direct shipping ore, Menihek iron district; company Tata Steel Minerals",3585:"company Ram River Coal",3606:"Fording River coal operation",3592:"copper: formerly Copper Mountain Mining",3576:"company Burgundy Diamond Mines",3584:"company Gensource Potash",
3591:"company Canadian Premium Sand",3604:"linked site: aluminium, alumina",3400:"description: ferrovanadium, ferromolybdenum",776:"high-purity alumina, as the Redlands project"}
NOMIN = {3363:"recycles mixed battery material: no single main mineral",3525:"recycles mixed battery material: no single main mineral",3577:"the list does not say what it would mine"}
# owners where our records give the split: project -> [(name, share, company pattern or None)], evidence
T="description"; N="project note"
OWN = {3612:([("*",100)],T),3613:([("Guardian Metal Resources plc",100)],T),3621:([("*",100)],T),3622:([("*",100)],T),3623:([("*",100)],T),3624:([("*",100)],T),3625:([("*",100)],T),
3669:([("*",50),("BHP Group Limited",50)],T),3670:([("*",46.4)],T),3680:([("*",50)],T),3681:([("*",70),("Mitsubishi",30)],T),3709:([("*",100)],T),3710:([("*",80),("ZCCM-IH",20)],T),
3711:([("*",90),("KPMC (Korea Resources)",10)],T),3713:([("*",100)],T),3763:([("*",80),("Noble Mineral Exploration Inc.",20)],"project name"),3768:([("*",50),("Greenstone Resources (formerly Barra Resources)",50)],T+" and government list"),3770:([("*",80)],T),
3849:([("*",None),("Ganfeng Lithium",None),("JEMSE",8.5)],T),3850:([("*",None),("Ganfeng Lithium",None)],T),3891:([("*",64.79)],T),3892:([("*",74)],T),3893:([("*",100)],T),3894:([("*",40),("Ivanhoe Electric Inc.",60)],T),
3955:([("*",50)],N),3978:([("*",49),("ENOF (Algerian state company)",48.5),("ORGM (Algerian state company)",2.5)],N),3981:([("*",100)],N),3982:([("*",100)],N),3983:([("*",100)],N),3984:([("*",100)],N),3985:([("*",100)],N),4018:([("*",100)],N),4019:([("*",100)],N),
3801:([("*",None),("Government of Tanzania",16)],N),3615:([("Brazilian Rare Earths Ltd",None)],T)}
NOOWN = {3846:"ownership disputed",3755:"company in liquidation",3757:"company in administration",3758:"company in administration",3848:"company in liquidation",3806:"company in receivership",3807:"company changed hands, needs a check",3804:"company delisted, needs a check",
3677:"takeover by Jiangxi Copper: needs a check",3684:"shared with Zijin, and takeover to check",3986:"sale of the controlling stake under way",3814:"being moved into a new company, needs a check",3688:"joint venture, shares not in our records",3883:"three partners, shares not in our records",3924:"old study, needs a check"}
norm = lambda s: re.sub(r"\b(limited|ltd|plc|inc|corp|corporation|nl|n l|pty|group|company|co|management|holdings)\b","",re.sub(r"[^a-z0-9 ]"," ",s.lower())).split()

def own_gap(c):
    c.execute("""select p.project_id,p.name,p.company_id,co.name,p.created_by,coalesce(p.description,'') from core.projects p left join core.companies co using(company_id)
      where p.is_active and not exists(select 1 from core.project_ownership o where o.project_id=p.project_id and o.is_active) order by 1"""); return c.fetchall()

def main(mode):
    g,c = connect(); c.execute("set statement_timeout='50s'")
    if mode=="--undo":
        b=json.load(open(BK,encoding="utf8"))
        c.execute("delete from core.project_ownership where created_by=%s",(TAG,)); print("owners removed",c.rowcount)
        for r in b["projects"]: c.execute("update core.projects set occurrence_id=%s,primary_commodity_id=%s,modified_by=%s,modified_date=%s where project_id=%s",(r[1],r[2],r[3],r[4],r[0]))
        g.commit(); print("projects restored",len(b["projects"])); return
    c.execute("select count(*) from core.projects where is_active"); total=c.fetchone()[0]
    c.execute("""select p.project_id,p.name,p.status,j.name,p.occurrence_id,p.primary_commodity_id,p.modified_by,p.modified_date::text,cm.commodity_name from core.projects p left join core.jurisdictions j using(jurisdiction_id) left join core.commodities cm on cm.commodity_id=p.primary_commodity_id where p.is_active
      and ((p.occurrence_id is null and p.geom is null and not exists(select 1 from core.occurrences x where x.project_id=p.project_id)) or p.primary_commodity_id is null)""")
    P={r[0]:r for r in c.fetchall()}
    gapP={k for k,r in P.items() if k<2000 and r[4] is None and k not in(776,790)}; gapM={k for k,r in P.items() if r[5] is None}
    mins={k:m for m,l in MIN.items() for k in l}
    assert gapP==set(POS)|set(NOPOS) and not set(POS)&set(NOPOS),(gapP^(set(POS)|set(NOPOS)))
    assert gapM==set(mins)|set(NOMIN) and len(mins)==sum(map(len,MIN.values())),(gapM^(set(mins)|set(NOMIN)))
    c.execute("select commodity_id,commodity_name from core.commodities where commodity_id=any(%s)",(list(C.values()),)); cn=dict(c.fetchall()); assert len(cn)==len(C)
    c.execute("select occurrence_id,name,country_name,lat,lon,coalesce(position_accuracy,''),array_to_string(commodities,','),is_active from core.occurrences where occurrence_id=any(%s)",([v[0] for v in POS.values()],)); O={r[0]:r for r in c.fetchall()}
    gap=own_gap(c); c.execute("select company_id,name from core.companies where is_active"); cos={}
    for i,n in c.fetchall(): cos.setdefault(" ".join(norm(n)),[]).append(i)
    cid=lambda n:(lambda l:l[0] if l and len(l)==1 else None)(cos.get(" ".join(norm(n))))
    c.execute("select project_id,string_agg(distinct company_as_published,' / ') from core.au_major_projects where is_active and project_id is not null group by 1"); au=dict(c.fetchall())
    rows=[]; left=[]
    for pid,name,co,coname,by,desc in gap:
        if pid in NOOWN: left.append((pid,name,coname,NOOWN[pid])); continue
        m=re.search(r"Latest (?:study|report).*?\)\s*\((?:library, )?loaded|Latest (?:study|report).*",desc); ys=re.findall(r"\b(20[12]\d)\b",re.sub(r"\((library, )?loaded[^)]*\)?","",m.group(0))) if m else []
        yr=int(ys[-1]) if ys else None
        if pid in OWN:
            for n,sh in OWN[pid][0]:
                nn,ci=(coname,co) if n=="*" else (n,cid(n)); assert nn,pid
                rows.append((pid,name,ci,nn,sh,2026 if pid in au and sh is None else (yr if OWN[pid][1]!=N else None),OWN[pid][1]))
        elif pid in au:
            a=re.sub(r" \(proposed acquisition.*","",au[pid]); rows.append((pid,name,co or cid(a),a,None,2026,"Australian Government major projects list"))
        elif co:
            first=" ".join(norm(re.split(r" \(|,| - ",desc)[0])[:2]); same=first and first.split()[0] in norm(coname)
            rows.append((pid,name,co,coname,None,yr if same else None,"company on our study summary" if same else "current owner as already recorded; the study names an earlier company"))
        else: left.append((pid,name,None,"no company in our records"))
    touched=sorted(set(POS)|set(mins)); bak=[[k,P[k][4],P[k][5],P[k][6],P[k][7]] for k in touched]
    for k,(o,gr,why) in POS.items():
        assert O[o][7] and O[o][3] is not None,k
        c.execute("update core.projects set occurrence_id=%s,modified_by=%s,modified_date=now() where project_id=%s and occurrence_id is null",(o,TAG,k)); assert c.rowcount==1,k
    for k,m in mins.items():
        c.execute("update core.projects set primary_commodity_id=%s,modified_by=%s,modified_date=now() where project_id=%s and primary_commodity_id is null",(C[m],TAG,k)); assert c.rowcount==1,k
    for r in rows: c.execute("insert into core.project_ownership(project_id,company_id,owner_name,share_pct,as_of_year,is_active,created_by,created_date) values(%s,%s,%s,%s,%s,true,%s,now())",(r[0],r[2],r[3],r[4],r[5],TAG))
    # checks, inside the same transaction
    c.execute("select count(*) from core.projects where is_active"); assert c.fetchone()[0]==total
    c.execute("select count(*) from (select project_id from core.project_ownership where is_active and created_by=%s group by 1 having sum(share_pct)>100.01) x",(TAG,)); assert c.fetchone()[0]==0
    c.execute("select count(*) from core.project_ownership a join core.project_ownership b using(project_id) where a.created_by=%s and b.created_by is distinct from %s and b.is_active",(TAG,TAG)); assert c.fetchone()[0]==0
    c.execute("""select p.project_id,p.name,j.name,o.country_name from core.projects p join core.occurrences o using(occurrence_id) left join core.jurisdictions j on j.jurisdiction_id=p.jurisdiction_id where p.project_id=any(%s)""",(list(POS),)); bad=[r for r in c.fetchall() if (r[2] or '').split()[0].lower() not in (r[3] or '').lower()]
    print("country differs:",bad); after=len(own_gap(c))
    sure=sum(v[1]=="sure" for v in POS.values())
    print(f"positions: {len(POS)} of {len(gapP)} ({sure} sure, {len(POS)-sure} likely), left {len(NOPOS)} | minerals: {len(mins)} of {len(gapM)}, left {len(NOMIN)} | owners: {len(rows)} rows for {len({r[0] for r in rows})} of {len(gap)} projects, left {len(left)} (recount {after}); with a share {len({r[0] for r in rows if r[4] is not None})}; rows linked to a company {sum(r[2] is not None for r in rows)}")
    if mode=="--run":
        assert not os.path.exists(BK),"backup exists: already run?"; json.dump({"projects":bak},open(BK,"w",encoding="utf8"),ensure_ascii=False); g.commit(); print("SAVED"); return
    g.rollback(); print("TRIAL ONLY: rolled back")
    from openpyxl import Workbook; from openpyxl.styles import Font,Alignment; w=Workbook(); w.remove(w.active)
    def sheet(t,h,R,wd):
        s=w.create_sheet(t); s.append(h); [s.append(list(r)) for r in R]; s.freeze_panes="A2"; s.auto_filter.ref=s.dimensions
        for x in s[1]: x.font=Font(bold=True)
        for i,v in enumerate(wd): s.column_dimensions["ABCDEFGHIJ"[i]].width=v
        for r in s.iter_rows(min_row=2):
            for x in r: x.alignment=Alignment(wrap_text=True,vertical="top")
    AC={"TOWN_CENTROID":"town centre","AREA_CENTROID":"area centre","MAP_READ":"read off a map","":"as published","SNAPPED":"town centre"}
    sheet("Map positions",["Project","Name","Country","Status","Catalogue site","Lat","Lon","Position is","Confidence","Evidence"],[(k,P[k][1],O[v[0]][2],P[k][2],f"{O[v[0]][1]} ({v[0]})",round(float(O[v[0]][3]),3),round(float(O[v[0]][4]),3),AC.get(O[v[0]][5],O[v[0]][5]),v[1],v[2]) for k,v in sorted(POS.items(),key=lambda x:(x[1][1]!="likely",x[0]))],[9,34,16,18,36,9,9,15,11,60])
    sheet("Main minerals",["Project","Name","Main mineral","Evidence"],[(k,P[k][1],cn[C[m]],MINWHY.get(k,"stated in the project's name, company or description")) for k,m in sorted(mins.items())],[9,60,20,60])
    sheet("Owners",["Project","Name","Owner","Share %","As of","Linked to company","Where it comes from"],[(r[0],r[1],r[3],r[4],r[5],"yes" if r[2] else "no",r[6]) for r in rows],[9,60,48,9,8,17,60])
    sheet("Left alone",["Project","Name","Gap","Why"],[(k,P[k][1],"map position",v) for k,v in sorted(NOPOS.items())]+[(k,P[k][1],"main mineral",v) for k,v in NOMIN.items()]+[(a,b,"owner",d) for a,b,_,d in left],[9,60,14,60])
    w.save("project_gaps_trial_20261231.xlsx")
    for r in rows:
        if r[6].startswith("current owner"): print("  earlier issuer:",r[0],r[3])
    print("no company:",[x for x in left if x[3].startswith("no comp")])
if __name__=="__main__": main(sys.argv[1] if len(sys.argv)>1 else "--dry")
