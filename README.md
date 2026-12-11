# 12-bit Matrix NPU in ETRI 500 nm CMOS

**My contribution — signed multiplier design.** I designed the [6 × 6-bit multiplier](rtl/MUL.sv) that produces a 12-bit signed product. I used Baugh–Wooley partial products and a Dadda tree to reduce the columns to two rows before the final addition. The [unit testbench](tb/tb_units.sv) checks all **4,096 input pairs** against signed multiplication.

**Matrix datapath.** The NPU reuses one multiplier and a 12-bit accumulator for all eight scalar products in a 2 × 2 matrix multiplication. Each output takes two multiply-accumulate phases and one store. This trades parallel throughput for a single multiplier datapath. The [4 × 4](software/programs/program_fc4x4_loop.s) and [8 × 8](software/programs/fc8x8.s) examples use the same hardware by iterating over tiles.

Our team designed this programmable **12-bit matrix neural processing unit (NPU)** for the **ETRI 500 nm (0.5 µm) CMOS process**. Seven of its 16 instructions operate on matrices. The scalar instructions handle looping, addressing and data movement for workloads such as quantized fully connected layers. Instructions and data share one SRAM interface.

**Original ASIC results** · 65 ns implementation target · Positive reported setup and hold slack · 0 DRC violations · LVS correct

## ASIC implementation

The figures below summarize synthesis, place and route, physical verification and parasitic extraction for the original ETRI 500 nm CMOS implementation. The public RTL preserves the arithmetic structure with generic operators and a portable bus wrapper. The [local regression](#run-the-regression) reproduces functional tests. Reproducing the physical results requires the original technology libraries, constraints and layout database, which are omitted along with proprietary rule decks, netlists and reports.

| Stage | Engineering work | Recorded result |
| --- | --- | --- |
| Logic synthesis · Oasys-RTL | Mapped the processor core with separate data input and output ports. Reviewed area by hierarchy and traced the register writeback path. | **1,052 cells**, including **158 flip-flops**. Mapped cell area was **0.633 mm²** excluding pads. The reported path had **+3.901 ns** slack at a **50 ns** core constraint. |
| Place and route · Nitro-SoC | Planned the core and I/O ring, connected power and ground, placed cells, built the clock tree, routed signals and exported GDSII. | **158 clock sinks**. The placement check found **0 illegal placements**. Cell power and ground connectivity checks passed. |
| Static timing analysis · Nitro-SoC | Checked the routed design with I/O timing constraints at **65 ns** (about **15.38 MHz**). | Minimum slack among the five reported paths per check was **+1.303 ns setup** at the slow corner and **+1.174 ns hold** at the fast corner. The negative-slack reports listed no paths. |
| Gate-level simulation · Questa | Back-annotated routed delays from SDF and ran the ISA program against an external SRAM model. | All **16 instructions** passed with **17 memory writes** at **65 ns**. The run logged warnings, including clock-port connections. |
| Design rule checking · Calibre DRC | Reworked routing after short and spacing issues, then checked the exported GDSII. | The subsequent layout report recorded **209 checks and 0 violations**. |
| Layout versus schematic · Calibre LVS | Compared connectivity extracted from the layout against the source circuit. | **CORRECT**. All **28 ports** matched, with **0 unmatched nets**. The report noted a MOS device-reduction warning. |
| Parasitic extraction · Calibre xRC and Eldo | Extracted resistance and capacitance, then ran a transistor-level transient simulation with a **65 ns** clock. | Eldo completed **390 ns** of simulation with warnings. The fixture exercised reset and clocking with a constant zero input word. Full instruction testing used the SDF simulation above. |

### What changed after layout

The register file accounted for **57% of mapped cell area**. The synthesis timing report traced a path through the multiplier reduction tree, the adder carry chain and register writeback. After routing, the smallest reported setup margin was on the path from the instruction register to the **SRAM address output**. This made external memory timing a key part of the physical design review.

The **50 ns** core and **65 ns** pad-level constraints describe different design stages. The numbers are tool-reported design results. Silicon frequency and production sign-off were outside the verification scope.

## Run the regression

Use Python 3.9+ and Icarus Verilog with `iverilog` and `vvp` on your PATH. The Python tools use only the standard library. Tested with Python 3.13 and Icarus Verilog 12 on Windows.

```sh
python run.py
```

| Command | What it runs |
| --- | --- |
| `python run.py units` | Arithmetic and bidirectional bus tests |
| `python run.py isa --waves` | All 16 instructions and a VCD trace in `build/isa/wave.vcd` |
| `python run.py dense_int` | An 8×8 quantized fully connected layer |
| `python run.py --iss-only` | Assemble and check all eight programs using Python alone |

The runner exits with a nonzero status on a mismatch, timeout or tool failure. Generated firmware, reference values, compiled simulations and optional waveforms stay under `build/`.

## Datapath

```mermaid
flowchart LR
    S["1024 × 12 SRAM"] <-->|12-bit bus| IO["Bus interface"]
    IO --> C["PC and instruction register"]
    C --> D["Multi-cycle controller"]
    D --> R["x0–x10 register file"]
    R --> M["Signed 6 × 6 multiplier"]
    R --> A["12-bit adder / subtractor"]
    M --> A
    A --> ACC["Accumulator"]
    ACC --> A
    A --> R
    A -->|Data address| S
    C -->|Fetch address| S
    R --> IO
    ACC --> IO
```

- [Controller](rtl/CPU_CONTROL.sv) sequences shared memory access and matrix operations. Each `MMULSW` computes four dot products with two multiply-accumulate phases and a store per element.
- [Multiplier](rtl/MUL.sv) uses Baugh–Wooley signed partial products and a Dadda reduction tree with column heights of 4, 3 and 2. [Adder](rtl/ADDER.sv) shares the carry chain for addition and subtraction.
- [Core boundary](rtl/top_cpu_synth.sv) exposes separate read and write data signals. [System wrapper](rtl/top_cpu.sv) connects them to a tri-state bus. The [file list](rtl/files.f) gives compilation order.
- [Software](software/) includes the assembler and instruction set simulator (ISS), assembly sources, input generators and independent matrix reference calculations. See the [ISA guide](docs/ISA.md).

## Verification

All eight portable NPU tests use a **65 ns clock** with a **32.5 ns half-period**. The combinational unit tests use the same 65 ns interval between stimuli. Both benches share [one timing definition](tb/timing.svh).

The [NPU testbench](tb/tb_cpu.sv) checks the address and value of every write, all 1,024 final SRAM words, initialized registers and the stable HALT state. The Python reference is also checked against fixed results or direct matrix equations. The 4×4 classifier chooses a label in software from the score matrix computed by the NPU.

| Program | Workload | Expected SRAM writes per run |
| --- | --- | ---: |
| `isa` | All scalar and matrix operations, including a branch loop | 17 |
| `edge` | Unsigned immediate values 8 and 15, branch to an upper SRAM word | 2 |
| `baseline`, `directions`, `low_light`, `ambiguous` | Four batches of four light-sensor samples, Y = W × X | 48 |
| `dense_int`, `smoothing` | 8×8 tiled inference and sensor filtering, Y = floor((W × X + C − B) / 4) | 320 |

The [unit testbench](tb/tb_units.sv) covers every signed 6-bit operand pair, 40,960 addition/subtraction checks and 4,096 bus patterns.
