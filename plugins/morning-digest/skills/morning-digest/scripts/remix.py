# remix.py script.txt out.mp3 "Title" SEED VOICES_DIR ; озвучка берётся из VOICES_DIR/001_F.wav ... (номера в lines.tsv); строки: "# Глава", "F: текст", "M: текст", F!/M! = живее, F~/M~ = перебивает
import sys,re,os,tempfile,subprocess,warnings,numpy as np,soundfile as sf
warnings.filterwarnings('ignore')
from scipy.signal import resample_poly,lfilter,butter
src,out,title,seed,vdir=sys.argv[1:6];TMP=tempfile.mkdtemp();SR=44100;R=np.random.default_rng(int(seed))
def say(w,n,fast):
    x,r=sf.read(os.path.join(vdir,f'{n:03d}_{w}.wav'),always_2d=True);x=x.mean(1);d=np.gcd(SR,r)
    x=resample_poly(x,SR//d,r//d);m=np.abs(x).max()
    assert m>0,f'пустой файл {n:03d}_{w}.wav'
    x=x/m*.9
    x=lfilter(*butter(2,75/(SR/2),'high'),x)
    n=np.where(np.abs(x)>.01)[0];x=x[max(n[0]-400,0):n[-1]+1500]
    x=np.tanh(1.5*x*.11/np.sqrt(np.mean(x[np.abs(x)>.02]**2)));return x*(1.06 if fast else 1)
def tone(f,d,kind):
    t=np.arange(int(d*SR))/SR
    if kind=='pluck':return sum(np.sin(2*np.pi*f*k*t)/k**1.5*np.exp(-t*(3+2*k)) for k in range(1,6))
    if kind=='bass':return np.tanh(2*np.sin(2*np.pi*f*t))*np.exp(-t*3)*np.minimum(1,t*200)
    a=np.minimum(1,t/.15)*np.minimum(1,(d-t)/.25);return a*sum(np.sin(2*np.pi*f*(1+q)*t)+.3*np.sin(4*np.pi*f*(1+q)*t) for q in(-.003,.003))/2
def hz(m):return 440*2**((m-69)/12)
def loop(root,bpm,prog,full):
    b=60/bpm;N=int(len(prog)*4*b*SR);L=np.zeros((N+SR*2,2))
    def put(x,at,g,p=0):
        i=int(at*SR);x=x[:len(L)-i];L[i:i+len(x),0]+=x*g*(1-p);L[i:i+len(x),1]+=x*g*(1+p)
    for c,(deg,mi) in enumerate(prog):
        r=root+deg;ch=[r,r+(3 if mi else 4),r+7,r+12];T=c*4*b
        for n in ch[:3]:put(tone(hz(n),4*b,'pad'),T,.05,(n%3-1)*.3)
        for s in(0,1.5,2.5):put(tone(hz(r-24),b,'bass'),T+s*b,.22)
        for s in range(8):
            put(tone(hz(ch[(s*3+c)%4]+12),.5,'pluck'),T+s*b/2,.10 if full else .06,.4*(-1)**s)
            h=R.normal(size=int(.05*SR))*np.exp(-np.arange(int(.05*SR))/(.012*SR));put(np.diff(h,prepend=0),T+s*b/2,.05 if s%2 else .025,.2)
        t=np.arange(int(.25*SR))/SR
        for s in range(4):
            put(np.sin(2*np.pi*(48*t+9*(1-np.exp(-t*30))))*np.exp(-t*14),T+s*b,.5 if full else .25)
            if s%2:put(R.normal(size=len(t))*np.exp(-t*22),T+s*b,.14 if full else .05)
    L[:SR*2]+=L[N:];return L[:N]
P=[[(0,0),(7,0),(9,1),(5,0)],[(9,1),(5,0),(0,0),(7,0)],[(0,0),(9,1),(5,0),(7,0)]]
theme=loop(60,122,P[0]*2,True)
beds=[loop(60+k,b,P[i%3]*2,False) for i,(k,b) in enumerate([(0,112),(-3,104),(2,116),(-5,100)])]
def fade(x,a,z):
    x=x.copy();a=int(a*SR);z=int(z*SR)
    if a:x[:a]*=np.linspace(0,1,a)[:,None]
    x[-z:]*=np.linspace(1,0,z)[:,None]**1.5;return x
def rep(x,n):return np.tile(x,(n//len(x)+1,1))[:n]
def jingle():
    b=60/122;x=np.zeros((int(2.6*SR),2))
    for i,n in enumerate([72,76,79,84,79,86]):
        y=tone(hz(n),1.2,'pluck');s=int(i*b/3*SR);m=min(len(y),len(x)-s);x[s:s+m]+=y[:m,None]*[.24,.2]
    return fade(x,0,.6)
lines=[l.strip() for l in open(src,encoding='utf-8') if l.strip()]
need=[f'{i:03d}_{l[0]}.wav' for i,l in enumerate([l for l in lines if l[0]!='#'],1)]
miss=[f for f in need if not os.path.exists(os.path.join(vdir,f))]
if miss:sys.exit(f'Нет {len(miss)} файлов: '+', '.join(miss))
num=0
sp=[];mus=[];ch=[];pos=6.0;first=True;st=None;k=0;prev=None
def close(e):
    global k
    if st is not None:mus.append(('bed',st,e,beds[k%4]));k+=1
for l in lines:
    if l[0]=='#':
        if first:ch.append((0,l[1:].strip()));first=False;st=5.0
        else:
            close(pos+.8);ch.append((pos+.2,l[1:].strip()));mus.append(('j',pos+.2,0,jingle()));pos+=2.3;st=pos-.6
        prev=None;continue
    w,f,t=re.match(r'([FM])([!~]?):\s*(.+)',l).groups();num+=1;x=say(w,num,f=='!')
    pos+=0 if prev is None else(-.12 if f=='~' else .12 if prev!=w and len(t)<60 else R.uniform(.2,.38))
    sp.append((pos,x,-.12 if w=='F' else .12));pos+=len(x)/SR;prev=w
close(pos+1);END=pos+11;N=int(END*SR);voice=np.zeros((N,2));M=np.zeros((N,2))
for a,x,p in sp:
    i=int(a*SR);voice[i:i+len(x)]+=x[:,None]*[1-p,1+p]
def add(x,a,g):
    i=int(a*SR);x=x[:N-i];M[i:i+len(x)]+=x*g
add(fade(rep(theme,int(8.5*SR)),.05,3),0,.62)
add(fade(rep(theme,int(11.5*SR)),1.2,4),pos-.6,.62)
for kind,a,e,x in mus:
    if kind=='j':add(x,a,.9)
    else:add(fade(rep(x,int((e-a)*SR)),1,1),a,.42)
env=np.abs(voice).max(1);q=441;e=env[:len(env)//q*q].reshape(-1,q).max(1);g=np.empty(len(e));s=0
for i,v in enumerate(e):
    z=1. if v>.02 else 0.;s+=(z-s)*(.25 if z>s else .02);g[i]=1-.86*s
g=np.interp(np.arange(N),np.arange(len(g))*q,g);mix=voice*.75+M*g[:,None]
sf.write(TMP+'/mix.wav',mix/max(1,np.abs(mix).max()),SR)
meta=f';FFMETADATA1\ntitle={title}\nartist=Радио Суботица\ngenre=Podcast\n'
for i,(a,t) in enumerate(ch):
    z=ch[i+1][0] if i+1<len(ch) else END;meta+=f'[CHAPTER]\nTIMEBASE=1/1000\nSTART={int(a*1000)}\nEND={int(z*1000)}\ntitle={t}\n'
    print(f'{int(a)//60:02d}:{int(a)%60:02d} {t}')
open(TMP+'/meta.txt','w',encoding='utf-8').write(meta)
subprocess.run(['ffmpeg','-y','-v','error','-i',TMP+'/mix.wav','-i',TMP+'/meta.txt','-map_metadata','1','-map_chapters','1','-af','alimiter=limit=0.7:level=false,loudnorm=I=-16:TP=-2:LRA=9','-ar','44100','-b:a','128k','-id3v2_version','3',out],check=True)
