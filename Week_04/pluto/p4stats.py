import re,sys,os,numpy as np
FS=5e6
def f(x):
    try: return float(x)
    except ValueError: return float('nan')
def stats(path):
    t=open(path,errors='replace').read()
    d=dict(trig=t.count('Tag Debug: short'),long=t.count('Tag Debug: long'),sig=t.count('decode_mac :info'),dec=t.count('VERBOSE PDU DEBUG PRINT'),O=len(re.findall(r'(?m)^O+',t)))
    snr=[float(x) for x in re.findall(r'\(snr \. ([-+\d.eE]+)\)',t)]
    fo=[float(x) for x in re.findall(r'\(frequency offset \. ([-+\d.eE]+)\)',t)]
    d['snr']=np.mean(snr) if snr else float('nan')
    d['fo_mean']=np.mean(fo) if fo else float('nan'); d['fo_rms']=np.sqrt(np.mean(np.square(fo))) if fo else float('nan')
    ss=[float(x) for x in []]
    ss=[f(x) for x in re.findall(r'Source: sync_short\s+Key: wifi_start\s+Value: ([-+\d.eE]+)',t)]
    sl=[f(x) for x in re.findall(r'Source: sync_long\s+Key: wifi_start\s+Value: ([-+\d.eE]+)',t)]
    d['coarse_hz']=np.nanmedian(ss)*FS/(2*np.pi) if ss else float('nan')
    d['fine_hz']=np.nanmedian(sl)*FS/(2*np.pi) if sl else float('nan')
    d['err']=t.count('Error') + t.count('ERROR')
    return d
if __name__=='__main__':
    for p in sys.argv[1:]:
        s=stats(p); n=os.path.basename(p)[:-4]
        print(f"{n:12s} trig {s['trig']:5d} long {s['long']:5d} sig {s['sig']:4d} dec {s['dec']:4d} O {s['O']:3d} snr {s['snr']:.1f} fo {s['fo_mean']:.0f}/{s['fo_rms']:.0f} coarse {s['coarse_hz']:.0f} fine {s['fine_hz']:.0f} err {s['err']}")
