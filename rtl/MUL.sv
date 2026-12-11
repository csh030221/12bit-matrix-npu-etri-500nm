module MUL (
    input  logic signed [5:0]  a,
    input  logic signed [5:0]  b,
    output logic signed [11:0] p
);

    wire [5:0] pp [0:5];

    wire [11:0] row0, row1;
    wire [11:2] carry;

    // Each compressor stores {carry, sum} in a two-bit wire.
    wire [1:0] d0, d1, d2, d3, d4, d5;
    wire [1:0] d6, d7, d8, d9, d10, d11;
    wire [1:0] d12, d13, d14, d15;
    wire [1:0] d16, d17, d18, d19;

    // 1. Signed Baugh-Wooley 부분곱 생성
    for (genvar j = 0; j < 6; j = j + 1) begin : rows
        for (genvar i = 0; i < 6; i = i + 1) begin : bits_pp

            if ((i == 5) != (j == 5))
                assign pp[j][i] = ~(a[i] & b[j]);
            else
                assign pp[j][i] = a[i] & b[j];

        end
    end

    // 2. Dadda 압축: 열 높이 최대 4
    assign d0 = {1'b0, pp[0][4]} + {1'b0, pp[1][3]};
    assign d1 = {1'b0, pp[0][5]} + {1'b0, pp[1][4]} + pp[2][3];
    assign d2 = {1'b0, pp[3][2]} + {1'b0, pp[4][1]};
    assign d3 = {1'b0, pp[1][5]} + {1'b0, pp[2][4]} + pp[3][3];

    // 비트 6의 부호 보정 상수 1을 포함한 연산
    assign d4[0] = pp[4][2] ~^ pp[5][1];
    assign d4[1] = pp[4][2] | pp[5][1];
    assign d5 = {1'b0, pp[2][5]} + {1'b0, pp[3][4]} + pp[4][3];

    // 3. Dadda 압축: 열 높이 최대 3
    assign d6 = {1'b0, pp[0][3]} + {1'b0, pp[1][2]};
    assign d7 = {1'b0, d0[0]} + {1'b0, pp[2][2]} + pp[3][1];
    assign d8 = {1'b0, d0[1]} + {1'b0, d1[0]} + d2[0];
    assign d9 = {1'b0, d1[1]} + {1'b0, d2[1]} + d3[0];
    assign d10 = {1'b0, d3[1]} + {1'b0, d4[1]} + d5[0];
    assign d11 = {1'b0, d5[1]} + {1'b0, pp[3][5]} + pp[4][4];

    // 4. Dadda 압축: 열 높이 최대 2
    assign d12 = {1'b0, pp[0][2]} + {1'b0, pp[1][1]};
    assign d13 = {1'b0, d6[0]} + {1'b0, pp[2][1]} + pp[3][0];
    assign d14 = {1'b0, d6[1]} + {1'b0, d7[0]} + pp[4][0];
    assign d15 = {1'b0, d7[1]} + {1'b0, d8[0]} + pp[5][0];
    assign d16 = {1'b0, d8[1]} + {1'b0, d9[0]} + d4[0];
    assign d17 = {1'b0, d9[1]} + {1'b0, d10[0]} + pp[5][2];
    assign d18 = {1'b0, d10[1]} + {1'b0, d11[0]} + pp[5][3];
    assign d19 = {1'b0, d11[1]} + {1'b0, pp[4][5]} + pp[5][4];

    // 5. 최종 두 줄 구성
    assign row0 = {
        1'b1,
        d19[1], d18[1], d17[1], d16[1],
        d15[1], d14[1], d13[1], d12[1],
        d12[0], pp[0][1], pp[0][0]
    };

    assign row1 = {
        1'b0, pp[5][5],
        d19[0], d18[0], d17[0], d16[0],
        d15[0], d14[0], d13[0],
        pp[2][0], pp[1][0], 1'b0
    };

    // 6. 최종 합산
    assign p[0] = row0[0];

    assign {carry[2], p[1]} = {1'b0, row0[1]} + {1'b0, row1[1]};

    for (genvar k = 2; k < 11; k = k + 1) begin : final_carry

        assign {carry[k+1], p[k]} = {1'b0, row0[k]} + {1'b0, row1[k]} + carry[k];

    end

    // row0[11]의 보정 상수 1을 반영
    assign p[11] = row1[11] ~^ carry[11];

endmodule
