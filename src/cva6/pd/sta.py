#!/usr/bin/env python3
"""Minimal static timing analysis of a mapped netlist with the ASAP7 NLDM tables.

    python3 sta.py <netlist.json> <lib> [<lib> ...]     (prints a JSON summary)

What it does: for every cell arc, delay and output slew come from the .lib tables
(cell_rise/cell_fall, rise/fall_transition) by bilinear interpolation on (input slew,
output load); load = sum of the fanout pins' input capacitance. Arrival times and slews
propagate in topological order, taking the worst of rise and fall (no unateness: a
slightly pessimistic simplification). Start points: primary inputs (arrival 0, slew
IN_SLEW) and flip-flop outputs (clock-to-Q). End points: primary outputs and flip-flop
D pins (plus setup time).

High-fanout nets: ABC leaves some nets unbuffered (e.g. one gate driving 256 flip-flop
enables), which a real flow would buffer. Any net whose load exceeds 4 x the input
capacitance of BUFx4f gets an ideal buffer tree instead: the driver sees at most that
load, and the net adds ceil(log4(load / C_buf)) - 1 BUFx4f stages at fanout 4 (standard
logical-effort buffering), each with the .lib delay and slew of BUFx4f at that load.

What it leaves out: wire resistance and capacitance (no placement), clock skew and
uncertainty, and I/O delay budgets. Numbers are therefore optimistic and are meant to
compare configurations; Genus/Innovus (run_pd.sh) gives the real timing.
With STA_TRACE=1 the worst path of each class is printed to stderr, cell by cell, with
the Yosys net names (start flip-flop or input, end flip-flop or output).
"""
import bisect
import json
import re
import os
import sys
from collections import defaultdict

IN_SLEW = 10.0      # ps, primary inputs and clock
BUF = "BUFx4f_ASAP7_75t_R"
BUF_TREE = {}       # filled in main(): cin, stage delay, stage slew
OUT_LOAD = 1.0      # fF on primary outputs (as constraints.sdc)


def parse_lib(path, cells):
    """Fill cells[name] = {area, pins: {pin: {dir, cap}}, arcs: [...], setup: {pin: table}}."""
    txt = open(path).read()
    for m in re.finditer(r"\n  cell \((\S+)\) \{", txt):
        name = m.group(1)
        end = txt.find("\n  cell (", m.end())
        body = txt[m.end(): end if end > 0 else len(txt)]
        c = cells.setdefault(name, {"pins": {}, "arcs": [], "setup": {}})
        for pm in re.finditer(r"\n    pin \((\S+)\) \{", body):
            pin = pm.group(1)
            nxt = body.find("\n    pin (", pm.end())
            pb = body[pm.end(): nxt if nxt > 0 else len(body)]
            d = re.search(r"direction : (\w+);", pb).group(1)
            cap = re.search(r"\n      capacitance : ([\d.]+);", pb)
            c["pins"][pin] = {"dir": d, "cap": float(cap.group(1)) if cap else 0.0}
            for tm in re.finditer(r"\n      timing \(\) \{(.*?)\n      \}", pb, re.S):
                tb = tm.group(1)
                rel = re.search(r'related_pin : "(\S+)";', tb).group(1)
                ttype = re.search(r"timing_type : (\w+);", tb)
                ttype = ttype.group(1) if ttype else "combinational"
                tabs = {k: table(tb, k) for k in ("cell_rise", "cell_fall", "rise_transition",
                                                  "fall_transition", "rise_constraint", "fall_constraint")}
                if ttype in ("combinational", "rising_edge", "falling_edge") and tabs["cell_rise"]:
                    c["arcs"].append({"from": rel, "to": pin, "type": ttype, **tabs})
                elif ttype == "setup_rising" and tabs["rise_constraint"]:
                    c["setup"][pin] = tabs
    return cells


def table(block, key):
    m = re.search(key + r" \([^)]*\) \{\s*index_1 \(\"([^\"]+)\"\);\s*index_2 \(\"([^\"]+)\"\);"
                        r"\s*values \((.*?)\);", block, re.S)
    if not m:
        return None
    i1 = [float(x) for x in m.group(1).split(",")]
    i2 = [float(x) for x in m.group(2).split(",")]
    rows = [[float(x) for x in r.split(",")] for r in re.findall(r'"([^"]+)"', m.group(3))]
    return (i1, i2, rows)


