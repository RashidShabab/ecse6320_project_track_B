#pragma once
#include <cstdint>
namespace gem5 {
class SatCounter8 { uint8_t v, maxV, init;
public: explicit SatCounter8(unsigned bits, uint8_t i=0):v(i),maxV((1u<<bits)-1),init(i){}
 SatCounter8& operator++(){ if(v<maxV)++v; return *this;} SatCounter8 operator++(int){auto t=*this;++*this;return t;}
 SatCounter8& operator--(){ if(v>0)--v; return *this;} SatCounter8 operator--(int){auto t=*this;--*this;return t;}
 operator uint8_t() const {return v;} bool isSaturated() const {return v==maxV;} void reset(){v=init;} };
}
