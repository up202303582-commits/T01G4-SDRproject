import re,sys,os,numpy as np
FS=5e6; K=2*np.pi*80/FS
ROW=re.compile(r"PHASEPROBE frame=(\d+) nsym=(\d+) drift=([-\d.]+) flip=([-\d.]+) beta=([^ ]+) slope=(\S+)")
def stats(p):
    t=open(p,errors='replace').read()
    d=dict(trig=t.count('Tag Debug: short'),long=t.count('Tag Debug: long'),sig=t.count('decode_mac :info'),dec=t.count('VERBOSE PDU DEBUG PRINT'),O=len(re.findall(r'(?m)^O+',t)))
    snr=[float(x) for x in re.findall(r'\(snr \. ([-+\d.eE]+)\)',t)]; fo=[float(x) for x in re.findall(r'\(frequency offset \. ([-+\d.eE]+)\)',t)]
    d['snr']=np.mean(snr) if snr else np.nan; d['fo']=np.mean(fo) if fo else np.nan; d['fo_rms']=np.std(fo) if fo else np.nan
    rows=ROW.findall(t); st=[];sc=[]
    for r in rows:
        b=np.unwrap(np.array([float(v) for v in r[4].split(',')]));
        if len(b)<4: continue
        n=np.arange(len(b)); a=np.polyfit(n,b,1); st.append(a[0]); sc.append(np.std(b-np.polyval(a,n)))
    d['nprobe']=len(st); d['step']=np.median(st) if st else np.nan; d['step_sd']=np.std(st) if st else np.nan
    d['scat']=np.median(sc) if sc else np.nan
    d['drift']=np.median([float(r[2]) for r in rows]) if rows else np.nan
    d['flip']=np.mean([float(r[3]) for r in rows]) if rows else np.nan
    d['nsym']=int(np.median([int(r[1]) for r in rows])) if rows else 0
    return d
if __name__=='__main__':
    for p in sys.argv[1:]:
        s=stats(p); n=os.path.basename(p)[:-4]
        print(f"{n:16s} trig {s['trig']:5d} long {s['long']:5d} dec {s['dec']:4d} O {s['O']:3d} snr {s['snr']:5.1f} fo {s['fo']:9.0f} probe {s['nprobe']:4d} nsym {s['nsym']:3d} step {s['step']:.4f}±{s['step_sd']:.4f} ({s['step']/K:7.0f} Hz) scat {s['scat']:.3f} drift {s['drift']:7.2f} flip {s['flip']:.2f}")
