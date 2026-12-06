import struct,sys
def recs(fn):
    b=open(fn,'rb').read(); i=24; R=[]
    while i+16<=len(b):
        s,us,il,ol=struct.unpack('<IIII',b[i:i+16]); d=b[i+16:i+16+il]; i+=16+il
        rl=struct.unpack('<H',d[2:4])[0]; R.append(d[rl:])
    return R
def mac(x): return x.hex(':')
def pairs(fn):
    R=recs(fn); rts=0; ok=0; cts=0; cts_self=0; ctsrts=0
    for k,m in enumerate(R):
        st=(m[0]>>2&3, m[0]>>4)
        if st==(1,11):
            rts+=1; ta=mac(m[10:16])
            if k+1<len(R) and (R[k+1][0]>>2&3,R[k+1][0]>>4)==(1,12) and mac(R[k+1][4:10])==ta: ok+=1
        if st==(1,12):
            cts+=1
            prev=R[k-1] if k else None
            if prev is not None and (prev[0]>>2&3,prev[0]>>4)==(1,11) and mac(prev[10:16])==mac(m[4:10]): ctsrts+=1
    return rts,ok,cts,ctsrts
if __name__=='__main__': print(pairs(sys.argv[1]))
