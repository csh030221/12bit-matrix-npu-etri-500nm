// Shared instruction/data SRAM interface. The CPU owns the bus when inout_sw is high.
module top_cpu (
    input  wire clk, rst_n,
    inout  wire [11:0] data_bus,
    output wire [9:0] sram_addr,
    output wire memwrite, inout_sw
);
    wire [11:0] data_in, data_out;

    top_cpu_synth cpu (
        .clk(clk), .rst_n(rst_n), .data_in(data_in), .data_out(data_out),
        .sram_addr(sram_addr), .memwrite(memwrite), .inout_sw(inout_sw)
    );
    Buffer_InOut bus_io (
        .drive(inout_sw), .DATA(data_out), .IMM(data_in), .SRAM_Bus(data_bus)
    );
endmodule
