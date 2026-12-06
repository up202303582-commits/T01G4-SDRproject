import re,sys,collections,statistics as st
ENC=["BPSK 1/2","BPSK 3/4","QPSK 1/2","QPSK 3/4","16-QAM 1/2","16-QAM 3/4","64-QAM 2/3","64-QAM 3/4"]
RATE=[6,9,12,18,24,36,48,54]
RX_FE=re.compile(r'frame_equalizer :info: encoding: (\d) - length: (\d+) - symbols: (\d+)')
RX_DM=re.compile(r'decode_mac :info: encoding: (\d) - length: (\d+) - symbols: (\d+)')
def parse(fn):
    t=open(fn,encoding='utf-8',errors='replace').read()
    L=t.splitlines(); hdr=L[0]
    fr=[];sig=[];dm=[];ov=0;last=None
    for l in L:
        m=re.match(r'^(O+)',l)
        if m: ov+=len(m.group(1))
        for a in RX_FE.findall(l): sig.append(tuple(map(int,a)))
        for a in RX_DM.findall(l): dm.append(tuple(map(int,a))); last=dm[-1]
        i=l.find('W8FRAME ')
        if i>=0:
            s=l[i+8:]; j=s.find('frame_equalizer'); s=s[:j] if j>=0 else s
            p=s.rsplit(None,6)
            try: fr.append((p[0],int(p[1]),float(p[2]),float(p[3]),last[0] if last else -1,p[5],p[6]))
            except Exception: pass
    return dict(hdr=hdr,fr=fr,sig=sig,dm=dm,ov=ov)
if __name__=='__main__':
    d=parse(sys.argv[1]); fr=d['fr']
    print(d['hdr']); print('FCS ok',len(fr),'SIGNAL ok',len(d['sig']),'decode_mac',len(d['dm']),'O',d['ov'])
    print(collections.Counter(f[0] for f in fr).most_common())
    print('enc FCS', sorted(collections.Counter(f[4] for f in fr).items()))
    print('enc SIG', sorted(collections.Counter(s[0] for s in d['sig']).items()))
    print('dm sym max', max(x[2] for x in d['dm']), 'sig sym>dm max', sum(1 for s in d['sig'] if s[2]>max(x[2] for x in d['dm'])))
    s=[f[2] for f in fr]; c=[f[3] for f in fr]
    print('snr',min(s),st.median(s),max(s),'cfo',min(c),st.median(c),max(c))
    print('types x enc', collections.Counter((f[0],f[4]) for f in fr).most_common(25))
