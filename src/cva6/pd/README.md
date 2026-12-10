# RTL to GDS for the predictor (ASAP7, Cadence Genus + Innovus)

This flow builds the two-port predictor block (`rtl/synth/fgshare_fixed.sv` around
`rtl/fgshare_core.sv`) for the same 9 configurations as the CVA6 sweep. For each one it
reports area, timing (Fmax) and power, and writes a GDS. It covers the predictor only, not
the whole CVA6 core, which would need SRAM macros that ASAP7 doesn't provide.

**Status:** written and dry-run tested with stub tools and a mock ASAP7 folder. **It has not
yet been run with real Genus/Innovus.** Expect small fixes on the first run: command
spellings differ between tool versions, and report formats affect `collect.py`.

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
DRC/LVS decks, which this flow doesn't run. If the .lib files are `.7z` archives, unpack
them first with `7za x <file>`.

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
