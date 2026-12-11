# RTL to GDS for the predictor (ASAP7, Cadence Genus + Innovus)

This flow builds the two-port predictor block (`rtl/synth/fgshare_fixed.sv` around
`rtl/fgshare_core.sv`) for the same 9 configurations as the CVA6 sweep. For each one it
reports area, timing (Fmax) and power, and writes a GDS. It covers the predictor only, not
the whole CVA6 core, which would need SRAM macros that ASAP7 doesn't provide.

Two flows:
- **Yosys + ASAP7 (run; results below).** `yosys_asap7.sh` maps the 9 configurations onto the
  ASAP7 RVT cells with Yosys and ABC, and `sta.py` times the mapped netlists with the .lib delay
  tables.
- **Cadence Genus + Innovus (`run_pd.sh`).** Synthesis, place and route and GDS for the same
  configurations. Run with Genus 25.13 and Innovus 25.13 for all 9 (results below); it was
  written against stub tools first, and the fixes the real tools needed are listed under
  "Things to know".

## Setup on the server (once, csh)

```csh
mkdir -p ~/pdk && cd ~/pdk
git clone https://github.com/The-OpenROAD-Project/asap7sc7p5t_28.git
echo 'setenv ASAP7_ROOT ~/pdk/asap7sc7p5t_28' >> ~/.cshrc
source ~/.cshrc
ls $ASAP7_ROOT/LIB/NLDM | head ; ls $ASAP7_ROOT/LEF/scaled ; ls $ASAP7_ROOT/techlef_misc ; ls $ASAP7_ROOT/qrc ; ls $ASAP7_ROOT/GDS
```

The cell library repository has everything this flow reads: timing (.lib), LEF, tech LEF,
Quantus tech file and cell GDS. The base PDK (`asap7_pdk_r1p7`) is only needed for
DRC/LVS decks, which this flow doesn't run. The current release ships the .lib files only as
`.7z` archives: unpack the ones for your corner first, for example
`cd $ASAP7_ROOT/LIB/NLDM && foreach f (*_RVT_TT_*.lib.7z) ; 7za x $f ; end`.
Without `7za`, use py7zr: `python3 -m pip install --user py7zr`, then
`python3 -m py7zr x <file> .` for each archive. On Python 3.6, upgrade pip first
(`python3 -m pip install --user --upgrade "pip<22"`). The RVT TT set is 7 libraries (ADDED,
AO, INVBUF, OA, SEQ, SIMPLE, TBUF); the glob picks up all of them. The 4x physical set used
is `LEF/scaled/*_R_4x_*.lef`, `techlef_misc/asap7_tech_4x_*.lef` and
`qrc/qrcTechFile_typ03_scaled4xV06`. Check that a Cadence license server answers
(`lmstat`, or `CDS_LIC_FILE`) before the first run: an old license setting fails only at
tool start.

## Run

```csh
cd <repo>/src/cva6/pd
./run_pd.sh syn            # synthesis of all 9 configurations: run this first
./run_pd.sh syn g1024      # or one configuration
./run_pd.sh                # synthesis + place & route + GDS for all 9
setenv PERIOD_PS 400 ; ./run_pd.sh   # another clock target (default 500 ps = 2 GHz)
```

`run_pd.sh` is a bash script; run it from csh as shown (or `bash run_pd.sh ...`). Genus
takes about 7 minutes for g1024. Run the full flow inside `tmux` or `screen`. Other settings:

| Variable | Default | Meaning |
|---|---|---|
| `PERIOD_PS` | 500 | clock period in ps |
| `CORNER` | TT | library corner: TT, SS or FF |
| `VT` | RVT | threshold-voltage flavour: RVT, LVT or SLVT |
| `UTIL` | 0.60 | floorplan placement density |
| `CPUS` | 8 | Innovus threads |

Each configuration writes:
- `build/<cfg>/genus.log` and `innovus.log`
- `build/<cfg>/syn/`: netlist, area, gates, timing, power and QoR reports
- `build/<cfg>/pnr/`: timing (setup/hold), summary, power, DRC, DEF and GDS

`collect.py` summarizes them into `build/pd_summary.csv`.

## Configurations

