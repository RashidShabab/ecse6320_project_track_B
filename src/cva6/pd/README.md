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
  configurations. It was dry-run tested with stub tools and a mock ASAP7 folder but not run
  with the Cadence tools in this project, so it has no results here; command spellings can
  differ between tool versions, and the report formats affect `collect.py`.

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

## Run

```csh
cd <repo>/src/cva6/pd
./run_pd.sh syn            # synthesis of all 9 configurations: run this first
./run_pd.sh syn g1024      # or one configuration
./run_pd.sh                # synthesis + place & route + GDS for all 9
setenv PERIOD_PS 400 ; ./run_pd.sh   # another clock target (default 500 ps = 2 GHz)
```

`run_pd.sh` is a bash script; run it from csh as shown. Other settings:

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

## Things to know

- **Constraints** (`constraints.sdc`): the predict path is combinational, as in CVA6's
  fetch stage. The I/O delays leave it 60 % of the cycle. Training and history updates are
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
