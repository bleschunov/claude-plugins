# tighten.py IN_DIR OUT_DIR [MAX_PAUSE=0.4]: сжимает тишину внутри реплики до MAX_PAUSE с; речь не трогает
import sys,os,numpy as np,soundfile as sf
src,dst=sys.argv[1:3];mp=float(sys.argv[3]) if len(sys.argv)>3 else .4;os.makedirs(dst,exist_ok=True)
for fn in sorted(os.listdir(src)):
    if not fn.endswith('.wav'):continue
    a,sr=sf.read(os.path.join(src,fn));f=int(sr*.01);n=len(a)//f
    q=np.sqrt(np.mean(a[:n*f].reshape(-1,f)**2,1))<.01;keep=np.ones(len(a),bool);i=0;lim=int(mp/.01)
    while i<n:
        if q[i]:
            j=i
            while j<n and q[j]:j+=1
            if j-i>lim and i>0 and j<n:  # только внутри, края обрежет remix.py
                c=(i+lim//2)*f;keep[c:c+(j-i-lim)*f]=False
            i=j
        else:i+=1
    sf.write(os.path.join(dst,fn),a[keep],sr,subtype='PCM_16')
