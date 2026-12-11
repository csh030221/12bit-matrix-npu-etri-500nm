// Functional SRAM model and transaction scoreboard. One invocation per program.
`timescale 1ns/1ps
module tb_cpu;
    `include "tb/timing.svh"
    reg clk = 0, rst_n = 0;
    wire [11:0] data_bus;
    wire [9:0] sram_addr;
    wire memwrite, inout_sw;
    top_cpu dut (.*);

    reg [11:0] memory [0:1023], expected [0:1023];
    reg [21:0] transactions [0:1023];
    reg [12:0] registers [1:10];
    integer count, final_pc, writes = 0, cycles = 0;
    integer i;
    always #(PERIOD_NS / 2.0) clk = ~clk;
    assign data_bus = inout_sw ? 12'bz : memory[sram_addr];

    always @(posedge clk) begin
        if (rst_n) begin
            cycles = cycles + 1;
            if (cycles > 10000) $fatal(1, "HALT timeout");
            if (^{memwrite, inout_sw} === 1'bx) $fatal(1, "Unknown bus control");
            if (memwrite) begin
                if (!inout_sw || ^{sram_addr, data_bus} === 1'bx)
                    $fatal(1, "Invalid bus during write %0d", writes);
                if (writes >= count || {sram_addr, data_bus} !== transactions[writes])
                    $fatal(1, "Write %0d: got %03h=%03h, expected %03h=%03h",
                        writes, sram_addr, data_bus, transactions[writes][21:12],
                        transactions[writes][11:0]);
                memory[sram_addr] <= data_bus;
                writes = writes + 1;
            end
        end
    end

    initial begin
        if (!$value$plusargs("COUNT=%d", count) || count < 1 || count > 1024)
            $fatal(1, "Invalid write count");
        if (!$value$plusargs("PC=%d", final_pc)) $fatal(1, "Missing final PC");
        $readmemh("firmware.hex", memory);
        $readmemh("memory.hex", expected);
        $readmemh("writes.hex", transactions, 0, count-1);
        $readmemh("regs.hex", registers);
        if ($test$plusargs("waves")) begin
            $dumpfile("wave.vcd");
            $dumpvars(0, tb_cpu);
        end
        repeat (4) @(negedge clk);
        rst_n = 1;
        while (dut.cpu.core.instr !== 12'hf00) @(negedge clk);
        repeat (4) begin
            @(negedge clk);
            if (dut.cpu.core.PC !== final_pc[8:0] || dut.cpu.core.instr !== 12'hf00 ||
                {dut.cpu.regwrite, memwrite, inout_sw} !== 3'b000)
                $fatal(1, "Unstable HALT or incorrect PC");
        end
        if (writes != count) $fatal(1, "Expected %0d writes, got %0d", count, writes);
        for (i = 0; i < 1024; i = i + 1)
            if (^memory[i] === 1'bx || memory[i] !== expected[i])
                $fatal(1, "SRAM[%03h] got %03h, expected %03h", i, memory[i], expected[i]);
        for (i = 1; i <= 10; i = i + 1)
            if (^registers[i] === 1'bx ||
                (registers[i][12] && dut.cpu.regfile.rf[i] !== registers[i][11:0]))
                $fatal(1, "Register x%0d mismatch", i);
        $display("PASS: %0d writes, 1024 SRAM words, registers and HALT", writes);
        $finish;
    end
endmodule
