import top_pkg::*;

module REGFILE (
    input  logic                 clk,
    input  logic [3:0]           rs_regfile,
    input  logic                 regwrite,
    input  logic [3:0]           rd_regfile,
    input  logic [INT_WIDTH-1:0] WD_regfile,
    output logic [INT_WIDTH-1:0] rs_data,
    output logic [INT_WIDTH-1:0] rd_data
);
    logic [INT_WIDTH-1:0] rf [1:10];
    wire [10:1] rd_sel, rs_sel;
    wire [INT_WIDTH-1:0] rd_value, rs_value;

    // Decode each word once per port. Rd read and write share the select.
    genvar w, b, i;
    generate
    for (w = 1; w <= 10; w = w + 1) begin : gen_word
        localparam logic [3:0] ADDR = w;
        assign rd_sel[w] = (rd_regfile == ADDR);
        assign rs_sel[w] = (rs_regfile == ADDR);
        always_ff @(posedge clk) begin
            if (regwrite && rd_sel[w])
                rf[w] <= WD_regfile;
        end
    end

    for (b = 0; b < INT_WIDTH; b = b + 1) begin : gen_read_bit
        wire [10:1] column;
        for (i = 1; i <= 10; i = i + 1) begin : gen_column
            assign column[i] = rf[i][b];
        end
        assign rd_value[b] = |(rd_sel & column);
        assign rs_value[b] = |(rs_sel & column);
    end
    endgenerate

    // x0 has no selected word. Invalid or unknown addresses read as X.
    function automatic bus_t read_value(input logic [3:0] addr, input bus_t value);
        case (addr)
            4'd0, 4'd1, 4'd2, 4'd3, 4'd4, 4'd5, 4'd6, 4'd7, 4'd8,
            4'd9, 4'd10: read_value = value;
            default: read_value = 'x;
        endcase
    endfunction
    assign rd_data = read_value(rd_regfile, rd_value);
    assign rs_data = read_value(rs_regfile, rs_value);
endmodule