def lookup(t, x, y):
    """Bilinear interpolation, linear extrapolation outside the table."""
    if t is None:
        return 0.0
    i1, i2, v = t

    def seg(ax, a):
        k = min(max(bisect.bisect_left(ax, a), 1), len(ax) - 1)
        return k - 1, k, (a - ax[k - 1]) / (ax[k] - ax[k - 1])
    a0, a1, fa = seg(i1, x)
    b0, b1, fb = seg(i2, y)
    top = v[a0][b0] + (v[a0][b1] - v[a0][b0]) * fb
    bot = v[a1][b0] + (v[a1][b1] - v[a1][b0]) * fb
    return top + (bot - top) * fa


def net(L):
    """Load the driver sees, extra delay and output slew (None = unchanged) for load L."""
    cin, dstage, sstage = BUF_TREE["cin"], BUF_TREE["d"], BUF_TREE["s"]
    if L <= 4 * cin:
        return L, 0.0, None
    import math
    stages = max(1, math.ceil(math.log(L / cin, 4)) - 1)
    return 4 * cin, stages * dstage, sstage


def arc(a, s_in, L):
    """Delay and output slew of one arc, worst of rise and fall, with buffering."""
    Ld, extra, s_tree = net(L)
    d = max(lookup(a["cell_rise"], s_in, Ld), lookup(a["cell_fall"], s_in, Ld))
    s = max(lookup(a["rise_transition"], s_in, Ld), lookup(a["fall_transition"], s_in, Ld))
    return d + extra, (s_tree if s_tree is not None else s)


def main():
    nl = json.load(open(sys.argv[1]))
    cells = {}
    for lib in sys.argv[2:]:
        parse_lib(lib, cells)
    b = cells[BUF]
    ba = next(a for a in b["arcs"] if a["from"] == "A")
    BUF_TREE["cin"] = b["pins"]["A"]["cap"]
    L4 = 4 * BUF_TREE["cin"]
    BUF_TREE["d"] = max(lookup(ba["cell_rise"], 20, L4), lookup(ba["cell_fall"], 20, L4))
    BUF_TREE["s"] = max(lookup(ba["rise_transition"], 20, L4), lookup(ba["fall_transition"], 20, L4))
    top = max(nl["modules"].values(), key=lambda m: len(m.get("cells", {})))
    insts = top["cells"]

    load = defaultdict(float)                 # net bit -> fF
    drivers = {}                              # net bit -> (inst, pin)
    for iname, inst in insts.items():
        lc = cells[inst["type"]]
        for pin, bits in inst["connections"].items():
            for b in bits:
                if isinstance(b, str):
                    continue
                if lc["pins"][pin]["dir"] == "input":
                    load[b] += lc["pins"][pin]["cap"]
                else:
                    drivers[b] = (iname, pin)
    po = set()
    pi = set()
    for pname, p in top["ports"].items():
        for b in p["bits"]:
            if isinstance(b, str):
                continue
            (pi if p["direction"] == "input" else po).add(b)
            if p["direction"] == "output":
                load[b] += OUT_LOAD

    seq = {n for n, i in insts.items() if any(a["type"] != "combinational" for a in cells[i["type"]]["arcs"])}
    out = {}
    stats = {"max_slew_ps": 0.0, "buf_stage_ps": BUF_TREE["d"]}
    names = {}
    for nname, nn in top.get("netnames", {}).items():
        for i, b in enumerate(nn["bits"]):
            if isinstance(b, int) and (b not in names or nname.startswith("\\") < names[b].startswith("\\")):
                names[b] = f"{nname}[{i}]" if len(nn["bits"]) > 1 else nname
    for start in ("in", "reg"):
        out.update(propagate(start, insts, cells, seq, pi, po, load, drivers, stats, names))
    out.update({k: round(v, 1) for k, v in stats.items()})
    print(json.dumps(out))


