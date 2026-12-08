#pragma once
#include <cstdio>
#include <cstdlib>
#define fatal(...) do{ std::fprintf(stderr, __VA_ARGS__); std::exit(1);}while(0)
