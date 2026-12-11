"""Generate two tiled 8x8 workloads and independent integer reference results."""
from pathlib import Path
import random
import sys

# ===== 하드웨어 제약 (rtl/MUL.sv, 12비트 데이터 경로) ======================
MUL_MIN, MUL_MAX = -32, 31          # 곱셈기 피연산자 (6비트 부호 있음)
DATA_MIN, DATA_MAX = -2048, 2047    # 12비트 부호 있음

# ===== 메모리 맵 (코드와 주소 표가 이 배치를 가정함) =======================
W_BASE, X_BASE, C_BASE, B_BASE, Y_BASE = 0x100, 0x140, 0x180, 0x1C0, 0x200
T_BASE = 0x240                      # 임시 부분곱 T0~T3 (0x240~0x24F)
TABLE_BASE = 0x250                  # 주소 표 (0x250~0x310)
LOOP_PC = 0x002
POISON = 0x555                      # 결과 영역 초기값: 0 결과도 실제로 써야 통과

CODE = (Path(__file__).parent / "programs" / "fc8x8.s").read_text(encoding="utf-8")

# ===== 사례 데이터 ========================================================
def toeplitz_edge_replicate(kernel):
    """3탭 커널을 8x8 행렬로 펼침. 범위 밖 이웃은 가장자리 채널로 대체."""
    w = [[0] * 8 for _ in range(8)]
    for r in range(8):
        for d, k in zip((-1, 0, 1), kernel):
            w[r][min(7, max(0, r + d))] += k
    return w


def case_dense_int():
    """양자화 FC 레이어: Y = (W*X + bias) >> 2.
    W: 출력 뉴런 8개 x 입력 특징 8개, X: 입력 특징 8개 x 샘플 8개 (배치).
    값은 -12~12 정수 (8개 곱의 누적이 12비트를 넘지 않도록)."""
    rng = random.Random(2026)
    w = [[rng.randint(-12, 12) for _ in range(8)] for _ in range(8)]
    x = [[rng.randint(-12, 12) for _ in range(8)] for _ in range(8)]
    bias = [rng.randint(-40, 40) for _ in range(8)]
    c = [[bias[r]] * 8 for r in range(8)]          # 출력 뉴런별 바이어스
    b = [[0] * 8 for _ in range(8)]
    return dict(
        title="양자화 FC(Dense) 레이어: Y = (W*X + bias) / 4",
        rows="출력 뉴런 0~7", cols="샘플 0~7",
        W=w, X=x, C=c, B=b,
    )


