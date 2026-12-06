import sys,collections,statistics as st
from week8_analysis import parse,RATE,ENC
from week8_pairs import pairs
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt, numpy as np
plt.rcParams['font.family']='DejaVu Sans'
R='pluto/runs/'
d=parse(R+'W8_live.log'); fr=d['fr']
TY={'Outro':'CF-End / other'}
# fig01 types x rate
types=[t for t,_ in collections.Counter(f[0] for f in fr).most_common()]
encs=sorted(set(f[4] for f in fr))
cols={0:'#2a78b5',2:'#3f9a5a',4:'#c9822b'}
fig,ax=plt.subplots(figsize=(11,4.8)); left=np.zeros(len(types))
for e in encs:
    v=np.array([sum(1 for f in fr if f[0]==t and f[4]==e) for t in types])
    ax.barh(range(len(types)),v,left=left,color=cols.get(e,'#888'),label='%s (%d Mb/s)'%(ENC[e],RATE[e]),height=0.62,edgecolor='white',linewidth=2)
    left+=v
for i,v in enumerate(left): ax.text(v+3,i,str(int(v)),va='center',fontsize=10)
ax.set_yticks(range(len(types))); ax.set_yticklabels([TY.get(t,t) for t in types]); ax.invert_yaxis()
ax.set_xlabel('frames with a correct FCS in 200 s'); ax.legend(frameon=False,loc='lower right',title='rate from the SIGNAL field')
ax.set_title('Figure 1: what the Pluto decoded from the real network on channel 6 (%d frames, 200 s)'%len(fr),fontsize=12,loc='left')
for s in ['top','right']: ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig('fig01_live_types.png',dpi=130)
# fig02 SIGNAL encodings
c=collections.Counter(s[0] for s in d['sig']); base=st.median([c[e] for e in (1,2,3,5,6,7)])
fig,ax=plt.subplots(figsize=(11,4.6))
x=np.arange(8); v=[c[e] for e in range(8)]
ax.bar(x,v,color=['#c9822b' if e in (0,4) else '#9db4c8' for e in range(8)],width=0.6)
ax.axhline(base,color='#555',ls='--',lw=1.2); ax.text(6,base+650,'dashed line ≈ %d per rate:\nnoise that happened to pass the SIGNAL checks'%base,ha='center',fontsize=9.5,color='#444')
for i,val in enumerate(v): ax.text(i,val+60,str(val),ha='center',fontsize=9.5)
ax.set_xticks(x); ax.set_xticklabels(['%s\n%d Mb/s'%(ENC[e],RATE[e]) for e in range(8)],fontsize=9)
ax.set_ylabel('valid SIGNAL fields in 200 s')
ax.set_title('Figure 2: rate field of all %d SIGNAL fields that passed the parity/rate check'%len(d['sig']),fontsize=12,loc='left')
ax.text(0,c[0]+380,'real: 6 Mb/s frames\n+ L-SIG of 802.11n frames',ha='center',fontsize=8.5,color='#8a5a1a')
ax.text(4,c[4]+380,'real: control frames + beacons\n(network basic rate 24 Mb/s)',ha='center',fontsize=8.5,color='#8a5a1a')
ax.set_ylim(0,max(v)*1.25)
for s in ['top','right']: ax.spines[s].set_visible(False)
plt.tight_layout(); plt.savefig('fig02_signal_rates.png',dpi=130)
# fig05 snr/cfo
fig,(a,b)=plt.subplots(1,2,figsize=(11,4))
a.hist([f[2] for f in fr],bins=30,color='#3f9a5a',edgecolor='white'); a.set_xlabel('SNR (dB)'); a.set_ylabel('frames'); a.set_title('SNR of decoded frames',loc='left')
b.hist([f[3]/1e3 for f in fr],bins=30,color='#c9822b',edgecolor='white'); b.set_xlabel('CFO (kHz)'); b.set_title('Carrier offset of decoded frames',loc='left')
for q in (a,b):
    for s in ['top','right']: q.spines[s].set_visible(False)
