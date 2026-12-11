// Synthesis boundary. The wrapper handles the bidirectional memory bus.
module top_cpu_synth (
    input  logic        clk, rst_n,
    input  logic [11:0] data_in,
    output logic [11:0] data_out,
    output logic [9:0]  sram_addr,
    output logic        memwrite, inout_sw
);
    logic [11:0] A_value, B_value, WD_regfile;
    logic [11:0] rs_data, rd_data, ALU_value, ALU_acc;
    logic [3:0]  rs_regfile, rd_regfile;
    logic [1:0]  aluOp;
    logic        regwrite;

    CORE core (.Mem_data(data_in), .Tx_data(data_out), .*);
    REGFILE regfile (.*);
    ALU_CORE alu (.mul_rd(rd_data[5:0]), .*);
endmodule