def case_smoothing():
    """8채널 센서 스무딩."""
    x_cols_tiles = {  # X 블록 (행 우선 4원소)
        (0, 0): [0, 5, 3, 9], (0, 1): [10, 15, 15, 21], (0, 2): [20, 25, 27, 1], (0, 3): [30, 3, 7, 13],
        (1, 0): [6, 13, 9, 17], (1, 1): [20, 27, 25, 1], (1, 2): [2, 9, 9, 17], (1, 3): [16, 23, 25, 1],
        (2, 0): [12, 21, 15, 25], (2, 1): [30, 7, 3, 13], (2, 2): [16, 25, 23, 1], (2, 3): [2, 11, 11, 21],
        (3, 0): [18, 29, 21, 1], (3, 1): [8, 19, 13, 25], (3, 2): [30, 9, 5, 17], (3, 3): [20, 31, 29, 9],
    }
    x = from_tiles(x_cols_tiles)
    c = [[2 * (r // 2) + 2 + (r % 2)] * 8 for r in range(8)]      # 2,3,4,5,6,7,8,9
    b = [[4 * (r // 2) + 24 + 2 * (r % 2)] * 8 for r in range(8)]  # 24,26,28,30,32,34,36,38
    return dict(
        title="8채널 센서 스무딩: Y = ([1,2,1]*X + C - B) / 4",
        rows="채널 0~7", cols="샘플 0~7",
        W=toeplitz_edge_replicate((1, 2, 1)), X=x, C=c, B=b,
    )


CASES = {
    "dense_int": case_dense_int,
    "smoothing": case_smoothing,
}


# ===== 행렬 <-> 메모리 배치 ===============================================
def to_tiles(m):
    """8x8 행렬 -> 64워드: 2x2 블록을 블록 행 우선, 블록 안은 행 우선."""
    out = []
    for ti in range(4):
        for tj in range(4):
            out += [m[2 * ti][2 * tj], m[2 * ti][2 * tj + 1], m[2 * ti + 1][2 * tj], m[2 * ti + 1][2 * tj + 1]]
    return out


def from_tiles(tiles):
    m = [[0] * 8 for _ in range(8)]
    for (ti, tj), v in tiles.items():
        m[2 * ti][2 * tj], m[2 * ti][2 * tj + 1], m[2 * ti + 1][2 * tj], m[2 * ti + 1][2 * tj + 1] = v
    return m


def tile_addr(base, ti, tj):
    return base + 4 * (4 * ti + tj)


def address_table():
    """출력 블록 16개 x (W/X 4쌍, C, B, Y, 다음 PC) + 맨 앞 시작 위치 1워드."""
    words = [TABLE_BASE + 1]
    for ti in range(4):
        for tj in range(4):
            for k in range(4):
                words += [tile_addr(W_BASE, ti, k), tile_addr(X_BASE, k, tj)]
            last = (ti, tj) == (3, 3)
            words += [tile_addr(C_BASE, ti, tj), tile_addr(B_BASE, ti, tj),
                      tile_addr(Y_BASE, ti, tj), 0 if last else LOOP_PC]
    return words


# ===== 정답 및 범위 검사 =================================================
def golden(case):
    w, x, c, b = case["W"], case["X"], case["C"], case["B"]
    return [[(sum(w[r][k] * x[k][col] for k in range(8)) + c[r][col] - b[r][col]) // 4
             for col in range(8)] for r in range(8)]


def check_ranges(name, case):
    """칩의 계산 순서대로 중간값을 따라가며 하드웨어 범위를 검사."""
    w, x, c, b = case["W"], case["X"], case["C"], case["B"]
    for label, m in (("W", w), ("X", x)):
        for row in m:
            for v in row:
                if not MUL_MIN <= v <= MUL_MAX:
                    sys.exit(f"[{name}] {label} 값 {v} 가 곱셈기 입력 범위({MUL_MIN}~{MUL_MAX}) 밖")
    for label, m in (("C", c), ("B", b)):
        for row in m:
            for v in row:
                if not DATA_MIN <= v <= DATA_MAX:
                    sys.exit(f"[{name}] {label} 값 {v} 가 12비트 범위 밖")
    worst = 0
    for r in range(8):
        for col in range(8):
            acc = 0
            for k in range(4):  # 부분곱 T_k (MMULSW: 곱 2개의 합) -> MADD 누적
                part = w[r][2 * k] * x[2 * k][col] + w[r][2 * k + 1] * x[2 * k + 1][col]
                acc += part
                for v in (part, acc):
                    worst = max(worst, abs(v))
                    if not DATA_MIN <= v <= DATA_MAX:
                        sys.exit(f"[{name}] Y[{r},{col}] 계산 중 12비트 오버플로우 ({v})")
            for v in (acc + c[r][col], acc + c[r][col] - b[r][col]):
                worst = max(worst, abs(v))
                if not DATA_MIN <= v <= DATA_MAX:
                    sys.exit(f"[{name}] Y[{r},{col}] 보정 중 12비트 오버플로우 ({v})")
    return worst


# ===== 생성 ===============================================================
def make_asm(name, case, table):
    lines = [
        "// =========================================================",
        f"// 8x8 행렬 연산 사례: {name}",
        f"// {case['title']}",
        "// 이 파일은 software/fc8x8.py 가 생성함. 직접 고치지 말고 생성기를 수정할 것.",
        "// 코드(.TEXT)와 주소 표는 모든 사례가 같고, W, X, C, B 데이터만 다르다.",
        "//   W 0x100 | X 0x140 | C 0x180 | B 0x1C0 | Y 0x200 | T0~T3 0x240 | 주소 표 0x250~0x310",
        "//   8x8 행렬은 2x2 블록 순서(블록 행 우선)로 저장, 블록 안은 행 우선",
        "// =========================================================",
        "",
        CODE.rstrip(),
        "",
        ".DATA",
    ]
    for base, label in ((W_BASE, "W"), (X_BASE, "X"), (C_BASE, "C"), (B_BASE, "B")):
        words = to_tiles(case[label])
        lines += ["", f".ORG 0x{base:03X}"]
        for i in range(16):
            lines.append(f"    // {label}[{i // 4},{i % 4}]")
            lines += [f"    {v}" for v in words[4 * i:4 * i + 4]]
    lines += ["", f".ORG 0x{Y_BASE:03X}", "    // 결과 영역 초기값 (0x555): 칩이 실제로 써야 정답과 일치"]
    lines += [f"    0x{POISON:03X}"] * 64
    lines += ["", f".ORG 0x{TABLE_BASE:03X}", f"    0x{table[0]:03X}  // 첫 블록 위치"]
    for blk in range(16):
        ti, tj = divmod(blk, 4)
        lines.append(f"    // Y[{ti},{tj}]: W/X 4쌍, C, B, Y, 다음 PC")
        lines += [f"    0x{v:03X}" for v in table[1 + 12 * blk:1 + 12 * blk + 12]]
    return "\n".join(lines) + "\n"