fig.suptitle('Figure 5: live run, every decoded frame',x=0.01,ha='left',fontsize=12)
plt.tight_layout(); plt.savefig('fig05_snr_cfo.png',dpi=130)
s=[f[2] for f in fr]; cf=[f[3] for f in fr]
print('live',len(fr),len(d['sig']),len(d['dm']),d['ov'],base, st.median(s),min(s),max(s),st.median(cf),min(cf),max(cf), pairs(R+'W8_live.pcap'))
import sys,glob,os,collections,statistics as st
from week8_analysis import parse
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt, numpy as np
plt.rcParams['font.family']='DejaVu Sans'
R='pluto/runs/'
names=['W8_base1','W8_gm20','W8_gm40','W8_gm60','W8_base2','W8_t40','W8_t50','W8_t65','W8_t75','W8_base3','W8_n32','W8_n64','W8_n96','W8_base4','W8_mp10','W8_mp40','W8_eq1','W8_eq2','W8_eq3','W8_base5','W8b_base6','W8b_gm60','W8b_t40','W8b_gm30','W8b_gm50','W8b_base7','W8b_gm40','W8b_gm20','W8b_t45','W8b_base8']
res={}
for n in names:
    fn=R+n+'.log'
    if not os.path.exists(fn): continue
    d=parse(fn); fr=d['fr']; noise=st.median([sum(1 for s in d['sig'] if s[0]==e) for e in (1,3,5,6,7)])
    res[n]=dict(fcs=len(fr),sig=len(d['sig']),noise8=8*noise,ov=d['ov'],
      snr=st.median([f[2] for f in fr]) if fr else 0, beac=sum(1 for f in fr if f[0]=='Beacon'),
      e4=sum(1 for f in fr if f[4]==4), e0=sum(1 for f in fr if f[4]==0))
    r=res[n]; print('%-9s FCS %4d  SIG %5d  noise~%5d  O %4d  SNRmed %5.1f beacons %3d enc0 %3d enc4 %3d'%(n,r['fcs'],r['sig'],r['noise8'],r['ov'],r['snr'],r['beac'],r['e0'],r['e4']))
import json; json.dump(res,open('sweep.json','w'),indent=1)
import json,statistics as st
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt, numpy as np
plt.rcParams['font.family']='DejaVu Sans'
r=json.load(open('sweep.json'))
base=[k for k in r if 'base' in k]
bf=[r[k]['fcs'] for k in base]; bb=[r[k]['beac'] for k in base]; bn=[r[k]['noise8'] for k in base]
print('base fcs',sorted(bf),st.median(bf),'beac',sorted(bb),st.median(bb),'noise',st.median(bn))
def band(ax,vals,lab):
    ax.axhspan(min(vals),max(vals),color='#d9d9d9',alpha=.6,zorder=0); ax.axhline(st.median(vals),color='#777',ls='--',lw=1,zorder=0)
    ax.text(0.01,0.97,lab,transform=ax.transAxes,va='top',fontsize=8.5,color='#555')
fig,axs=plt.subplots(1,3,figsize=(16,4.8))
# gain
ax=axs[0]; g={20:['W8_gm20','W8b_gm20'],30:['W8b_gm30'],40:['W8_gm40','W8b_gm40'],50:['W8b_gm50'],60:['W8b_gm60']}
band(ax,bf,'grey band = %d runs with AGC (slow_attack)\nmin–max, dashed = median'%len(base))
for G,ks in g.items():
    for k in ks: ax.plot(G,r[k]['fcs'],'o',color='#2a78b5',ms=8)
    ax.plot(G,np.mean([r[k]['fcs'] for k in ks]),'_',color='#2a78b5',ms=22,mew=2)
ax2=ax.twinx()
for G,ks in g.items():
    for k in ks: ax2.plot(G+1.2,r[k]['beac'],'s',color='#c9822b',ms=6)
