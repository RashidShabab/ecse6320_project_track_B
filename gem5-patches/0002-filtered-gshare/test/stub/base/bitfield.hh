#pragma once
#include <cstdint>
namespace gem5 { inline uint64_t mask(unsigned n){ return n>=64?~0ULL:((1ULL<<n)-1);} }
