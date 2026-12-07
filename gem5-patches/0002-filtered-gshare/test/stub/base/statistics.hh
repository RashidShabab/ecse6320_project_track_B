#pragma once
#include <string>
namespace gem5 { namespace statistics {
struct Group { Group(){} Group(Group*, const char*){} };
struct Scalar { double v=0; Scalar(Group*, const char*, int, const char*){} Scalar& operator++(){v++;return *this;} };
namespace units { struct Count { static int get(){return 0;} }; }
}}
#define ADD_STAT(n, ...) n(this, #n, __VA_ARGS__)
