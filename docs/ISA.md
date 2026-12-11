# 12-bit Matrix NPU instruction set

All instructions occupy one 12-bit word. The opcode is in bits 11–8. For most scalar instructions bits 7–4 select Rd and bits 3–0 select Rs. Registers x1–x10 hold 12-bit words and must be initialized before use. x0 always reads as zero. x11–x15 are reserved. Arithmetic wraps modulo 4096.

## Scalar instructions

| Opcode | Assembly | Effect |
| --- | --- | --- |
| 0 | `ADD Rd, Rs` | Rd ← Rd + Rs |
| 1 | `SUB Rd, Rs` | Rd ← Rd − Rs |
| 2 | `LW Rd, Rs` | Rd ← SRAM[Rs] |
| 3 | `SW Rd, Rs` | SRAM[Rs] ← Rd |
| 4 | `BNEZ Rd, Rs` | If Rd is nonzero, fetch the word addressed by Rs |
| 5 | `ADDI Rd, n` | Add a zero-extended four-bit immediate (0–15) |
| 6 | `SRAI Rd, 1` | Shift right one bit, preserving the sign |
| 7 | `LIM n` | x10 ← eight-bit immediate shifted left by two |
| F | `HALT` | Stop fetching instructions and disable writes |

The shared SRAM has 1,024 words. All addresses count words. Sequential execution uses a 9-bit PC. A taken branch selects the low 10 bits of Rs directly for the target fetch, then the incremented PC wraps to nine bits. The [edge program](../software/programs/edge.s) fetches one instruction at 0x21F and resumes at 0x020.

## Matrix instructions

Opcode 8 selects matrix operations. Bit 7 is zero, bits 6–4 encode the function and bits 3–0 specify the base register for memory operations. A = (x1, x2, x3, x4) and B = (x5, x6, x7, x8) each represent a 2×2 matrix in row-major order.

| Function | Assembly | Effect |
| --- | --- | --- |
| 000 | `MADD` | A ← A + B elementwise |
| 001 | `MSUB` | A ← A − B elementwise |
| 010 | `MMULSW Rs` | Store A × B at SRAM[Rs … Rs+3] |
| 100 | `MLWX2 Rs` | Load four words into B |
| 101 | `MLWX1 Rs` | Load four words into A |
| 110 | `MSWX1 Rs` | Store A as four words |
| 111 | `MSWX2 Rs` | Store B as four words |

Function 011 is reserved. Multiplication interprets the low six bits of each operand as a signed integer (−32 to 31). Each dot product accumulates into 12 bits. Use a stable base register such as x10 for matrix transfers.

## Example

The assembler in [software/iss.py](../software/iss.py) accepts `.TEXT`, `.DATA` and absolute word placement using `.ORG`. This example writes 19, 22, 43 and 50 starting at word 0x120.

```asm
.TEXT
.ORG 0
    LIM 0x40
    MLWX1 x10
    LIM 0x41
    MLWX2 x10
    LIM 0x48
    MMULSW x10
    HALT

.DATA
.ORG 0x100
    1 2 3 4
    5 6 7 8
```

See [the 4×4 loop](../software/programs/program_fc4x4_loop.s) for a complete tiled example. It uses a table of addresses to select the input blocks, output block and next branch target.
