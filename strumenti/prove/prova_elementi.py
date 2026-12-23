"""Prova degli elementi orbitali mostrati nella pagina Orbita: python3 strumenti/prove/prova_elementi.py [25544,41866,23802] [osc|mean]
Usa il server già in ascolto sulla porta 8765 (o su KEPLARIO_PORTA), altrimenti ne avvia uno dalla cartella del sito; apre la pagina in
Chromium (playwright, con la rete bloccata tranne il sito) a un istante fisso e confronta gli elementi osculanti (stato SGP4 → elementi)
e medi (am, em, im, Om, om, mm, nm di python-sgp4) con quelli mostrati. Servono playwright e sgp4.
Senza numeri NORAD prova ISS, GOES 16 e POLAR (orbita bassa, geostazionaria, molto eccentrica); senza osc o mean prova tutti e due.
Ogni valore mostrato deve coincidere con quello ricalcolato entro una unità dell'ultima cifra mostrata (mezza unità è
l'arrotondamento, l'altra mezza copre le piccole differenze fra satellite.js e python-sgp4); altrimenti la prova esce con errore.
Gli argomenti che non sono numeri NORAD né osc/mean (per esempio la cartella del sito, come per le altre prove) si ignorano.
Poi controlla la rotazione della Terra: il tempo siderale di UT1 e il passaggio TEME → ITRS con il moto del polo della pagina
(atlante.terra, dati di data/eop.json) contro un calcolo fatto qui da capo (GMST 1982, interpolazione a 4 punti di UT1 − TAI,
R1(−yp)·R2(−xp)·R3(s′)), a istanti dal 1961 a oltre la fine del file, entro 1e-4″ e 1 mm; e latitudine, longitudine e quota
mostrate nella pagina Stato per gli stessi satelliti, entro una unità dell'ultima cifra.
Reads the Orbit page for a set of satellites in the browser at a fixed simulated instant and checks it against python-sgp4."""
import re, sys, json, math, pathlib
from playwright.sync_api import sync_playwright
from sgp4.api import Satrec, jday
from comune import ARGOMENTI_CHROMIUM, apri, avvia_server, contesto, ferma_server, fine, osserva
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from aggiorna_eop import decodifica, tai_utc
MU=398600.4418; RE=6378.137
T0=1794697200000  # fixed simulated instant (ms)
def num(t):
    t=t.replace('−','-').replace(' ','').replace(' ','').replace(',','.')
    try: return float(t)
    except: return float('nan')
def elems(r,v):
    rm=math.sqrt(sum(x*x for x in r)); vm=math.sqrt(sum(x*x for x in v)); rv=sum(a*b for a,b in zip(r,v))
    h=[r[1]*v[2]-r[2]*v[1],r[2]*v[0]-r[0]*v[2],r[0]*v[1]-r[1]*v[0]]; hm=math.sqrt(sum(x*x for x in h))
    n=[-h[1],h[0],0]; nm=math.hypot(n[0],n[1]); c1=vm*vm-MU/rm
    ev=[(c1*r[k]-rv*v[k])/MU for k in range(3)]; e=math.sqrt(sum(x*x for x in ev)); a=1/(2/rm-vm*vm/MU)
    i=math.degrees(math.acos(h[2]/hm)); O=math.degrees(math.atan2(h[0],-h[1]))%360
    w=math.degrees(math.acos(max(-1,min(1,(n[0]*ev[0]+n[1]*ev[1])/(nm*e))))); w= 360-w if ev[2]<0 else w
    nu=math.degrees(math.acos(max(-1,min(1,sum(a_*b for a_,b in zip(ev,r))/(e*rm))))); nu=360-nu if rv<0 else nu
    return dict(a=a,e=e,i=i,O=O,w=w,nu=nu,T=2*math.pi*math.sqrt(a**3/MU)/60,hp=a*(1-e)-RE,ha=a*(1+e)-RE,h=hm)
def unita(t):
    """Valore di una unità dell'ultima cifra mostrata: 0,001 per «71,663», 1 per «52 040»."""
    t=t.replace(' ','').replace(' ','').replace(' ','')
    return 10.0**-len(t.split(',')[1]) if ',' in t else 1.0
