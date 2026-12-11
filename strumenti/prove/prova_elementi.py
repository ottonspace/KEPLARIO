"""Prova degli elementi orbitali mostrati nella pagina Orbita: python3 strumenti/prove/prova_elementi.py [25544,41866,23802] [osc|mean]
Usa il server già in ascolto sulla porta 8765 (o su KEPLARIO_PORTA), altrimenti ne avvia uno dalla cartella del sito; apre la pagina in
Chromium (playwright, con la rete bloccata tranne il sito) a un istante fisso e confronta gli elementi osculanti (stato SGP4 → elementi)
e medi (am, em, im, Om, om, mm, nm di python-sgp4) con quelli mostrati. Servono playwright e sgp4.
Senza numeri NORAD prova ISS, GOES 16 e POLAR (orbita bassa, geostazionaria, molto eccentrica); senza osc o mean prova tutti e due.
Ogni valore mostrato deve coincidere con quello ricalcolato entro una unità dell'ultima cifra mostrata (mezza unità è
l'arrotondamento, l'altra mezza copre le piccole differenze fra satellite.js e python-sgp4); altrimenti la prova esce con errore.
Gli argomenti che non sono numeri NORAD né osc/mean (per esempio la cartella del sito, come per le altre prove) si ignorano.
Reads the Orbit page for a set of satellites in the browser at a fixed simulated instant and checks it against python-sgp4."""
import re, sys, json, math, pathlib
from playwright.sync_api import sync_playwright
from sgp4.api import Satrec, jday
from comune import ARGOMENTI_CHROMIUM, apri, avvia_server, contesto, ferma_server, fine, osserva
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
        ok=pg.evaluate('n=>{atlante.select(n); return atlante.state().sel===n}',nid)
        if not ok: print(nid,'not in catalog'); R[mode][nid]='non nel catalogo'; continue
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
    b.close()
try: main()
finally: ferma_server(srv)
fine(R,problemi)
