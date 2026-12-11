package top_pkg;
  // Base parameter
  localparam INT_WIDTH = 12;
  localparam REG_ADDR = 4;
  localparam MEM_ADDR = 10;
  localparam SRAM_WORD =  2 ** MEM_ADDR;


  // Instruction encodings. ADDI zero-extends its four-bit immediate.
  typedef enum logic [3:0] {
    ADD = 4'h0, SUB = 4'h1, LW = 4'h2, SW = 4'h3,
    BNEZ = 4'h4, ADDI = 4'h5, SRAI = 4'h6, LIM = 4'h7,
    MAT = 4'h8, HALT = 4'hf
  } opcode_imm_t;

  typedef enum logic [2:0] {
    MADD = 3'b000, MSUB = 3'b001, MMULSW = 3'b010,
    MLWX2 = 3'b100, MLWX1 = 3'b101, MSWX1 = 3'b110, MSWX2 = 3'b111
  } mat_funct_t;

  localparam GENERAL = 1'b0;
  typedef logic [11:0] bus_t;
  typedef logic [9:0] sram_addr_t;
endpackage
