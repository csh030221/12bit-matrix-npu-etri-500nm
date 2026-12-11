module CPU_CONTROL (
    input  logic                 rst_n, clk,
    input  logic [3:0]           opcode,
    input  logic [2:0]           mat_funct,
    input  logic                 nonzero,

    output logic                 inout_sw,
    output logic                 memwrite,
    output logic                 tx_data_sel,
    output logic [3:0]           rs_addr,
    output logic [3:0]           rd_addr,
    output logic [1:0]           aluOp,
    output logic                 aluBSrc,
    output logic                 aluASrc,
    output logic                 regwrite,
    output logic                 rdSrc,
    output logic                 rsSrc,
    output logic [3:0]           wd_select,
    output logic                 Addrsrc,
    output logic                 branch,
    output logic                 instr_en,
    output logic [3:0]           addr_offset
);
    import top_pkg::*;

    wire [3:0] op_bits = opcode;
    wire [2:0] func_bits = mat_funct;

    logic is_general, is_mat;
    logic is_add_sub, is_scalar_mem, is_branch_addi, is_shift_lim;
    logic is_lw, is_sw, is_bnez;
    logic is_mat_arith, is_mat_load, is_mat_store, is_mat_mem, is_mat_mul;
    logic is_mat_sequence, is_lim, is_srai, is_load;
    logic scalar_mem_busy, mat_mem_busy, mat_mul_busy, mem_busy;
    logic mat_bank_two;
    logic [3:0] mat_rd_base, mat_rd_addr;

    logic [3:0] counter_ff;
    logic [3:0] count_plus1, count_plus5;
    logic       low_carry;
    logic       counting, mul_fetch_phase, mul_high;
    logic       mul_write_phase, mul_write, mul_operands;
    logic [3:0] mul_rd_addr, mul_rs_addr;
    wire [1:0]  mul_element = counter_ff[3:2];
    wire [1:0]  mul_phase = counter_ff[1:0];
    wire        mul_row = mul_element[1];
    wire        mul_col = mul_element[0];
    wire        second_product = mul_phase[0];
    logic       advance_element, carry_to_element;
    logic [3:0] count_next, product_rd, product_rs;
    logic [1:0] mul_store_offset;
    logic [1:0] store_offset;

    // Scalar opcodes occur in pairs. Bit 0 chooses the member of each pair.
    assign is_general    = (op_bits[3] == GENERAL);
    // Preserve the existing 10xx MAT aliases, including 1001..1011.
    assign is_mat        = (op_bits[3:2] == MAT[3:2]);
    assign is_add_sub    = (op_bits[3:1] == ADD[3:1]);
    assign is_scalar_mem = (op_bits[3:1] == LW[3:1]);
    assign is_branch_addi = (op_bits[3:1] == BNEZ[3:1]);
    assign is_shift_lim  = (op_bits[3:1] == SRAI[3:1]);
    assign is_lw         = is_scalar_mem & ~op_bits[0];
    assign is_sw         = is_scalar_mem &  op_bits[0];
    assign is_bnez       = is_branch_addi & ~op_bits[0];
    assign is_lim        = is_shift_lim &  op_bits[0];
    assign is_srai       = is_shift_lim & ~op_bits[0];
    assign is_mat_arith  = is_mat & (func_bits[2:1] == MADD[2:1]);
    assign is_mat_mul    = is_mat & (mat_funct == MMULSW);

    // In this ISA the matrix memory class is 1xx (load 10x, store 11x).
    assign is_mat_mem   = is_mat & func_bits[2];
    assign is_mat_load  = is_mat_mem & ~func_bits[1];
    assign is_mat_store = is_mat_mem &  func_bits[1];

    assign is_mat_sequence = is_mat_arith | is_mat_mem;
    assign is_load       = is_lw | is_mat_load;
    assign mul_fetch_phase = &mul_phase;
    assign mul_high      = (&mul_element) & mul_phase[1];

    // Select each family's terminal phase locally. mem_busy also selects SRAM.
    assign scalar_mem_busy = is_scalar_mem & ~(op_bits[0] ? counter_ff[1] : counter_ff[0]);
    assign mat_mem_busy = is_mat_mem & ~(counter_ff[2] & (~func_bits[1] | counter_ff[0]));
    assign mat_mul_busy = is_mat_mul & ~mul_fetch_phase;
    assign mem_busy     = scalar_mem_busy | mat_mem_busy | mat_mul_busy;
    assign counting     = mem_busy | (is_mat_arith & ~(&counter_ff[1:0]));
    assign instr_en     = (is_general | is_mat) & ~counting;

    // Counter increment and register offset +1 use the very same value.
    assign count_plus1 = counter_ff + 4'd1;
    assign low_carry   = &counter_ff[1:0];
    assign count_plus5 = {counter_ff[3] ^ (counter_ff[2] | low_carry),
                          ~count_plus1[2], count_plus1[1:0]};

    // Normally count by one. For each of the first three matrix results,
    // step directly from its store (phase 2) to the next result's phase 0.
    // The last result uses phase 3 for the original instruction fetch cycle.
    assign advance_element = is_mat_mul & mul_write_phase & ~(&mul_element);
    assign carry_to_element = low_carry | advance_element;
    assign count_next[3] = counter_ff[3] ^ (counter_ff[2] & carry_to_element);
    assign count_next[2] = counter_ff[2] ^ carry_to_element;
    assign count_next[1:0] = count_plus1[1:0] & {2{~advance_element}};

    always_ff @(posedge clk) begin
        if (rst_n && counting)
            counter_ff <= count_next;
        else
            counter_ff <= '0;
    end

    always_ff @(posedge clk) begin
        if (!rst_n)
            inout_sw <= 1'b0;
        else if (!is_mat || is_mat_store || is_mat_mul)
            inout_sw <= (is_sw & (~|counter_ff)) |
                        (is_mat_store & ~counter_ff[2]) |
                        (is_mat_mul & ~mul_high);
    end

    // For C[row,col] = sum_k A[row,k]*B[k,col], k is phase bit 0.
    // Rd = 1+2*row+k, Rs = 5+2*k+col. Keep the original idle addresses:
    // Rd=element and Rs=0 on stores, Rd=Rs=12 on the final fetch.
    assign mul_write_phase = (mul_phase == 2'd2);
    assign mul_store_offset = mul_element & {2{mul_write_phase}};
    assign product_rd = {1'b0, mul_row & second_product,
                         mul_row ^ second_product, ~second_product};
    assign product_rs = {mul_col & second_product, ~(mul_col & second_product),
                         mul_col ^ second_product, ~mul_col};
    assign mul_rd_addr = (product_rd & {4{~mul_phase[1]}}) |
                         {{2{mul_fetch_phase}}, mul_store_offset};
    assign mul_rs_addr = (product_rs & {4{~mul_phase[1]}}) |
                         {{2{mul_fetch_phase}}, 2'b00};

    assign mul_write   = is_mat_mul & mul_write_phase;
    assign mul_operands = is_mat_mul & ~mul_write_phase;
    assign memwrite    = ((is_sw | is_mat_store) & inout_sw) | mul_write;
    assign tx_data_sel = is_mat_mul;

    assign aluBSrc   = is_branch_addi & op_bits[0];
    assign aluASrc   = is_scalar_mem | is_bnez | is_mat_mem | mul_write;
    assign aluOp[1]  = mat_mul_busy & ~mul_write_phase;
    assign aluOp[0]  = (is_add_sub & op_bits[0]) | (is_mat_arith & func_bits[0]);
    assign regwrite  = (is_add_sub | aluBSrc | is_shift_lim) |
                       is_mat_arith | (is_load & counting);
    assign rdSrc     = is_lim | is_mat_sequence | is_mat_mul;
    assign rsSrc     = is_mat_arith | mul_operands;
    assign branch    = is_bnez & nonzero;
    assign Addrsrc   = branch | mem_busy;

    // Direct writeback selects for the masked data mux in CORE.
    assign wd_select = {is_srai, is_lim, is_load, ~(is_shift_lim | is_load)};

    // Arithmetic and loads start at count+1; stores start at count.
    // Only MLWX2 (100) and MSWX2 (111) add four, modulo sixteen.
    assign mat_rd_base  = is_mat_store ? counter_ff : count_plus1;
    assign mat_bank_two = is_mat_mem & (func_bits[1] ~^ func_bits[0]);
    assign mat_rd_addr[1:0] = mat_rd_base[1:0];
    assign mat_rd_addr[2]   = mat_rd_base[2] ^ mat_bank_two;
    assign mat_rd_addr[3]   = mat_rd_base[3] ^ (mat_rd_base[2] & mat_bank_two);

    assign rd_addr = (mat_rd_addr & {4{is_mat_sequence}}) |
                     (mul_rd_addr & {4{is_mat_mul}}) |
                     (4'd10 & {4{is_lim}});

    assign rs_addr = is_mat_arith ? count_plus5 :
                     is_mat_mul   ? mul_rs_addr : 4'd0;

    always @* begin
        case (counter_ff)
            4'd2:    store_offset = 2'd1;
            4'd3:    store_offset = 2'd2;
            4'd4:    store_offset = 2'd3;
            default: store_offset = 2'd0;
        endcase

        addr_offset = '0;
        if (is_mat_load)
            addr_offset[3:0] = counter_ff;
        else if (is_mat_store)
            addr_offset[1:0] = store_offset;
        else if (is_mat_mul)
            addr_offset[1:0] = mul_store_offset;
    end
endmodule