# ---- rotazione della Terra, calcolata qui da capo (stesse convenzioni della pagina: TEME e GMST 1982 di SGP4, IERS 2010 per il polo)
AS=math.pi/648000
EOPJ=json.loads((pathlib.Path(__file__).resolve().parents[2]/'data'/'eop.json').read_text(encoding='utf-8')); EOPD=decodifica(EOPJ)
EOP0, EOPN = EOPJ['mjd0'], len(EOPJ['u'])
def eop(mj):
    """UT1 − UTC (s), xp, yp (rad) a MJD (UTC) mj: Lagrange a 4 punti su UT1 − TAI, che non salta con i secondi intercalari."""
    d=mj-EOP0
    if d<0: return 0.0,0.0,0.0
    if d>=EOPN-1: u,x,y=EOPD[EOP0+EOPN-1]; return u,x*AS,y*AS
    i=max(0,min(EOPN-4,math.floor(d)-1)); p=d-i
    w=[-(p-1)*(p-2)*(p-3)/6,p*(p-2)*(p-3)/2,-p*(p-1)*(p-3)/2,p*(p-1)*(p-2)/6]
    k=[EOP0+i+n for n in range(4)]
    return (sum(w[n]*(EOPD[k[n]][0]-tai_utc(k[n])) for n in range(4))+tai_utc(mj),
            sum(w[n]*EOPD[k[n]][1] for n in range(4))*AS, sum(w[n]*EOPD[k[n]][2] for n in range(4))*AS)
def gmst82(jd):
    T=(jd-2451545.0)/36525; s=67310.54841+(876600*3600+8640184.812866)*T+0.093104*T*T-6.2e-6*T**3
    return (s%86400)/240*math.pi/180
def rot(ax,a,v):
    c,s=math.cos(a),math.sin(a); x,y,z=v
    if ax==1: return [x,c*y+s*z,-s*y+c*z]
    if ax==2: return [c*x-s*z,y,s*x+c*z]
    return [c*x+s*y,-s*x+c*y,z]
def teme_itrs(ms,r):
    mj=ms/864e5+40587; dut1,xp,yp=eop(mj); g=gmst82(mj+2400000.5+dut1/86400)
    sp=-47e-6*AS*(ms-946728000000)/(36525*864e5)
    return g,rot(1,-yp,rot(2,-xp,rot(3,sp,rot(3,g,r)))),dut1
def geodetica(v):
    """Latitudine e longitudine (gradi) e quota (km) WGS 84, per iterazione fino a convergenza."""
    a=6378.137; f=1/298.257223563; e2=f*(2-f); p=math.hypot(v[0],v[1]); lat=math.atan2(v[2],p*(1-e2))
    for _ in range(50):
        N=a/math.sqrt(1-e2*math.sin(lat)**2); h=p/math.cos(lat)-N; n=math.atan2(v[2],p*(1-e2*N/(N+h)))
        if abs(n-lat)<1e-15: lat=n; break
        lat=n
    N=a/math.sqrt(1-e2*math.sin(lat)**2)
    return math.degrees(lat),math.degrees(math.atan2(v[1],v[0])),p/math.cos(lat)-N
def ms_iso(t): return __import__('datetime').datetime.fromisoformat(t.replace('Z','+00:00')).timestamp()*1000
# istanti: prima dei dati (1961), anni '60 (TAI − UTC che varia), attorno al secondo intercalare del 2016, oggi, previsione, dopo la fine del file
CASI_TERRA=[('1961-06-01T12:00:00Z',[5000.0,4000.0,2500.0]),('1965-05-05T05:05:00Z',[0.0,-6900.0,800.0]),('2016-12-31T23:30:00Z',[6800.0,0.0,0.0]),
            ('2017-01-01T00:30:00Z',[6800.0,0.0,0.0]),('2026-11-14T23:00:00Z',[4567.8,-3210.4,3999.1]),('2026-12-11T12:00:00Z',[-6000.0,1500.0,2500.0]),
            ('2027-06-01T00:00:00Z',[100.0,7000.0,-300.0]),((EOP0+EOPN+30-40587)*864e5+3.6e6*7.5,[-3000.0,-5000.0,-3500.0])]
