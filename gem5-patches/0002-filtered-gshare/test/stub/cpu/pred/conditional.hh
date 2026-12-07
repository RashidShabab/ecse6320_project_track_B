#pragma once
#include <cstdint>
#include <cassert>
#include "base/statistics.hh"
namespace gem5 { using Addr=uint64_t; using ThreadID=int; struct StaticInst{}; using StaticInstPtr=StaticInst*;
namespace branch_prediction { struct Prediction { bool taken; };
struct ConditionalPredictorParams { unsigned numThreads=1; unsigned instShiftAmt=1; };
class ConditionalPredictor : public statistics::Group { public:
 ConditionalPredictor(const ConditionalPredictorParams&p):instShiftAmt(p.instShiftAmt){}
 virtual ~ConditionalPredictor(){}
 virtual Prediction lookup(ThreadID, Addr, void*&)=0;
 virtual void branchPlaceholder(ThreadID, Addr, bool, void*&)=0;
 virtual void updateHistories(ThreadID, Addr, bool, bool, Addr, const StaticInstPtr&, void*&)=0;
 virtual void squash(ThreadID, void*&)=0;
 virtual void update(ThreadID, Addr, bool, void*&, bool, const StaticInstPtr&, Addr)=0;
 protected: unsigned instShiftAmt; Prediction predictWithDefaultLatency(bool t){return {t};} };
}}
