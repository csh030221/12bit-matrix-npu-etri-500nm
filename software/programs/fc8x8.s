.TEXT
.ORG 0x000
    LIM 0x94      // Load the table header address
    LW x9, x10    // Read the initial descriptor pointer

.ORG 0x002        // Begin the next output tile
    // T0 = W[i,0] * X[0,j]
    LW x10, x9
    ADDI x9, 1
    MLWX1 x10
    LW x10, x9
    ADDI x9, 1
    MLWX2 x10
    LIM 0x90
    MMULSW x10

    // T1 = W[i,1] * X[1,j]
    LW x10, x9
    ADDI x9, 1
    MLWX1 x10
    LW x10, x9
    ADDI x9, 1
    MLWX2 x10
    LIM 0x91
    MMULSW x10

    // T2 = W[i,2] * X[2,j]
    LW x10, x9
    ADDI x9, 1
    MLWX1 x10
    LW x10, x9
    ADDI x9, 1
    MLWX2 x10
    LIM 0x92
    MMULSW x10

    // T3 = W[i,3] * X[3,j]
    LW x10, x9
    ADDI x9, 1
    MLWX1 x10
    LW x10, x9
    ADDI x9, 1
    MLWX2 x10
    LIM 0x93
    MMULSW x10

    // Sum all four partial products in the 12-bit matrix add path.
    LIM 0x90
    MLWX1 x10
    LIM 0x91
    MLWX2 x10
    MADD
    LIM 0x92
    MLWX2 x10
    MADD
    LIM 0x93
    MLWX2 x10
    MADD

    // Add the calibration tile, then subtract the baseline tile.
    LW x10, x9
    ADDI x9, 1
    MLWX2 x10
    MADD
    LW x10, x9
    ADDI x9, 1
    MLWX2 x10
    MSUB

    // Divide each signed numerator by 4, rounding toward negative infinity.
    SRAI x1
    SRAI x1
    SRAI x2
    SRAI x2
    SRAI x3
    SRAI x3
    SRAI x4
    SRAI x4

    // Store the tile and branch if another descriptor remains.
    LW x10, x9
    ADDI x9, 1
    MSWX1 x10
    LW x10, x9
    ADDI x9, 1
    BNEZ x10, x10
    HALT
