`timescale 1ns/1ps
module tb_units;
    // Combinational DUTs have no clock. Allow one period per stimulus.
    `include "tb/timing.svh"
    reg signed [5:0] a, b;
    wire signed [11:0] p;
    reg [11:0] x, y, reference;
    reg sub, drive, external_drive;
    wire [11:0] sum, bus, sampled;
    integer i, j, k;

    MUL mul (.a(a), .b(b), .p(p));
    ADDER adder (.A(x), .B(y), .Cin(sub), .Sum(sum));
    Buffer_InOut io (.drive(drive), .DATA(x), .IMM(sampled), .SRAM_Bus(bus));
    assign bus = external_drive ? y : 12'bz;

    initial begin
        drive = 0;
        external_drive = 0;
        for (i = -32; i <= 31; i = i + 1)
            for (j = -32; j <= 31; j = j + 1) begin
                a = i;
                b = j;
                #(PERIOD_NS);
                if ($signed(p) !== i*j) $fatal(1, "MUL %0d * %0d = %0d", i, j, p);
            end
        for (i = 0; i < 4096; i = i + 1) begin
            x = i;
            for (j = 0; j < 5; j = j + 1) begin
                case (j)
                    0: y = 0;
                    1: y = 1;
                    2: y = 12'hfff;
                    3: y = ~x;
                    4: y = i * 109 + 37;
                endcase
                for (k = 0; k < 2; k = k + 1) begin
                    sub = k;
                    reference = sub ? x-y : x+y;
                    #(PERIOD_NS);
                    if (sum !== reference) $fatal(1, "ADD/SUB %h %h %b", x, y, sub);
                end
            end
            drive = 1;
            #(PERIOD_NS);
            if (bus !== x || sampled !== x) $fatal(1, "Bus output");
            drive = 0;
            #(PERIOD_NS);
            if (bus !== 12'bz || sampled !== 12'bz) $fatal(1, "Bus release");
            external_drive = 1;
            #(PERIOD_NS);
            if (sampled !== y) $fatal(1, "Bus input");
            external_drive = 0;
        end
        $display("PASS: 4096 signed products, 40960 add/sub checks, 4096 bus patterns");
        $finish;
    end
endmodule
