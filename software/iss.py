#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
12-bit Custom NPU Functional Verifier & Instruction Set Simulator (ISS)
Assembly input and instruction-level reference for the RTL regression.
"""

import re


class NPUVerifier:
    def __init__(self, trace=True, max_steps=5000):
        # 1024-word SRAM (12-bit each)
        self.sram = [0] * 1024
        self.writes = []  # Ordered (word address, data) pairs for the RTL scoreboard.

        # 16개 레지스터 (x0 ~ x15)
        self.rf = [0] * 16
        # 비리셋(Non-reset) 하드웨어 특성 검증: x0만 초기 유효(True), 나머지는 미초기화(False)
        self.rf_valid = [False] * 16
        self.rf_valid[0] = True  # x0는 하드웨어 제로 레지스터

        self.pc = 0
        self.halted = False
        self.trace = trace
        self.max_steps = max_steps

        # 검증 통계 및 경고 로그
        self.step_count = 0
        self.warnings = []
        self.errors = []

    # ---------------------------------------------------------
    # 12비트 및 6비트 2의 보수(Signed) 변환 유틸리티
    # ---------------------------------------------------------
    @staticmethod
    def to_signed12(val):
        val &= 0xFFF
        return val - 0x1000 if (val & 0x800) else val

    @staticmethod
    def to_unsigned12(val):
        return val & 0xFFF

    @staticmethod
    def to_signed6(val):
        """하드웨어 6-bit Signed 곱셈기 입력 모사 (하위 6비트만 추출 후 부호 확장)"""
        val &= 0x3F
        return val - 0x40 if (val & 0x20) else val

    def log_warning(self, msg):
        warn_str = f"[Step {self.step_count:03d} | PC 0x{self.pc:03X}]  WARNING: {msg}"
        self.warnings.append(warn_str)
        if self.trace:
            print(f"  \033[93m{warn_str}\033[0m")

    def log_error(self, msg):
        err_str = f"[Step {self.step_count:03d} | PC 0x{self.pc:03X}]  ERROR: {msg}"
        self.errors.append(err_str)
        if self.trace:
            print(f"  \033[91m{err_str}\033[0m")

    # ---------------------------------------------------------
    # 레지스터 읽기/쓰기 (비리셋 X-State 및 x0 보호 검증)
    # ---------------------------------------------------------
    def read_reg(self, idx):
        if idx == 0:
            return 0
        if not self.rf_valid[idx]:
            self.log_error(f"비리셋 레지스터 'x{idx}'가 초기화되기 전에 읽혔습니다! (실제 하드웨어에서는 X-state 전파)")
        return self.to_signed12(self.rf[idx])

    def write_reg(self, idx, val, check_overflow=True, op_name=""):
        if idx == 0:
            self.log_warning(f"제로 레지스터(x0)에 쓰기 시도됨 ({op_name}). 하드웨어에서 무시됩니다.")
            return

        if check_overflow and (val < -2048 or val > 2047):
            wrapped = self.to_signed12(val)
            self.log_warning(
                f"[{op_name}] 12-bit 오버플로우 발생! 실제 계산값({val}) -> 하드웨어 저장값({wrapped}, 0x{self.to_unsigned12(val):03X}). "
                f"연산 전 SRAI 사전 양자화를 권장합니다."
            )

        self.rf[idx] = self.to_unsigned12(val)
        self.rf_valid[idx] = True

    # ---------------------------------------------------------
    # 1. 어셈블러 파서 (.s 파일 로드 시 작동)
    # ---------------------------------------------------------
    def parse_reg(self, token):
        token = token.strip().lower()
        if not token.startswith('x'):
            raise ValueError(f"유효하지 않은 레지스터 표기: {token}")
        reg_num = int(token[1:])
        if not (0 <= reg_num <= 10):
            raise ValueError(f"레지스터 범위 초과 (x0~x10): {token}")
        return reg_num

    def parse_imm(self, token):
        token = token.strip().lower()
        return int(token, 16) if token.startswith(('0x', '-0x')) else (int(token, 2) if token.startswith(('0b', '-0b')) else int(token, 10))

    def load_s_file(self, filepath):
        curr_addr = 0
        mode = ".TEXT"

        op_map = {
            "ADD": 0x0, "SUB": 0x1, "LW": 0x2, "SW": 0x3,
            "BNEZ": 0x4, "ADDI": 0x5, "SRAI": 0x6, "LIM": 0x7, "HALT": 0xF
        }
        mat_map = {
            "MADD": 0b000, "MSUB": 0b001, "MMULSW": 0b010,
            "MLWX1": 0b101, "MLWX2": 0b100, "MSWX1": 0b110, "MSWX2": 0b111
        }

        with open(filepath, 'r', encoding='utf-8') as f:
            for line_no, raw_line in enumerate(f, 1):
                # 주석 제거 (//, #, ;)
                line = re.split(r'//|#|;', raw_line)[0].strip()
                if not line:
                    continue

                upper_line = line.upper()
                if upper_line.startswith(".TEXT"):
                    mode = ".TEXT"
                    continue
                elif upper_line.startswith(".DATA"):
                    mode = ".DATA"
                    continue
                elif upper_line.startswith(".ORG") or upper_line.startswith("ORG"):
                    parts = line.split()
                    curr_addr = self.parse_imm(parts[1])
                    if not 0 <= curr_addr < 1024:
                        raise ValueError(f"Line {line_no}: invalid SRAM address")
                    continue

                # .DATA 섹션이거나 숫자 상수만 적힌 라인 처리 (한 줄에 여러 데이터 허용)
                tokens = [t for t in re.split(r'[,\s]+', line) if t]
                first_tok = tokens[0].upper()

                if mode == ".DATA" and first_tok not in op_map and first_tok != "MAT" and first_tok not in mat_map:
                    for tok in tokens:
                        val = self.parse_imm(tok)
                        self.sram[curr_addr] = self.to_unsigned12(val)
                        curr_addr += 1
                    continue

                # 명령어 인코딩
                inst = 0
                if first_tok in ("ADD", "SUB", "LW", "SW", "BNEZ"):
                    rd = self.parse_reg(tokens[1])
                    rs = self.parse_reg(tokens[2])
                    inst = (op_map[first_tok] << 8) | (rd << 4) | rs

                elif first_tok == "ADDI":
                    rd = self.parse_reg(tokens[1])
                    imm4 = self.parse_imm(tokens[2])
                    if not 0 <= imm4 <= 15:
                        raise ValueError(f"Line {line_no}: ADDI requires an immediate in 0..15")
                    inst = (0x5 << 8) | (rd << 4) | imm4

                elif first_tok == "SRAI":
                    rd = self.parse_reg(tokens[1])
                    if len(tokens) >= 3 and self.parse_imm(tokens[2]) != 1:
                        print(f"[Line {line_no}]  주의: SRAI는 하드웨어상 1비트 고정 시프트입니다 (입력값 {tokens[2]} 무시됨).")
                    inst = (0x6 << 8) | (rd << 4) | 0x1

                elif first_tok == "LIM":
                    # 'LIM 0x14' 또는 'LIM x10, 0x14' 모두 호환
                    if len(tokens) == 3 and tokens[1].lower() == "x10":
                        imm8 = self.parse_imm(tokens[2])
                    elif len(tokens) == 2:
                        imm8 = self.parse_imm(tokens[1])
                    else:
                        raise ValueError(f"[Line {line_no}] LIM 문법 오류 (LIM Imm8 형식 사용): {line}")
                    if not (-128 <= imm8 <= 0xFF):
                        raise ValueError(f"[Line {line_no}] LIM 8비트 즉치값 범위 초과: {imm8}")
                    inst = (0x7 << 8) | (imm8 & 0xFF)

                elif first_tok == "MAT" or first_tok in mat_map:
                    # 'MAT MMULSW x9' 또는 'MMULSW x9' 모두 호환
                    sub_op = tokens[1].upper() if first_tok == "MAT" else first_tok
                    arg_idx = 2 if first_tok == "MAT" else 1
                    funct = mat_map[sub_op]
                    rs = 0
                    if sub_op not in ("MADD", "MSUB"):
                        rs = self.parse_reg(tokens[arg_idx]) if len(tokens) > arg_idx else 10
                    inst = (0x8 << 8) | (funct << 4) | rs

                elif first_tok == "HALT":
                    inst = 0xF00

                else:
                    # .TEXT 중간에 상수가 배치된 경우
                    val = self.parse_imm(tokens[0])
                    inst = self.to_unsigned12(val)

                self.sram[curr_addr] = inst & 0xFFF
                curr_addr += 1

    # ---------------------------------------------------------
    # 2. 명령어 역어셈블 및 단일 스텝 실행기
    # ---------------------------------------------------------
    def step(self):
        if self.halted:
            return False
        if not (0 <= self.pc < 1024):
            self.log_error(f"PC 주소가 SRAM 범위를 벗어났습니다: 0x{self.pc:03X}")
            self.halted = True
            return False

        inst = self.sram[self.pc]
        opcode = (inst >> 8) & 0xF
        rd = (inst >> 4) & 0xF
        rs = inst & 0xF
        imm8 = inst & 0xFF
        # The sequential PC wraps after 512 words. A taken branch directly
        # selects the full SRAM address for one fetch before PC increments.
        next_pc = (self.pc + 1) & 0x1FF
        trace_msg = ""

        if opcode == 0x0:  # ADD
            v_rd = self.read_reg(rd)
            v_rs = self.read_reg(rs)
            res = v_rd + v_rs
            self.write_reg(rd, res, op_name="ADD")
            trace_msg = f"ADD  x{rd}, x{rs:<2}      | x{rd} <= {v_rd} + {v_rs} = {self.to_signed12(res)} (0x{self.rf[rd]:03X})"

        elif opcode == 0x1:  # SUB
            v_rd = self.read_reg(rd)
            v_rs = self.read_reg(rs)
            res = v_rd - v_rs
            self.write_reg(rd, res, op_name="SUB")
            trace_msg = f"SUB  x{rd}, x{rs:<2}      | x{rd} <= {v_rd} - {v_rs} = {self.to_signed12(res)} (0x{self.rf[rd]:03X})"


        elif opcode == 0x2:  # LW
            addr = self.read_reg(rs) & 0x3FF
            val = self.to_signed12(self.sram[addr])
            self.write_reg(rd, val, check_overflow=False, op_name="LW")
            trace_msg = f"LW   x{rd}, x{rs:<2}      | x{rd} <= SRAM[0x{addr:03X}] = {val} (0x{self.rf[rd]:03X})"

        elif opcode == 0x3:  # SW
            val = self.read_reg(rd)
            addr = self.read_reg(rs) & 0x3FF
            self.sram[addr] = self.to_unsigned12(val)
            self.writes.append((addr, self.sram[addr]))
            trace_msg = f"SW   x{rd}, x{rs:<2}      | SRAM[0x{addr:03X}] <= x{rd} ({val}, 0x{self.sram[addr]:03X})"

        elif opcode == 0x4:  # BNEZ (Rd != 0 이면 Rs 주소로 분기)
            cond = self.read_reg(rd)
            target = self.read_reg(rs) & 0x3FF
            taken = (cond != 0)
            if taken:
                next_pc = target
            trace_msg = f"BNEZ x{rd}, x{rs:<2}      | x{rd}=={cond} ({'!=0' if taken else '==0'}) -> {'JUMP to 0x{:03X}'.format(target) if taken else 'NOT TAKEN'}"

        elif opcode == 0x5:  # ADDI
            v_rd = self.read_reg(rd)
            imm4 = rs  # CORE zero-extends the low nibble.
            res = v_rd + imm4
            self.write_reg(rd, res, op_name="ADDI")
            trace_msg = f"ADDI x{rd}, {imm4:<2}      | x{rd} <= {v_rd} + {imm4} = {self.to_signed12(res)} (0x{self.rf[rd]:03X})"

        elif opcode == 0x6:  # SRAI (1-bit fixed arithmetic shift)
            v_rd = self.read_reg(rd)
            res = v_rd >> 1
            self.write_reg(rd, res, check_overflow=False, op_name="SRAI")
            trace_msg = f"SRAI x{rd}          | x{rd} <= {v_rd} >>> 1 = {res} (0x{self.rf[rd]:03X})"

        elif opcode == 0x7:  # LIM (x10 = Imm8 << 2)
            shifted_val = (imm8 << 2) & 0xFFF
            self.write_reg(10, self.to_signed12(shifted_val), check_overflow=False, op_name="LIM")
            trace_msg = f"LIM  0x{imm8:02X}        | x10 <= (0x{imm8:02X} << 2) = 0x{shifted_val:03X} ({self.to_signed12(shifted_val)})"

        elif opcode == 0x8:  # MAT Group
            funct = (inst >> 4) & 0x7
            if funct == 0b000:  # MADD
                for i in range(4):
                    res = self.read_reg(1 + i) + self.read_reg(5 + i)
                    self.write_reg(1 + i, res, op_name="MADD")
                trace_msg = f"MAT MADD         | X1(x1~x4) <= X1 + X2"

            elif funct == 0b001:  # MSUB
                for i in range(4):
                    res = self.read_reg(1 + i) - self.read_reg(5 + i)
                    self.write_reg(1 + i, res, op_name="MSUB")
                trace_msg = f"MAT MSUB         | X1(x1~x4) <= X1 - X2"

            elif funct == 0b010:  # MMULSW Rs (6-bit Signed 입력 -> 12-bit 출력 하드웨어 모사)
                base = self.read_reg(rs) & 0x3FF

                # 1. 12비트 레지스터 원본 값 읽기 및 6비트 입력 범위(-32 ~ +31) 초과 여부 검사
                raw_x = [self.read_reg(i) for i in range(1, 9)]
                for idx_r, val_12 in enumerate(raw_x, 1):
                    if val_12 < -32 or val_12 > 31:
                        val_6 = self.to_signed6(val_12)
                        self.log_warning(
                            f"[MMULSW 입력 절삭] x{idx_r}의 값({val_12})이 6-bit Signed 범위(-32~31)를 벗어났습니다! "
                            f"하드웨어 곱셈기에는 하위 6비트만 잘려 '{val_6}'(으)로 입력됩니다. (SRAI 사전 양자화 필요)"
                        )

                # 2. 하드웨어와 동일하게 하위 6비트(Signed 6-bit)만 추출하여 곱셈기 입력으로 사용
                a00, a01, a10, a11 = [self.to_signed6(v) for v in raw_x[0:4]]
                b00, b01, b10, b11 = [self.to_signed6(v) for v in raw_x[4:8]]

                # 3. 6-bit x 6-bit -> 12-bit 곱셈 수행 (범위: -992 ~ +1024)
                prods = [
                    (a00 * b00, a01 * b10, "C00"),
                    (a00 * b01, a01 * b11, "C01"),
                    (a10 * b00, a11 * b10, "C10"),
                    (a10 * b01, a11 * b11, "C11")
                ]
                results = []
                for idx, (p1, p2, label) in enumerate(prods):
                    # 6비트 곱셈 결과(p1, p2)는 항상 12비트 범위 내에 들어오므로 바로 12비트 누산 수행
                    mac = p1 + p2
                    # 단, -32 * -32 = +1024가 두 번 더해질 경우(1024 + 1024 = 2048) 12비트 양수 최대치(2047) 초과 가능
                    if mac < -2048 or mac > 2047:
                        self.log_warning(
                            f"[MMULSW {label}] MAC 누산 단계에서 12-bit 오버플로우 발생! "
                            f"계산값({mac}) -> 하드웨어 저장값({self.to_signed12(mac)})"
                        )
                    target_addr = (base + idx) & 0x3FF
                    self.sram[target_addr] = self.to_unsigned12(mac)
                    self.writes.append((target_addr, self.sram[target_addr]))
                    results.append(self.to_signed12(mac))

                trace_msg = f"MAT MMULSW x{rs:<2}   | SRAM[0x{base:03X}..0x{base+3:03X}] <= {results}"

            elif funct == 0b101:  # MLWX1 Rs
                base = self.read_reg(rs) & 0x3FF
                vals = []
                for i in range(4):
                    v = self.to_signed12(self.sram[(base + i) & 0x3FF])
                    self.write_reg(1 + i, v, check_overflow=False, op_name="MLWX1")
                    vals.append(v)
                trace_msg = f"MAT MLWX1 x{rs:<2}    | X1(x1~x4) <= SRAM[0x{base:03X}..0x{base+3:03X}] = {vals}"

            elif funct == 0b100:  # MLWX2 Rs
                base = self.read_reg(rs) & 0x3FF
                vals = []
                for i in range(4):
                    v = self.to_signed12(self.sram[(base + i) & 0x3FF])
                    self.write_reg(5 + i, v, check_overflow=False, op_name="MLWX2")
                    vals.append(v)
                trace_msg = f"MAT MLWX2 x{rs:<2}    | X2(x5~x8) <= SRAM[0x{base:03X}..0x{base+3:03X}] = {vals}"

            elif funct == 0b110:  # MSWX1 Rs
                base = self.read_reg(rs) & 0x3FF
                vals = []
                for i in range(4):
                    v = self.read_reg(1 + i)
                    addr = (base + i) & 0x3FF
                    self.sram[addr] = self.to_unsigned12(v)
                    self.writes.append((addr, self.sram[addr]))
                    vals.append(v)
                trace_msg = f"MAT MSWX1 x{rs:<2}    | SRAM[0x{base:03X}..0x{base+3:03X}] <= X1(x1~x4) {vals}"

            elif funct == 0b111:  # MSWX2 Rs
                base = self.read_reg(rs) & 0x3FF
                vals = []
                for i in range(4):
                    v = self.read_reg(5 + i)
                    addr = (base + i) & 0x3FF
                    self.sram[addr] = self.to_unsigned12(v)
                    self.writes.append((addr, self.sram[addr]))
                    vals.append(v)
                trace_msg = f"MAT MSWX2 x{rs:<2}    | SRAM[0x{base:03X}..0x{base+3:03X}] <= X2(x5~x8) {vals}"

            else:
                self.log_error(f"정의되지 않은 MAT funct 코드: 0b{funct:03b}")
                self.halted = True

        elif opcode == 0xF:  # HALT
            trace_msg = "HALT             | 시뮬레이션 정상 종료"
            self.halted = True

        else:
            self.log_error(f"정의되지 않은 Opcode: 0x{opcode:X} (명령어: 0x{inst:03X})")
            self.halted = True

        if self.trace:
            print(f"[{self.step_count:03d}] PC=0x{self.pc:03X} (0x{inst:03X}) : {trace_msg}")

        self.pc = next_pc
        self.step_count += 1
        return not self.halted

    def run(self):
        while not self.halted and self.step_count < self.max_steps:
            self.step()
        if not self.halted:
            self.log_error("HALT timeout")
        if self.errors:
            raise RuntimeError("\n".join(self.errors))
