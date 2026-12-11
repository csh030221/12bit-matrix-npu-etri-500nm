// 4x4 fully connected: Y = W * X, with one loop over the four 2x2 output tiles.
// W 0x100-0x10F | X 0x110-0x11F | Y 0x120-0x12F | scratch 0x130-0x137
// The address table at 0x140 is laid out in Y11, Y12, Y21, Y22 order.
// Use the current ISA: BNEZ opcode 0x4, LIM 0x7, MAT 0x8, MLWX1 funct 0b101.

.TEXT
.ORG 0x000
    LIM 0x50      // x10 = 0x140, address of the table-start word
    LW x9, x10    // x9 = SRAM[0x140] = 0x141

.ORG 0x002        // Loop entry. The continuation words below refer to this address.
    LW x10, x9    // W[i,0] tile base
    ADDI x9, 1
    MLWX1 x10
    LW x10, x9    // X[0,j] tile base
    ADDI x9, 1
    MLWX2 x10
    LIM 0x4C
    MMULSW x10   // T0 = W[i,0] * X[0,j]

    LW x10, x9    // W[i,1] tile base
    ADDI x9, 1
    MLWX1 x10
    LW x10, x9    // X[1,j] tile base
    ADDI x9, 1
    MLWX2 x10
    LIM 0x4D
    MMULSW x10   // T1 = W[i,1] * X[1,j]

    LIM 0x4C
    MLWX1 x10
    LIM 0x4D
    MLWX2 x10
    MADD         // X1 = T0 + T1

    LW x10, x9    // Y[i,j] tile base
    ADDI x9, 1
    MSWX1 x10

    LW x10, x9    // Continuation: 0x002 for another tile, 0 for the last tile
    ADDI x9, 1
    BNEZ x10, x10 // Either fetch 0x002 or fall through to HALT
    HALT

.DATA

.ORG 0x100
    // W11
    8
    8
    -8
    -8
    // W12
    -8
    -8
    8
    8
    // W21
    8
    -8
    -8
    8
    // W22
    8
    -8
    -8
    8

.ORG 0x110
    // X11
    13
    15
    2
    14
    // X12
    1
    0
    15
    2
    // X21
    15
    1
    1
    0
    // X22
    0
    14
    12
    15

.ORG 0x140
    0x141         // Table-start pointer

    // Y11: W11, X11, W12, X21, Y11, next PC
    0x100
    0x110
    0x104
    0x118
    0x120
    0x002

    // Y12: W11, X12, W12, X22, Y12, next PC
    0x100
    0x114
    0x104
    0x11C
    0x124
    0x002

    // Y21: W21, X11, W22, X21, Y21, next PC
    0x108
    0x110
    0x10C
    0x118
    0x128
    0x002

    // Y22: W21, X12, W22, X22, Y22, stop
    0x108
    0x114
    0x10C
    0x11C
    0x12C
    0x000
