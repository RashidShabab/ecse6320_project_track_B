#include "cpu/pred/filtered_gshare.hh"
#include <cstdio>
#include <random>
#include <vector>
using namespace gem5; using namespace gem5::branch_prediction;
// Same trace with and without injected wrong-path branches (predicted, history
// updated, then squashed youngest-first). Committed misses must be identical.
long run(bool inh, bool wrongpath){ FilteredGshareBPParams p; p.global_predictor_size=256; p.filter_size=64; p.filtered_in_history=inh;
 FilteredGshareBP bp(p); std::mt19937 r(7), w(9); long miss=0; StaticInstPtr si=nullptr;
 for(int i=0;i<300000;i++){ Addr pc=0x1000+(r()%50)*6; bool t=(pc%12==0)?(r()%100<97):(r()&1);
  void*h=nullptr; bool pred=bp.lookup(0,pc,h).taken; bp.updateHistories(0,pc,false,pred,0,si,h);
  if(pred!=t){ miss++;
    if(wrongpath){ std::vector<void*> hs; int n=w()%6; for(int k=0;k<n;k++){ void*x=nullptr; Addr q=0x1000+(w()%50)*6; bool u=w()%4==0;
       if(u) bp.updateHistories(0,q,true,true,0,si,x); else { bool pp=bp.lookup(0,q,x).taken; bp.updateHistories(0,q,false,pp,0,si,x);} hs.push_back(x);} 
      for(int k=n-1;k>=0;k--) bp.squash(0,hs[k]); }
    bp.update(0,pc,t,h,true,si,0);} 
  if(i%5==4){ void*x=nullptr; bp.updateHistories(0,0x7000,true,true,0,si,x); bp.update(0,0x7000,true,x,false,si,0);} 
  bp.update(0,pc,t,h,false,si,0);} return miss; }
int main(){ for(bool inh:{true,false}){ long a=run(inh,false), b=run(inh,true); printf("filtered_in_history=%d: no-wrong-path %ld, with wrong-path %ld -> %s\n",inh,a,b,a==b?"ok":"FAIL"); } }
