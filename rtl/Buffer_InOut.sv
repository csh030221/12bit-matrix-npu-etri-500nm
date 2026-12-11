// Drive the shared bus only during the local output phase.
module Buffer_InOut (
    input  wire        drive,
    input  wire [11:0] DATA,
    output wire [11:0] IMM,
    inout  wire [11:0] SRAM_Bus
);
    assign SRAM_Bus = drive ? DATA : 12'bz;
    assign IMM = SRAM_Bus;
endmodule
