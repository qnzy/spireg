#!/usr/bin/env python3
"""
Structural reset/clock check for the generated SPI register interface.

Reads the Yosys JSON netlist written after 'proc' (see 'make structcheck')
and checks the clock and asynchronous reset of every flop against the
intended structure. This covers what simulation cannot observe at the ports,
e.g. that the RW storage is reset by the synchronized reg_rst_n and not by
raw rst_n.

Every flop must match exactly one rule below, so a new or renamed flop
fails the check until the rule table is updated.

Usage: check_resets.py <netlist.json>
Exit status 0 if every flop matches, 1 otherwise.
"""

import json
import re
import sys

TOP = "spi_reg_interface"

# (name pattern, clock net, clock edge, reset net, reset active level)
# Edges/levels: 1 = posedge / active-high, 0 = negedge / active-low.
RULES = [
    (r"^armed$",                                        "cs_n", 0, "rst_n",     0),
    (r"^rst_sync$",                                     "sclk", 1, "rst_n",     0),
    (r"_reg$",                                          "sclk", 1, "reg_rst_n", 0),
    (r"_sync[12]$",                                     "sclk", 1, "reg_rst_n", 0),
    (r"^(rx_shift|bit_idx|cmd_done|rw_bit|addr|addr_sat)$",
                                                        "sclk", 1, "spi_arst",  1),
    (r"^(miso|tx_shift|tx_active)$",                    "sclk", 0, "spi_arst",  1),
]


# Any other Yosys storage cell ($dff, $dffe, $sdff, $dlatch, $sr, $ff, ...)
# means a flop without async reset or an inferred latch.
_STORAGE_RE = re.compile(r"dff|dlatch|^\$sr$|^\$ff$")


def _bit_names(module: dict) -> dict:
    """Map each net bit to the set of user-visible names that include it."""
    names = {}
    for name, net in module["netnames"].items():
        if net.get("hide_name"):
            continue
        for bit in net["bits"]:
            names.setdefault(bit, set()).add(name)
    return names


def _single_net(bits: list, names: dict, port: str, cell: str) -> set:
    if len(bits) != 1:
        raise ValueError(f"{cell}: {port} is {len(bits)} bits wide")
    return names.get(bits[0], set())


def check(netlist: dict) -> tuple:
    module = netlist["modules"][TOP]
    names = _bit_names(module)
    errors = []
    flops = 0

    for cell_name, cell in module["cells"].items():
        ctype = cell["type"]
        conn = cell["connections"]
        par = cell["parameters"]

        # A flop's identity is the user-visible name of its Q bits. Every Q
        # bit of one $adff belongs to the same register after 'proc'.
        q_names = set()
        for bit in conn.get("Q", []):
            q_names |= names.get(bit, set())
        label = "/".join(sorted(q_names)) or cell_name

        if ctype != "$adff":
            if _STORAGE_RE.search(ctype):
                errors.append(f"{label}: unexpected storage cell {ctype} "
                              "(every flop must have an async reset)")
            continue
        flops += 1
        if not q_names:
            errors.append(f"{cell_name}: Q has no named net")
            continue

        matching = [r for r in RULES if any(re.search(r[0], n) for n in q_names)]
        if len(matching) != 1:
            errors.append(f"{label}: matches {len(matching)} rules, expected 1")
            continue
        _, clk, clk_edge, rst, rst_level = matching[0]

        try:
            clk_names = _single_net(conn["CLK"], names, "CLK", label)
            rst_names = _single_net(conn["ARST"], names, "ARST", label)
        except ValueError as e:
            errors.append(str(e))
            continue

        if clk not in clk_names:
            errors.append(f"{label}: clocked by {sorted(clk_names)}, expected {clk}")
        if int(par["CLK_POLARITY"], 2) != clk_edge:
            errors.append(f"{label}: wrong clock edge, expected "
                          f"{'pos' if clk_edge else 'neg'}edge {clk}")
        if rst not in rst_names:
            errors.append(f"{label}: async reset is {sorted(rst_names)}, expected {rst}")
        if int(par["ARST_POLARITY"], 2) != rst_level:
            errors.append(f"{label}: wrong reset polarity, expected "
                          f"active-{'high' if rst_level else 'low'} {rst}")

    if flops == 0:
        errors.append("no $adff cells found (was 'proc' run?)")
    return errors, flops


def main():
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} <netlist.json>", file=sys.stderr)
        sys.exit(2)
    with open(sys.argv[1]) as fh:
        netlist = json.load(fh)
    errors, flops = check(netlist)
    for e in errors:
        print(f"  [FAIL] {e}")
    if errors:
        print(f"structcheck: {len(errors)} error(s)")
        sys.exit(1)
    print(f"structcheck: {flops} flop groups, clocks and resets as intended")


if __name__ == "__main__":
    main()
