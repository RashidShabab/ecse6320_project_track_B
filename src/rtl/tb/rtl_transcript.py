# Bit-level Python transcription of src/filtered_gshare.sv (same equations, same meta
# layout), driven like tb_filtered_gshare.sv incl. wrong-path injection. Used to check the
# RTL algorithm against the C++ vectors where no HDL simulator was available:
#   python3 tb/rtl_transcript.py G F H C INH vectors.txt [max_wrong_path]
# Not a substitute for run_sim.sh: it cannot catch Verilog-semantics bugs.
import sys, random
def clog2(n): return (n-1).bit_length()
class RTL:
    def __init__(s,G,F,H,C,I,PC_SHIFT=1):
        s.G,s.F,s.H,s.C,s.I,s.SH=G,F,H,C,I,PC_SHIFT
        s.IDX=clog2(G); s.FIDX=clog2(F) if F>1 else 1; s.USE=F>0; s.FE=F if F>0 else 1
        s.FMASK=s.FE-1; s.CTR_MAX=3; s.CONF_MAX=(1<<C)-1
        s.ghr=0; s.gctr=[0]*G; s.fdir=[0]*s.FE; s.fconf=[0]*s.FE
        s.M_GIDX=H; s.M_FIDX=H+s.IDX; s.M_PRED=s.M_FIDX+s.FIDX; s.M_FILT=s.M_PRED+1; s.M_UNC=s.M_FILT+1
    def fold(s,h):
        f=0
        for i in range(s.H): f ^= ((h>>i)&1) << (i % s.IDX)
        return f
    def shift_in(s,h,t): return ((h<<1)|t) & ((1<<s.H)-1)
    def bits(s,v,lo,w): return (v>>lo)&((1<<w)-1)
    def predict_comb(s,pc,unc):
        gidx=s.bits(pc,s.SH,s.IDX)^s.fold(s.ghr); fidx=s.bits(pc,s.SH,s.FIDX)&s.FMASK
        filt=int(s.USE and not unc and s.fconf[fidx]==s.CONF_MAX)
        pred=1 if unc else (s.fdir[fidx] if filt else (s.gctr[gidx]>>1)&1)
        meta=s.ghr | gidx<<s.M_GIDX | fidx<<s.M_FIDX | pred<<s.M_PRED | filt<<s.M_FILT | unc<<s.M_UNC
        enters=s.I or not filt
        return pred,meta,enters
    def clock(s, pv=0,pc=0,unc=0, fv=0,fmeta=0,ftk=0, uv=0,umeta=0,utk=0):
        # compute all next-state from current state (comb), then commit
        nghr=s.ghr
        if fv:
            fg=s.bits(fmeta,0,s.H); en=s.I or s.bits(fmeta,s.M_UNC,1) or not s.bits(fmeta,s.M_FILT,1)
            nghr=s.shift_in(fg,ftk) if en else fg
        elif pv:
            p,_,en=s.predict_comb(pc,unc)
            if en: nghr=s.shift_in(s.ghr,p)
        writes=[]
        if uv and not s.bits(umeta,s.M_UNC,1):
            gi=s.bits(umeta,s.M_GIDX,s.IDX); fi=s.bits(umeta,s.M_FIDX,s.FIDX)
            wrong=s.bits(umeta,s.M_PRED,1)!=utk; filt=s.bits(umeta,s.M_FILT,1)
            if (not filt) or wrong:
                c=s.gctr[gi]; writes.append(('g',gi, min(c+1,3) if utk else max(c-1,0)))
            if s.USE:
                cf=s.fconf[fi]; wc=(min(cf+1,s.CONF_MAX) if s.fdir[fi]==utk else 0)
                writes.append(('f',fi,(utk,wc)))
        s.ghr=nghr
        for kind,i,v in writes:
            if kind=='g': s.gctr[i]=v
            else: s.fdir[i],s.fconf[i]=v
def run(G,F,H,C,I,vecfile,wp=1):
    d=RTL(G,F,H,C,I); rng=random.Random(1); err=mis=0; n=0
    for line in open(vecfile):
        pc,unc,tk,exp=line.split(); pc=int(pc,16); unc=int(unc); tk=int(tk); exp=int(exp)
        p,meta,_=d.predict_comb(pc,unc)
        if p!=exp: err+=1
        d.clock(pv=1,pc=pc,unc=unc)
        if not unc and p!=tk:
            mis+=1
            for _ in range(rng.randint(0,wp)):
                d.clock(pv=1,pc=rng.getrandbits(64),unc=int(rng.random()<.25))
            d.clock(fv=1,fmeta=meta,ftk=tk)
        d.clock(uv=1,umeta=meta,utk=tk); n+=1
    return n,mis,err
if __name__=="__main__":
    G,F,H,C,I=map(int,sys.argv[1:6]); n,m,e=run(G,F,H,C,I,sys.argv[6],int(sys.argv[7]) if len(sys.argv)>7 else 1)
    print(f"{'PASS' if e==0 else 'FAIL'} branches={n} mispredicts={m} errors={e}")