ax2.set_ylabel('beacons decoded (orange squares)',color='#c9822b'); ax2.set_ylim(0,90)
ax.set_xlabel('manual Pluto gain (dB)'); ax.set_ylabel('frames with correct FCS per 45 s (blue)'); ax.set_xticks([20,30,40,50,60]); ax.set_ylim(0,700)
ax.set_title('a) RX gain',loc='left')
# threshold
ax=axs[1]; th={0.40:'W8b_t40',0.45:'W8b_t45',0.50:'W8_t50',0.65:'W8_t65',0.75:'W8_t75'}
xs=sorted(th); ax.plot(xs,[r[th[x]]['noise8'] for x in xs],'o-',color='#c0504d',label='false SIGNAL fields (noise)')
ax.plot(xs,[r[th[x]]['fcs'] for x in xs],'o-',color='#2a78b5',label='frames with correct FCS')
ax.errorbar([0.56],[st.median(bn)],yerr=[[st.median(bn)-min(bn)],[max(bn)-st.median(bn)]],fmt='D',color='#c0504d',capsize=4)
ax.errorbar([0.56],[st.median(bf)],yerr=[[st.median(bf)-min(bf)],[max(bf)-st.median(bf)]],fmt='D',color='#2a78b5',capsize=4)
ax.text(0.565,st.median(bn)+250,'0.56 = our setting\n(diamonds: median and\nrange of the base runs)',fontsize=8.5,color='#555')
ax.set_xlabel('threshold on c[n]'); ax.set_ylabel('count per 45 s'); ax.legend(frameon=False,fontsize=9); ax.set_title('b) detection threshold',loc='left')
# others
ax=axs[2]; ks=[('N_win 32','W8_n32'),('N_win 64','W8_n64'),('N_win 96','W8_n96'),('plateau 10','W8_mp10'),('plateau 40','W8_mp40'),('LMS','W8_eq1'),('COMB','W8_eq2'),('STA','W8_eq3')]
band(ax,bf,'grey band = base runs\n(N_win 48, plateau 2, LS)')
ax.bar(range(len(ks)),[r[k]['fcs'] for _,k in ks],color='#3f9a5a',width=0.6)
ax.set_xticks(range(len(ks))); ax.set_xticklabels([a for a,_ in ks],rotation=30,fontsize=9); ax.set_ylabel('frames with correct FCS per 45 s'); ax.set_ylim(0,700)
ax.set_title('c) N_win, min. plateau, equalizer',loc='left')
for a in axs:
    a.spines['top'].set_visible(False)
axs[2].spines['right'].set_visible(False); axs[1].spines['right'].set_visible(False)
fig.suptitle('Figure 4: parameter sweeps on the live network (45 s per run; the traffic itself changes from run to run)',x=0.01,ha='left',fontsize=12.5)
plt.tight_layout(); plt.savefig('fig04_sweeps.png',dpi=130)
# funnel
import sys; from week8_analysis import parse
d=parse('pluto/runs/W8_live.log')
c=[sum(1 for s in d['sig'] if s[0]==e) for e in range(8)]; nz=st.median([c[e] for e in (1,2,3,5,6,7)])
S=len(d['sig']); real=S-8*nz; F=len(d['fr'])
fig,ax=plt.subplots(figsize=(11,3.6))
vals=[S,real,F]; labs=['SIGNAL field valid\n(rate + parity ok)','… of which real frames\n(estimate: minus noise level ×8)','correct FCS\n(→ Wireshark)']
cols=['#9db4c8','#c9822b','#3f9a5a']
for i,(v,l) in enumerate(zip(vals,labs)):
    ax.barh(i,v,color=cols[i],height=0.6); ax.text(v+150,i,'%d'%v+('' if i==0 else '  (%.0f %% of the line above)'%(100*v/vals[i-1])),va='center',fontsize=10.5)