def terra(pg):
    pg.wait_for_function('Motore.eopInfo!==null',timeout=60000); out=R.setdefault('terra',{})
    gmax=rmax=0
    for t,r in CASI_TERRA:
        ms=ms_iso(t) if isinstance(t,str) else t; jd=ms/864e5+2440587.5
        g,v,dut1=teme_itrs(ms,r)
        res=pg.evaluate('([jd,r])=>{ const T=atlante.terra, g=T.gst(jd), v=T.temeToItrs(jd,r); return {g, v, dut1:T.eoq.dut1}; }',[jd,r])
        dg=((res['g']-g+math.pi)%(2*math.pi)-math.pi)/AS; dr=math.dist(res['v'],v)*1e6
        gmax=max(gmax,abs(dg)); rmax=max(rmax,dr); nome=t if isinstance(t,str) else 'fine file + 30 g'
        out[nome]={'UT1-UTC pagina/qui':[round(res['dut1'],7),round(dut1,7)],'scarto GMST (″)':float('%.2g'%dg),'scarto ITRS (mm)':float('%.2g'%dr)}
        if not abs(dg)<=1e-4: problemi.append('%s: tempo siderale della pagina diverso di %.3g″'%(nome,dg))
        if not dr<=1.0: problemi.append('%s: posizione ITRS della pagina diversa di %.3g mm'%(nome,dr))
    out['massimi']={'GMST (″)':float('%.2g'%gmax),'ITRS (mm)':float('%.2g'%rmax)}
    print('terra: massimi GMST %.2g″, ITRS %.2g mm'%(gmax,rmax),file=sys.stderr)
STORICI=json.loads((pathlib.Path(__file__).resolve().parents[2]/'data'/'storici'/'indice.json').read_text(encoding='utf-8'))['sat']
def scegli(pg,nid):
    """Sceglie il satellite e, se a T0 vale l'orbita di allora (data/storici/, oltre 3 giorni dall'epoca del catalogo), aspetta che sia arrivata:
    altrimenti si leggerebbero le due righe di oggi e poi gli elementi di allora. Falso se il satellite non è nel catalogo."""
    if not pg.evaluate('n=>{atlante.select(n); return atlante.state().sel===n}',nid): return False
    v=STORICI.get(str(nid)); jd=T0/864e5+2440587.5
    if v and v[1]<=jd<=v[2]:
        pg.wait_for_function('([n,jd])=>{const s=atlante.sats.find(s=>s.norad===n), r=(s.sto0||s).rec; return Math.abs(jd-r.jdsatepoch)<=3||s.stoK>=0}',arg=[nid,jd],timeout=60000)
    return True
def stato(pg,nid,tle):
    """Latitudine, longitudine e quota della pagina Stato contro python-sgp4 + rotazione qui sopra + WGS 84."""
    pg.evaluate("atlante.setTab('stato')"); pg.wait_for_timeout(250)
    d={k:pg.inner_text('#'+k) for k in ('sLat','sLon','sAlt')}
    s=Satrec.twoline2rv(tle[1].strip(),tle[2].strip()); err,r,_=s.sgp4(T0/864e5+2440587.5,0.0)
    if err: problemi.append('%d: python-sgp4 dà errore %d'%(nid,err)); return
    lat,lon,h=geodetica(teme_itrs(T0,list(r))[1])
    seg=lambda t,neg: -1 if t.strip().endswith(neg) else 1
    got={'sLat':num(d['sLat'].split('°')[0])*seg(d['sLat'],'S'),'sLon':num(d['sLon'].split('°')[0])*(-1 if d['sLon'].strip()[-1] in 'OW' else 1),'sAlt':num(d['sAlt'])}
    ref={'sLat':lat,'sLon':lon,'sAlt':h}; R.setdefault('stato',{})[nid]={}
    for k in ref:
        u=unita(d[k].split('°')[0]); diff=got[k]-ref[k]
        if k=='sLon': diff=(diff+180)%360-180
        R['stato'][nid][k]=[d[k],float('%.9g'%ref[k]),float('%.3g'%diff)]
        if not abs(diff)<=u: problemi.append('%d Stato %s: mostrato %s, ricalcolato %.9g (scarto %.3g, ammesso %.3g)'%(nid,k,d[k],ref[k],diff,u))
