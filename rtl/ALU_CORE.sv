module ALU_CORE (
    input  logic        clk,
    input  logic [11:0] A_value, B_value,
    input  logic [5:0]  mul_rd,
    input  logic [1:0]  aluOp,
    output logic [11:0] ALU_value, ALU_acc
);
    logic [11:0] product, addend_b;

    // B_value is Rs during both MAC cycles. Rd bypasses the shared
    // Tx_data mux so the multiplier still receives the original operand.
    MUL m_0 (.a(mul_rd), .b(B_value[5:0]), .p(product));

    // MAC uses acc + product. Scalar subtraction keeps Rd on the A port.
    // CORE selects the address offset on A during a matrix store.
    assign addend_b = aluOp[1] ? product : B_value;
    ADDER a_0 (.A(A_value), .B(addend_b), .Cin(aluOp[0]), .Sum(ALU_value));

    always_ff @(posedge clk) begin
        if (aluOp[1])
            ALU_acc <= ALU_value;
        else
            ALU_acc <= '0;
    end
endmodule
