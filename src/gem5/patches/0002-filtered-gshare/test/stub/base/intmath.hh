#pragma once
namespace gem5 { inline bool isPowerOf2(unsigned long n){return n && !(n&(n-1));}
inline int ceilLog2(unsigned long n){int l=0; while((1UL<<l)<n) l++; return l;} }
