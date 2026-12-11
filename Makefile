# Top-level targets. gem5 itself is built in ~/gem5 (see README, "How to reproduce").
#
#   make              RISC-V workloads (QEMU and gem5 builds)  -> src/workloads/build/
#   make check        expected checksums from QEMU              -> src/workloads/build/expected.txt
#   make test         FilteredGshareBP unit tests (no gem5 build needed)
#   make rtl-sim      RTL vs. the gem5 C++ model in Icarus      -> src/rtl/build/sim_results.txt
#   make rtl-synth    Yosys synthesis                           -> src/rtl/build/synth_summary.csv
#   make env          system snapshot                           -> env/system_info_<time>.txt
#   make parse        results/raw/<exp>/ -> results/processed/<exp>.csv (every experiment run)
#   make plots        results/processed/*.csv -> figures/*.png
#   make report       report/Report.md -> report/Report.tex, report/Report.pdf (pandoc + pdflatex)

PYTHON ?= python3
EXPS   := compare filter hist size penalty

all:
	$(MAKE) -C src/workloads all

check:
	$(MAKE) -C src/workloads check

test:
	sh src/gem5/patches/0002-filtered-gshare/test/run_tests.sh

rtl-sim:
	src/rtl/run_sim.sh

rtl-synth:
	src/rtl/synth/run_synth.sh

env:
	sh scripts/env_capture.sh

parse:
	@set -e; for e in $(EXPS); do \
	    if [ -d results/raw/$$e ]; then $(PYTHON) analysis/parse_stats.py $$e; else echo "$$e: no raw results, skipped"; fi; done

plots:
	@set -e; cd analysis && for e in $(EXPS); do \
	    if [ -f ../results/processed/$$e.csv ]; then $(PYTHON) plot_$$e.py; else echo "$$e: no CSV, skipped"; fi; done
	cd analysis && $(PYTHON) plot_diagram.py

report:
	$(PYTHON) scripts/build_report.py

clean:
	$(MAKE) -C src/workloads clean
	rm -rf src/rtl/build

.PHONY: all check test rtl-sim rtl-synth env parse plots report clean
