import top_pkg::*;

module CORE (
    input logic                     rst_n, clk,

    input bus_t                     Mem_data,          // SRAM data input
    input logic [11:0]              rs_data,
    input logic [11:0]              rd_data,
    input logic [11:0]              ALU_value,
    input logic [11:0]              ALU_acc,

    output sram_addr_t              sram_addr,         // SRAM address output
    output logic [3:0]              rs_regfile,
    output logic [3:0]              rd_regfile,
    output logic [11:0]             A_value,
    output logic [11:0]             B_value,
    output logic [11:0]             WD_regfile,
    output logic                    inout_sw,
    output logic                    memwrite,
    output logic                    regwrite,
    output logic [1:0]              aluOp,
    output logic [11:0]             Tx_data
);
    logic [11:0] instr;
    logic [8:0] PC;
    logic instr_en, Addrsrc, tx_data_sel;
    logic rdSrc, rsSrc, aluASrc, aluBSrc;
    logic [3:0] rs_addr, rd_addr, addr_offset, wd_select;

    CPU_CONTROL ctrl_0 (
        .rst_n(rst_n), .clk(clk),
        .opcode(instr[11:8]),
        .mat_funct(instr[6:4]),
        .nonzero(|rd_data),
        .inout_sw(inout_sw), .memwrite(memwrite), .tx_data_sel(tx_data_sel),
        .rs_addr(rs_addr), .rd_addr(rd_addr), .aluOp(aluOp),
        .aluBSrc(aluBSrc), .aluASrc(aluASrc), .regwrite(regwrite),
        .rdSrc(rdSrc), .rsSrc(rsSrc), .wd_select(wd_select),
        .Addrsrc(Addrsrc), .branch(), .instr_en(instr_en),
        .addr_offset(addr_offset)
    );

    assign rs_regfile = rsSrc ? rs_addr : instr[3:0];
    assign rd_regfile = rdSrc ? rd_addr : instr[7:4];
    // Tx_data already selects acc on MMULSW and Rd on scalar operations.
    assign A_value = aluASrc ? {8'b0, addr_offset} : Tx_data;
    assign B_value = aluBSrc ? {8'b0, instr[3:0]} : rs_data;
    assign Tx_data = tx_data_sel ? ALU_acc : rd_data;

    assign WD_regfile = (ALU_value & {12{wd_select[0]}}) |
                        (Mem_data & {12{wd_select[1]}}) |
                        ({2'b00, instr[7:0], 2'b00} & {12{wd_select[2]}}) |
                        ({rd_data[11], rd_data[11:1]} & {12{wd_select[3]}});

    assign sram_addr = Addrsrc ? ALU_value[9:0] : {1'b0, PC};

    always_ff @(posedge clk) begin
        if (!rst_n) begin
            instr <= '0;
            PC    <= '0;
        end else if (instr_en) begin
            instr <= Mem_data;
            PC    <= sram_addr[8:0] + 9'd1;
        end
    end
endmodule