def propagate(start, insts, cells, seq, pi, po, load, drivers, stats, names=None):
    arr = {}                                  # net bit -> (arrival, slew, how)
    prev = {}                                 # net bit -> (instance, input bit) on the worst path
    if start == "in":
        for b in pi:
            _, extra, s_tree = net(load[b])
            arr[b] = (extra, s_tree or IN_SLEW, "in")
    for n in (seq if start == "reg" else ()):
        inst = insts[n]
        for a in cells[inst["type"]]["arcs"]:
            if a["type"] == "rising_edge":
                for b in inst["connections"][a["to"]]:
                    if isinstance(b, int):
                        d, s = arc(a, IN_SLEW, load[b])
                        if d > arr.get(b, (-1,))[0]:
                            arr[b] = (d, s, "reg")
                            prev[b] = (n, None)

    # combinational instances in topological order (Kahn on net bits)
    comb = [n for n in insts if n not in seq]
    pending = {}
    users = defaultdict(list)
    for n in comb:
        ins = [b for p, bits in insts[n]["connections"].items()
               if cells[insts[n]["type"]]["pins"][p]["dir"] == "input" for b in bits if isinstance(b, int)]
        need = [b for b in ins if b in drivers and drivers[b][0] not in seq]
        pending[n] = len(set(need))
        for b in set(need):
            users[b].append(n)
    ready = [n for n in comb if pending[n] == 0]
    done = 0
    while ready:
        n = ready.pop()
        done += 1
        inst = insts[n]
        lc = cells[inst["type"]]
        for a in lc["arcs"]:
            src = [b for b in inst["connections"].get(a["from"], []) if isinstance(b, int)]
            if not src:
                continue
            if src[0] not in arr:
                continue                      # not reachable from this start class
            t_in, s_in, how = arr[src[0]]
            for b in inst["connections"][a["to"]]:
                d, s = arc(a, s_in, load[b])
                if t_in + d > arr.get(b, (-1,))[0]:
                    arr[b] = (t_in + d, s, how)
                    prev[b] = (n, src[0])
                    stats["max_slew_ps"] = max(stats["max_slew_ps"], s)
        for p, bits in inst["connections"].items():
            if lc["pins"][p]["dir"] != "input":
                for b in bits:
                    for u in users.get(b, []):
                        pending[u] -= 1
                        if pending[u] == 0:
                            ready.append(u)
    if done != len(comb):
        raise SystemExit(f"combinational loop or unparsed cells: {len(comb) - done} left")

    worst = defaultdict(float)                # "in->out", "reg->reg", ... -> ps
    end = {}                                  # class -> (end bit, end label)
    for b in po:
        if b in arr and arr[b][0] > worst[f"{start}->out"]:
            worst[f"{start}->out"] = arr[b][0]
            end[f"{start}->out"] = (b, "output")
    for n in seq:
        inst = insts[n]
        for pin, tabs in cells[inst["type"]]["setup"].items():
            for b in inst["connections"].get(pin, []):
                if isinstance(b, int) and b in arr:
                    t, s, how = arr[b]
                    su = max(lookup(tabs["rise_constraint"], s, IN_SLEW),
                             lookup(tabs["fall_constraint"], s, IN_SLEW) if tabs["fall_constraint"] else 0)
                    if t + su > worst[f"{start}->reg"]:
                        worst[f"{start}->reg"] = t + su
                        end[f"{start}->reg"] = (b, f"{inst['type']} {n} setup {su:.0f} ps")
    if os.environ.get("STA_TRACE") and names is not None:
        nm = lambda b: names.get(b, f"net{b}")
        for k, (b, label) in sorted(end.items()):
            hops, x = [], b
            while x in prev:
                n, src = prev[x]
                hops.append(f"  {arr[x][0]:7.0f} ps  {insts[n]['type']:<26} -> {nm(x)}")
                if src is None:
                    break
                x = src
            first = nm(x) if x not in prev else "clk->Q"
            print(f"{k}: {worst[k]:.0f} ps, end at {nm(b)} ({label}), from {first}", file=sys.stderr)
            print("\n".join(reversed(hops)), file=sys.stderr)
    return {k: round(v, 1) for k, v in worst.items()}


if __name__ == "__main__":
    main()
