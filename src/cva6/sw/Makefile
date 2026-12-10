# Bare-metal builds of the 13 workload variants for the CVA6 Verilator model.
#   make            -> build/<variant>.elf
# Same sources and variant arguments as src/workloads; -DCVA6 turns roi_begin/roi_end
# into CVA6 performance-counter reads (common/cva6_rt.c).
# CROSS: prefix of a bare-metal RISC-V GCC with newlib (here GCC 13.1, the toolchain CVA6
# installs under its tools/ folder); override with make CROSS=/path/to/riscv-none-elf-
CROSS  ?= riscv-none-elf-
CC     := $(CROSS)gcc
WL     := ../../workloads
CFLAGS := -O2 -march=rv64imafdc_zicsr_zifencei -mabi=lp64d -mcmodel=medany -static \
          -Wall -Wextra -Icommon -I$(WL) -DCVA6
LDFLAGS := -nostartfiles -T common/test.ld
OUT    := build

VARIANTS := \
    sorted:data_branch:0 \
    random:data_branch:1 \
    biased:data_branch:2 \
    correlated:correlated: \
    pattern4:pattern:4 \
    pattern8:pattern:8 \
    pattern16:pattern:16 \
    pattern32:pattern:32 \
    pattern64:pattern:64 \
    interp:interp: \
    sort:sort: \
    bfs:bfs: \
    ptrchase:ptrchase:

vname = $(word 1,$(subst :, ,$(1)))
vsrc  = $(word 2,$(subst :, ,$(1)))
vargs = $(subst _, ,$(word 3,$(subst :, ,$(1):)))

RT  := common/crt.S common/cva6_rt.c
ELF := $(foreach v,$(VARIANTS),$(OUT)/$(call vname,$(v)).elf)

all: $(ELF)

# `sorted` sorts its input with a counting sort instead of qsort (same array; qsort's
# setup took hours on the RTL model). Only this variant gets the flag, so the other
# binaries built from data_branch.c are unchanged.
EXTRA_sorted := -DSETUP_COUNTING_SORT

define ELF_RULE
$(OUT)/$(call vname,$(1)).elf: $(WL)/$(call vsrc,$(1)).c $(WL)/bench.h $(RT) common/test.ld Makefile | $(OUT)
	$$(CC) $$(CFLAGS) $$(EXTRA_$(call vname,$(1))) '-DBENCH_ARGS="$(call vargs,$(1))"' $$(LDFLAGS) -o $$@ $$< $(RT) -lc -lgcc
endef
$(foreach v,$(VARIANTS),$(eval $(call ELF_RULE,$(v))))

$(OUT):
	mkdir -p $@

clean:
	rm -rf build

.PHONY: all clean
