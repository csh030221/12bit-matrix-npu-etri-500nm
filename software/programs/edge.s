// A taken branch fetches one word from a 10-bit address. The next PC is 9 bits.
// ADDI uses unsigned immediates even when bit 3 is set.
.TEXT
.ORG 0
    LIM 0x40
    LW x1, x10
    ADDI x1, 15
    ADDI x1, 8
    LIM 0x80
    SW x1, x10
    LIM 0x41
    LW x9, x10
    BNEZ x1, x9
    HALT
.ORG 0x21F
    ADDI x1, 1
.ORG 0x020
    LIM 0x81
    SW x1, x10
    HALT
.DATA
.ORG 0x100
    -1
.ORG 0x104
    0x21F
