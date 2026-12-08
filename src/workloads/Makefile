# Builds the RISC-V (rv64gc, static) workloads.
#
#   build/<name>          - native/QEMU version; takes arguments on the command line
#   build/<variant>.gem5  - gem5 version: m5op ROI markers on, arguments baked in at
#                           compile time (gem5 v26 SE mode corrupts argv, see bench.h)
#
# Each VARIANT is  <variant>:<source>:<args>  (args use '_' for spaces).
# `make check` runs every variant natively under QEMU and writes the expected
# checksums to build/expected.txt; analysis/parse_stats.py compares gem5 output to it.
#
# CROSS defaults to the Bootlin glibc toolchain already in $HOME.

CROSS  ?= $(HOME)/riscv64-lp64d--glibc--stable-2026.08-1/bin/riscv64-linux-
CC     := $(CROSS)gcc
CFLAGS ?= -O2 -march=rv64gc -mabi=lp64d -static -Wall -Wextra
QEMU   ?= qemu-riscv64
OUT    := build

SOURCES  := data_branch correlated pattern interp ptrchase sort bfs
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

NATIVE := $(addprefix $(OUT)/,$(SOURCES))
GEM5   := $(foreach v,$(VARIANTS),$(OUT)/$(call vname,$(v)).gem5)

all: $(NATIVE) $(GEM5)

$(OUT)/%: %.c bench.h | $(OUT)
	$(CC) $(CFLAGS) -o $@ $<

define GEM5_RULE
$(OUT)/$(call vname,$(1)).gem5: $(call vsrc,$(1)).c bench.h Makefile | $(OUT)
	$$(CC) $$(CFLAGS) -DGEM5 '-DBENCH_ARGS="$(call vargs,$(1))"' -o $$@ $$<
endef
$(foreach v,$(VARIANTS),$(eval $(call GEM5_RULE,$(v))))

# Expected output of every variant, from the native build under QEMU.
check: $(NATIVE)
	@rm -f $(OUT)/expected.txt
	@$(foreach v,$(VARIANTS),printf '%s ' $(call vname,$(v)) >> $(OUT)/expected.txt; \
	    $(QEMU) $(OUT)/$(call vsrc,$(v)) $(call vargs,$(v)) | tail -n 1 >> $(OUT)/expected.txt;)
	@cat $(OUT)/expected.txt

$(OUT):
	mkdir -p $@

clean:
	rm -rf $(OUT)

.PHONY: all check clean