ARG=sys.argv[1:]
IDS=next(([int(x) for x in a.split(',')] for a in ARG if re.fullmatch(r'\d+(,\d+)*',a)),[25544,41866,23802])
MODI=[a for a in ARG if a in ('osc','mean')] or ['osc','mean']
PORT,srv=avvia_server(pathlib.Path(__file__).resolve().parents[2],8765); URL='http://127.0.0.1:%d/'%PORT
R={}; problemi=[]
def main():
  with sync_playwright() as p:
    b=p.chromium.launch(args=ARGOMENTI_CHROMIUM); pg=osserva(contesto(b,URL,viewport={'width':1440,'height':900},locale='it-IT').new_page(),URL,problemi)
    apri(pg,URL,attesa_sonde=False); pg.wait_for_function('atlante.sats && atlante.sats.length>1000',timeout=120000)
    pg.click('#btnPlay'); pg.evaluate('t=>atlante.setTime(t)',T0); pg.wait_for_timeout(300)
    for mode in MODI:
      R[mode]={}
      for nid in IDS:
        if not scegli(pg,nid): print(nid,'not in catalog'); R[mode][nid]='non nel catalogo'; continue
        pg.evaluate("atlante.setTab('dati')"); pg.wait_for_timeout(250); tle=pg.inner_text('#tleTxt').split('\n')
        pg.evaluate("atlante.setTab('orbita')"); pg.wait_for_timeout(250)
        if mode=='mean': pg.click('#segMean'); pg.wait_for_timeout(300)
        else: pg.click('#segOsc'); pg.wait_for_timeout(300)
        d={k:pg.inner_text('#'+k) for k in ['eA','eE','eI','eO','eW','eNu','eT','eHp','eHa','eX','eAnomL']}
        unitT=pg.evaluate("document.getElementById('eT').nextElementSibling.textContent")
        s=Satrec.twoline2rv(tle[1].strip(),tle[2].strip())
        jd=T0/86400000+2440587.5; err,r,v=s.sgp4(jd,0.0)
        if err: problemi.append('%d: python-sgp4 dà errore %d'%(nid,err)); continue
        if mode=='osc':
            E=elems(r,v); ref=dict(eA=E['a'],eE=E['e'],eI=E['i'],eO=E['O'],eW=E['w'],eNu=E['nu'],eT=E['T'],eHp=E['hp'],eHa=E['ha'],eX=E['h'])
        else:
            a=s.am*6378.135
            ref=dict(eA=a,eE=s.em,eI=math.degrees(s.im),eO=math.degrees(s.Om)%360,eW=math.degrees(s.om)%360,eNu=math.degrees(s.mm)%360,eT=2*math.pi/s.nm,eHp=a*(1-s.em)-RE,eHa=a*(1+s.em)-RE)
        out=[]; R[mode][nid]={'nome':tle[0].strip(),'anomalia':d['eAnomL']}
        for k,rv_ in ref.items():
            got=num(d[k]); u=unita(d[k])
            if k=='eT':
                f={'min':1,'giorni':1440,'anni':1440*365.25}.get(unitT)
                if f is None: problemi.append('%d %s: unità del periodo inattesa «%s»'%(nid,mode,unitT)); continue
                got*=f; u*=f
            diff=got-rv_
            if k in ('eO','eW','eNu'): diff=(diff+180)%360-180
            R[mode][nid][k]=[d[k],float('%.9g'%rv_),float('%.3g'%diff)]
            if not abs(diff)<=u: problemi.append('%d %s %s: mostrato %s, ricalcolato %.9g (scarto %.3g, ammesso %.3g)'%(nid,mode,k,d[k],rv_,diff,u))
            out.append('%s %s/%s(%.3g)'%(k,d[k],('%.6g'%rv_),diff))
        print(mode,nid,tle[0].strip(),'|',d['eAnomL'],'\n   ',' '.join(out),file=sys.stderr)
    if not any(isinstance(x,dict) for m in R.values() for x in m.values()): problemi.append('nessun satellite trovato nel catalogo')
    for nid in IDS:
      if scegli(pg,nid):
        pg.evaluate("atlante.setTab('dati')"); pg.wait_for_timeout(250); stato(pg,nid,pg.inner_text('#tleTxt').split('\n'))
    terra(pg)
    b.close()
try: main()
finally: ferma_server(srv)
fine(R,problemi)