| Name | Counters | Filter | History | Notes |
|---|---|---|---|---|
| g256 / g1024 / g4096 | 256 / 1K / 4K | — | 8 / 10 / 12 | gshare |
| fg256 / fg1024 / fg4096 | half | a quarter as many entries, 3-bit confidence | same | fgshare, same storage |
| fgnh256 / fgnh1024 / fgnh4096 | half | same | same | filtered branches kept out of the history |

All are two-port (`NPRED=2`), as in CVA6.

## Yosys + ASAP7 results (no Cadence)

```sh
export ASAP7_ROOT=~/pdk/asap7sc7p5t_28        # LIB/NLDM/*_RVT_TT_*.lib unpacked from .7z
./yosys_asap7.sh                              # 9 configurations, 2-6 min each
python3 yosys_summary.py                      # table + results/processed/asap7_yosys.csv
```

Yosys 0.71 (YoWASP) + ABC, ASAP7 RVT, TT corner, delay target 500 ps. Area is cell area
from the .lib (real µm², no placement utilization). Timing from `sta.py`: NLDM delay and
slew tables with fanout loads, ideal BUFx4f trees on high-fanout nets, **no wires**, so the
paths are optimistic and serve to compare configurations. "Predict" is `pred_pc` →
`pred_taken` (the path CVA6 uses in the fetch cycle); "worst" is the longest of the four
path classes, and GHz = 1 / worst.

| Config | Bits | Cells | Flip-flops | Area (µm²) | vs gshare | Predict (ps) | Reg→reg (ps) | Worst (ps) | GHz |
|---|---|---|---|---|---|---|---|---|---|
| g256 | 520 | 3,268 | 520 | 351.5 | — | 435 | 585 | 585 | 1.71 |
| fg256 | 520 | 3,150 | 520 | 368.4 | +4.8 % | 461 | 587 | 587 | 1.70 |
| fgnh256 | 520 | 3,179 | 520 | 370.6 | +5.4 % | 704 | 756 | 756 | 1.32 |
| g1024 | 2,058 | 11,795 | 2,058 | 1,375.3 | — | 576 | 703 | 741 | 1.35 |
| fg1024 | 2,058 | 12,624 | 2,058 | 1,378.7 | +0.3 % | 554 | 682 | 700 | 1.43 |
| fgnh1024 | 2,058 | 12,625 | 2,058 | 1,383.6 | +0.6 % | 941 | 870 | 984 | 1.02 |
| g4096 | 8,204 | 48,649 | 8,204 | 5,531.1 | — | 623 | 758 | 865 | 1.16 |
| fg4096 | 8,204 | 49,226 | 8,204 | 5,516.6 | −0.3 % | 741 | 761 | 838 | 1.19 |
| fgnh4096 | 8,204 | 48,961 | 8,204 | 5,517.7 | −0.2 % | 1,110 | 1,027 | 1,149 | 0.87 |

- **Check:** the flip-flop count equals the storage budget exactly in every configuration.
- **Area:** at equal storage the filter costs −0.3 % to +4.8 % (the larger share at 256, where
  its fixed logic weighs more). Flip-flops are 41–44 % of the area.
- **Timing:** fgshare's worst path is within 6 % of gshare's (faster at 1K and 4K); its
  predict path ranges from 4 % shorter to 19 % longer (4K). nh is 29–33 % slower overall and
  its predict path is 62–78 % longer: the second port's history depends on the first port's
  filter lookup (the logic-depth result in `../README.md`, now in ps).
- **Not included:** wires, clock tree, placement; the Cadence flow adds them.

## Against CVA6's own BHT (no Cadence)

The table above is the bare predictor. In CVA6 it also needs the in-flight branch queue of
`../rtl/fgshare_bp.sv` (32 entries, 64-bit PC + index/history metadata each) to train at
resolve, while CVA6's own BHT (`core/frontend/bht.sv`, 128 × 2-bit, 2 ports) needs nothing
else. `synth_cva6_bp.sh` synthesizes both the same way: the BHT exactly as CVA6 builds it
(`cva6_wrap/bht_top.sv`), and `fgshare_bp` + core at the 9 sizes (`cva6_wrap/fgbp_top.sv`;
the plusarg configuration registers become constants). CVA6's packages and type parameters
are beyond Yosys's SystemVerilog, so [sv2v](https://github.com/zachjs/sv2v) (v0.0.13, one
prebuilt binary) converts them first.