ax.set_yticks(range(3)); ax.set_yticklabels(labs); ax.invert_yaxis(); ax.set_xlim(0,S*1.35)
for s in ['top','right']: ax.spines[s].set_visible(False)
ax.set_xlabel('count in the 200 s live run')
ax.set_title('Figure 3: from SIGNAL field to decoded frame',loc='left',fontsize=12)
plt.tight_layout(); plt.savefig('fig03_funnel.png',dpi=130); print(S,real,F,nz)
import matplotlib; matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
plt.rcParams['font.family']='DejaVu Sans'
fig,ax=plt.subplots(figsize=(18,7.6)); ax.set_xlim(0,18); ax.set_ylim(0.9,7.2); ax.axis('off')
C=['#2a78b5','#3f9a5a','#c9822b','#8a55b0','#c0504d','#555555']
steps=[("1  Demodulate","48 points → 192 soft bits","Each point is replaced by 4 numbers\n(16-QAM): how sure we are that\neach bit is 0 or 1. Sign = bit,\nsize = confidence."),
("2  De-interleave","192 → 192 (re-ordered)","The TX shuffled the 192 coded bits\nof ONE symbol over the subcarriers.\nThe RX puts them back. That is why\nall 48 points of a symbol are\ndemodulated together."),
("3  Viterbi decode","2 symbols: 384 → 192 bits","Convolutional code, rate 1/2\n(K = 7). Viterbi finds the most\nlikely bit sequence; 3/4 and 2/3\nrates first re-insert the\npunctured (removed) bits."),
("4  Descramble","192 bits → 192 bits","The TX XOR-ed the data with a\n7-bit LFSR sequence (x⁷+x⁴+1).\nThe first 7 SERVICE bits are\nalways 0, so the RX reads the\nLFSR start state from them."),
("5  Remove SERVICE,\n    tail, pad","192 → 112 bits = 14 B","16 SERVICE bits, 6 tail bits\nand 58 pad bits are dropped.\nThe 14 bytes are the MAC frame\n(here a CTS)."),
("6  Check FCS","CRC-32 over 10 B","The last 4 bytes are a CRC-32.\nIf it matches, the frame is\ncorrect → Wireshark/statistics.\nIf not, it is dropped.")]
w=2.75; x0=0.15
import textwrap
steps=[(a,b,'\n'.join(textwrap.fill(p,27) for p in c.replace('\n',' ').split('  '))) for a,b,c in steps]
for i,(t,n,d) in enumerate(steps):
    x=x0+i*(w+0.18)
    ax.add_patch(FancyBboxPatch((x,4.3),w,1.6,boxstyle='round,pad=0.04',fc=C[i],ec='none'))
    ax.text(x+w/2,5.45,t,ha='center',va='center',color='white',fontsize=11.5,weight='bold')
    ax.text(x+w/2,4.7,n,ha='center',va='center',color='white',fontsize=9.6)
    ax.add_patch(FancyBboxPatch((x,2.05),w,1.95,boxstyle='round,pad=0.04',fc='#f4f4f4',ec=C[i],lw=1.5))
    ax.text(x+0.12,3.85,d,ha='left',va='top',fontsize=9.3,color='#222')
    if i<5: ax.annotate('',xy=(x+w+0.17,5.1),xytext=(x+w-0.01,5.1),arrowprops=dict(arrowstyle='-|>',color='#333',lw=1.6))
ax.text(9,6.75,"Inside OFDM Decode MAC (Section 2.8): one real frame from our capture",ha='center',fontsize=15,weight='bold')
ax.text(9,6.35,"SIGNAL said: encoding 4 = 16-QAM, rate 1/2 (24 Mb/s), length 14 bytes  →  16 + 14·8 + 6 = 134 bits → 2 OFDM symbols of 96 data bits (192 coded bits = 48 × 4)",ha='center',fontsize=10.5,color='#333')
ax.text(0.15,1.5,"Input: frame_equalizer gives 48 equalized points per OFDM symbol (pilots and empty subcarriers already removed).  Output: a GNU Radio message with the MAC frame (→ pcap / Wireshark).",fontsize=10,color='#333')
ax.text(0.15,1.1,"Log line for this frame:  decode_mac :info: encoding: 4 - length: 14 - symbols: 2   →   W8FRAME CTS 10 B  (10 B = 14 B without the 4-byte FCS)",fontsize=10,family='DejaVu Sans Mono',color='#1a4d80')
plt.savefig('fig06_decode_chain.png',dpi=130,bbox_inches='tight'); print('ok')
