**spireg**

This is a small python script that generates an integrated SPI slave
and register map in Verilog. The register map is generated based on a CSV file.
The SPI and the registers are clocked by SCLK only; no system clock is needed.

See the script for basic documentation or the test case in the *test*
folder (`make test`, `make stress`, `make lint`, `make structcheck`,
`make waves`).

Requirements and limitations (details in the script's docstring):

- CS framing is mandatory; `cs_n` tied low is not supported. A frame
  interrupted by `rst_n` is ignored until `cs_n` deasserts and reasserts.
- No frame-length check or CRC: SCLK must be glitch-free. Verify critical
  writes by reading them back.
- Registers are written one byte at a time, so values spread over several
  registers pass through intermediate states.
- RW outputs and RO inputs cross into/out of the SCLK domain; multi-bit
  fields must be handled with that in mind.
- Only `rw` and `ro` field types.
- Addresses follow the row order in the CSV. Inserting a register shifts
  all later ones, so add new registers at the end once software uses the
  map.

## Reset and timing

Assert `rst_n` low at power-up. Assertion resets the RW outputs to their
CSV defaults even if SCLK is stopped. After release, two rising SCLK
edges shift ones through a shared two-flop reset synchronizer. Its output
`reg_rst_n` resets the RW storage and both stages of each RO synchronizer.
It stays low until those edges arrive. SCLK activity while deselected
also counts. CS alone never resets register contents.

With no prior clocks, RO inputs enter stage one on rising edge 3 and
stage two on edge 4. The address is captured on edge 8 and the first
read byte is loaded on the following falling edge. The earliest write
commits on edge 16. A normal first frame works without dummy clocks.

The frame logic uses its own reset so it can receive the first command
bit. If reset interrupts a frame, stop the transfer and start a fresh
frame after deselecting the slave. For a controlled startup, hold CS
high through reset release and allow recovery time before selecting.
An internal POR release coincident with CS falling can still violate
timing at the CS-clocked arm flop. If the master cannot observe POR,
provide a startup guard or ready indication where that risk matters.

For ASIC integration, check these paths across PVT and clock skew.

- Meet the minimum reset pulse width and allow reset to propagate through
  the synchronizer's asynchronous clear and the register reset tree.
- Preserve the two reset flops and place them close together. Confirm the
  flow recognises the ASYNC_REG attribute or apply equivalent constraints.
  Check removal against the releasing SCLK edge and recovery to the next
  edge at all register reset sinks.
- Check reset recovery/removal at the arm flop relative to falling CS.
  Budget CS setup to the first SCLK edge for the direct CS path and,
  on the first frame, the arm flop clock-to-Q, reset logic, distribution
  and recovery. Check both SCLK polarities and minimum CS high time.
- The RO input synchronizers carry ASYNC_REG like the reset synchronizer.
  Give both the same treatment (adjacent placement, no retiming or
  duplication) and evaluate MTBF at the maximum SCLK.

## Test strategy

The block is designed for functional test through SPI, deliberately
without scan. It is small, and every register is accessible over SPI:
write and read back the RW fields, and read the RO fields with the
circuits behind them in a known state. RW outputs often control analog circuits directly,
and shifting scan patterns through those flops would drive arbitrary
values into them.

If scan is needed at chip level, exclude this block from the chains. To
include it anyway, edit the generated RTL: `cs_n` clocks one flop, and
`spi_arst` and `reg_rst_n` are generated inside the module, so both need a
test-mode override (for example `rst_n`). Hold the RW outputs at safe
values during shift.

## Verification

Run `make test` and `make stress` in `test/` for functional reset coverage.
The RW storage reset cannot be observed at the ports, so `make structcheck`
(needs Yosys) checks the clock and asynchronous reset of every flop instead.
Digital simulation does not establish metastability margins or pad timing.


This script has been created using an LLM.

Public domain / CC0.