```sh
export ASAP7_ROOT=~/pdk/asap7sc7p5t_28 CVA6_BP=~/cva6-bp SV2V=~/tools/bin/sv2v
./synth_cva6_bp.sh                            # bht + 9 bp_* configurations, 1-5 min each
python3 yosys_summary.py                      # also writes results/processed/asap7_cva6_bp.csv
STA_TRACE=1 python3 sta.py build/yosys/bp_g1024/netlist.json $ASAP7_ROOT/LIB/NLDM/*_RVT_TT_*.lib
```

| Design | FFs | Cells | Area (µm²) | × BHT | Queue (µm²) | Predict (ps) | Worst (ps) |
|---|---|---|---|---|---|---|---|
| CVA6 BHT | 384 | 3,911 | 437.5 | 1.0 | — | 642 | 1,129 |
| bp_g256 | 3,168 | 20,203 | 2,284.1 | 5.2 | 1,933 | 389 | 1,706 |
| bp_fg256 | 3,328 | 20,413 | 2,318.7 | 5.3 | 1,950 | 419 | 1,666 |
| bp_fgnh256 | 3,360 | 20,082 | 2,326.8 | 5.3 | 1,956 | 697 | 1,646 |
| bp_g1024 | 4,836 | 27,160 | 3,363.6 | 7.7 | 1,988 | 495 | 1,642 |
| bp_fg1024 | 5,060 | 29,535 | 3,519.6 | 8.0 | 2,141 | 506 | 1,773 |
| bp_fgnh1024 | 5,092 | 30,340 | 3,556.8 | 8.1 | 2,173 | 914 | 1,906 |
| bp_g4096 | 11,112 | 61,471 | 7,794.4 | 17.8 | 2,263 | 568 | 1,792 |
| bp_fg4096 | 11,400 | 65,010 | 7,991.9 | 18.3 | 2,475 | 666 | 1,709 |
| bp_fgnh4096 | 11,432 | 65,534 | 7,955.3 | 18.2 | 2,438 | 1,116 | 1,819 |

"Queue" = area over the bare core of the same name (queue, its control, CVA6 glue).

- **The queue dominates at small sizes:** 85 % of the area at 256 counters, 29 % at 4K;
  2,650–3,230 extra flip-flops, 2,048 of them the queued PCs.
- **Predict paths** of g/fg (389–666 ps) are in the BHT's range (642 ps); nh's are longer.
- **Worst paths are training paths** (`STA_TRACE=1`): queue head read (32:1 mux of 64-bit
  PCs) → 64-bit compare with the resolved PC → counter update, in one cycle; the BHT's worst
  is its update too. Pipelining the update and storing a short PC tag would shorten both the
  path and the queue (not tried).
- **Check:** in the converted BHT exactly the PC index bits drive logic (6 bits of `vpc`, 7 of
  the update PC); the queued designs use all 64 PC bits (the compare) and none of the target.

## Cadence results (Genus + Innovus 25.13, ASAP7 RVT TT, 500 ps)

All 9 configurations synthesized, placed, clock-tree synthesized, routed (M2–M6) and written
to GDS; 4x-scaled LEF/Quantus, areas divided by 16. `python3 collect.py` →
`build/pd_summary.csv` (copied to `results/processed/asap7_innovus.csv`); reports and logs in
`results/raw_pd_20261210.tar.xz`.

| Config | Genus area (µm²) | Genus slack | Cell area after route (µm²) | Predict path (ps) | reg2reg slack (ps) | Hold slack (ps) | Max clock (GHz) | Power (mW) | DRC |
|---|---|---|---|---|---|---|---|---|---|
| g256 | 297.8 | 0 | 339.1 | 328 | +44 | +70 | 1.67 | 1.66 | 620 |
| fg256 | 318.4 | 0 | 349.5 | 292 | +66 | +74 | 1.89 | 1.65 | 659 |
| fgnh256 | 332.0 | 0 | 376.5 | 331 | +52 | +69 | 1.66 | 1.69 | 691 |
| g1024 | 1,200.0 | 0 | 1,425.0 | 408 | +47 | +74 | 1.35 | 7.07 | 4,604 |
| fg1024 | 1,208.4 | 0 | 1,403.9 | 387 | +27 | +81 | 1.42 | 6.57 | 4,437 |
| fgnh1024 | 1,296.0 | −122 | 1,668.1 | 599 | +43 | +48 | 0.92 | 8.28 | 5,086 |
| g4096 | 5,878.2 | −23 | 7,147.2 | 552 | +17 | +96 | 1.00 | 27.02 | 30,133 |
| fg4096 | 5,407.6 | −4 | 6,482.3 | 526 | +6 | +87 | 1.05 | 25.18 | 27,613 |
| fgnh4096 | 5,500.1 | −40 | 6,649.2 | 558 | +49 | +109 | 0.99 | 26.22 | 28,788 |

