#include "cpu/pred/filtered_gshare.hh"
#include "base/intmath.hh"
#include "base/bitfield.hh"
#include <cstdio>
#include <random>
#include <vector>
#include <functional>
using namespace gem5; using namespace gem5::branch_prediction;
// Reference: the ported GshareBP logic (patch 0001), re-typed.
struct RefGshare { unsigned size, hb, hist=0; std::vector<SatCounter8> c; unsigned sh=1;
 RefGshare(unsigned s, unsigned h):size(s),hb(h?h:ceilLog2(s)),c(s,SatCounter8(2)){}
 unsigned idx(Addr pc, unsigned h){unsigned ib=ceilLog2(size),f=0; for(unsigned x=h;x;x>>=ib) f^=x&(size-1); return ((pc>>sh)^f)&(size-1);}
 bool step(Addr pc, bool taken){ unsigned i=idx(pc,hist); bool p=c[i]>1; taken?c[i]++:c[i]--; hist=((hist<<1)|taken)&mask(hb); return p!=taken; } };
struct Br{Addr pc; bool taken;};
long runFG(FilteredGshareBPParams p, const std::vector<Br>&tr, double*filt=nullptr){
 FilteredGshareBP bp(p); long miss=0, f=0; StaticInstPtr si=nullptr;
 for(auto&b:tr){ void*h=nullptr; bool pred=bp.lookup(0,b.pc,h).taken;
   if(((FilteredGshareBP*)&bp, true)) {}
   bp.updateHistories(0,b.pc,false,pred,0,si,h);
   if(pred!=b.taken){ miss++; bp.update(0,b.pc,b.taken,h,true,si,0);} 
   bp.update(0,b.pc,b.taken,h,false,si,0); }
 return miss; }
long runRef(unsigned s, unsigned hb, const std::vector<Br>&tr){ RefGshare g(s,hb); long m=0; for(auto&b:tr) m+=g.step(b.pc,b.taken); return m; }
// Workload: per iteration NB biased branches (each 99% one way, own PC), then
// two random branches b1,b2 and b3 = b1^b2 (correlated).
std::vector<Br> mix(int iters,int nb,double bias,unsigned seed){ std::mt19937 r(seed); std::uniform_real_distribution<> u; std::vector<Br> t;
 for(int i=0;i<iters;i++){ for(int k=0;k<nb;k++){ bool dir=k&1; t.push_back({0x10000+uint64_t(k)*0x46, u(r)<bias?dir:!dir}); }
  bool b1=u(r)<.5,b2=u(r)<.5; t.push_back({0x9000,b1}); t.push_back({0x9010,b2}); t.push_back({0x9020,bool(b1^b2)}); t.push_back({0x9030,i%64!=63}); }
 return t; }
std::vector<Br> loopexit(int iters,int P){ std::vector<Br> t; for(int i=0;i<iters;i++){ t.push_back({0x200,(i%P)!=P-1}); t.push_back({0x220,true}); } return t; }
FilteredGshareBPParams P(unsigned g,unsigned f,unsigned h=0,unsigned c=3,bool inh=true){FilteredGshareBPParams p; p.global_predictor_size=g;p.filter_size=f;p.global_history_bits=h;p.filter_conf_bits=c;p.filtered_in_history=inh;return p;}
int main(){
 // 1. filter_size=0 must equal the ported gshare exactly (in-order, no wrong path).
 int bad=0; for(unsigned s:{256u,2048u}) for(unsigned h:{0u,4u,16u}) for(auto tr:{mix(20000,12,.99,1),loopexit(50000,8),mix(20000,3,.9,2)}){
   long a=runFG(P(s,0,h),tr), b=runRef(s,h,tr); if(a!=b){bad++; printf("MISMATCH s=%u h=%u fg=%ld ref=%ld\n",s,h,a,b);} }
 printf("check1 filter=0 == ref gshare: %s\n", bad?"FAIL":"ok");
 // 2. Biased-only trace: filter must take over and match bimodal-like accuracy.
 auto tb=mix(20000,40,.99,3);
 printf("\n%-34s %8s\n","config (trace: 40 biased + XOR triple)","misses");
 for(unsigned N:{256u,1024u,4096u}){
  long g=runRef(N,0,tb), fg=runFG(P(N/2,N/4),tb), fgnh=runFG(P(N/2,N/4,0,3,false),tb), fgsamehist=runFG(P(N/2,N/4,ceilLog2(N)),tb);
  printf("budget %5u ctrs: gshare %u=%ld | fg %u+%u=%ld | fg same-hist=%ld | fg biased-out-of-hist=%ld\n",N,N,g,N/2,N/4,fg,fgsamehist,fgnh); }
 // 3. Loop-exit P=8 (needs ~2P history bits in this 2-branch loop): fg should not break it.
 auto tl=loopexit(100000,8);
 printf("\nloopexit P=8, 2048 budget: gshare=%ld fg=%ld fg-no-hist=%ld (per 100000 iters; 12500 exits)\n", runRef(2048,0,tl), runFG(P(1024,512),tl), runFG(P(1024,512,0,3,false),tl));
 // 4. Random-only: nothing should help.
 std::mt19937 r(5); std::vector<Br> tr; for(int i=0;i<200000;i++) tr.push_back({0x500,bool(r()&1)});
 printf("random: gshare=%ld fg=%ld (expect ~100000)\n", runRef(2048,0,tr), runFG(P(1024,512),tr));
}