- **Only the predict path fails.** The worst setup path of every layout is input to output
  (`pred_valid`/`pred_pc` → `pred_taken`/`pred_meta`), which the constraints give 275 ps
  (55 % of the cycle). Predict path = 275 ps − its slack; max clock = the clock at which it
  fits in 55 %. All register-to-register paths and all hold checks meet 500 ps.
- **fgshare vs gshare:** predict path 5–11 % shorter, area −9.3 % to +3.1 %, power −7 % to
  −0.5 %. **nh** has a 47 % longer predict path (about 32 % lower
  max clock) and is 17 % larger at 1K, within about 1 % in delay at 256 and 4K.
- **Power:** vectorless (default activity 0.2), 2 GHz, 0.7 V, clock tree included; internal
  52–57 %, switching 43–48 %, leakage ~0.02 %.
- **DRC:** 95–98 % are VIAENCLOSURE on V3/V5; the rest are end-of-line and other spacing
  violations, mostly on M2, plus a few via-in-pin and, at 4K, one short and one cut-spacing; `verifyConnectivity` finds
  only power-rail stubs, no open signal nets. Not tape-out clean.
- **Area check:** Innovus cell area is 1.10–1.29x the Genus area (buffers, timing repair, clock
  tree), which confirms the 16x scale correction; density after route 66–77 %.

![g1024 and fg1024 layouts](../../../figures/asap7_layout_1024.png)

## Things to know

- **Fixes the real tools needed** (first run, Genus/Innovus 25.13): Genus names the
  elaborated top `fgshare_fixed_NPRED2_G_LOG10_...`, so `genus.tcl` renames it to
  `fgshare_fixed` (which `innovus.tcl` and `collect.py` expect); the tools don't overwrite an
  existing log (they write `genus.log1`, ...), so `run_pd.sh` removes old logs before each
  run; `collect.py` reads Genus 25.1's `report_area` row (suffixed name plus a Module
  column). The Innovus regexes in `collect.py` and the 16x area scaling were checked
  against the reports of the first full run. Innovus prints Tcl `puts` only to stdout,
  so `run_pd.sh` checks `build/<cfg>/innovus.stdout` for PD-DONE.
- **Innovus 25.1 changes to `innovus.tcl`** (after the first run, commit 12ab6b3): clock
  tree synthesis uses `clock_opt_design` instead of `ccopt_design`; routing is limited to
  M2–M6 (`setDesignMode -topRoutingLayer M6 -bottomRoutingLayer M2`); `add_tracks
  -honor_pitch` creates the routing tracks at the LEF pitch; NanoRoute runs with
  `-routeWithViaInPin true` and litho minimization on every layer; and `verify_drc` runs
  with `-limit 100000` so the reported violation counts are not capped.

- **Constraints** (`constraints.sdc`): the predict path is combinational, as in CVA6's
  fetch stage. The I/O delays and clock uncertainty leave it 55 % of the cycle. Training and history updates are
  register to register.
- **Scale:** Innovus uses ASAP7's 4x-scaled LEF and Quantus files when they are all present
  (as is usual for ASAP7 with Innovus). Innovus areas are then 16x too large, and
  `collect.py` divides them back. Check this once against the Genus area, which comes from
  the .lib and is not scaled.
- **Tables are flip-flops:** there are no SRAM macros in ASAP7, so area is dominated by the
  table registers, as in the Yosys results in `../README.md`. The comparison between
  configurations is fair because they all have the same storage.
- **Power grid:** follow-pin rails only. That is enough for an area/timing comparison, not
  for signoff. DRC is Innovus's own `verify_drc`; there is no Calibre run.
- **If something fails:** the script prints the first errors and the log path. Lines starting
  with `PD-ERROR` come from `config_asap7.tcl` and name the file pattern it couldn't find.
