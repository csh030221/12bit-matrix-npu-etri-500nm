"""Reference input batches for the 4x4 light-direction classifier."""
from pathlib import Path

SOURCE = Path(__file__).parent / "programs" / "program_fc4x4_loop.s"

W_BASE, X_BASE, Y_BASE = 0x100, 0x110, 0x120
CASES = {
    "baseline": (None, [2,0,3,1]),
    "directions": ([[15,15,0,0],[0,0,15,15],[15,0,15,0],[0,15,0,15]], [0,1,2,3]),
    "low_light": ([[3,3,0,0],[0,0,3,3],[3,0,3,0],[0,3,0,3]], [0,1,2,3]),
    "ambiguous": ([[0,0,0,0],[15,15,15,15],[15,0,0,15],[0,15,15,0]], [4,4,4,4]),
}

def blocks(m):
    return [m[2*br+r][2*bc+c] for br in range(2) for bc in range(2)
            for r in range(2) for c in range(2)]

def matrix_from_memory(mem, base):
    matrix = []
    for r in range(4):
        row = []
        for c in range(4):
            offset = 4 * (2 * (r // 2) + c // 2) + 2 * (r % 2) + c % 2
            word = mem[base + offset]
            row.append(word - 4096 if word >= 2048 else word)
        matrix.append(row)
    return matrix


def make_asm(name):
    images, _ = CASES[name]
    overlay = [".DATA"]
    if images is not None:
        overlay += [f".ORG 0x{X_BASE:03X}", *map(str, blocks(list(zip(*images))))]
    overlay += [f".ORG 0x{Y_BASE:03X}"] + ["0x555"] * 16
    return SOURCE.read_text(encoding="utf-8") + "\n" + "\n".join(overlay) + "\n"


def golden(name, mem):
    w = matrix_from_memory(mem, W_BASE)
    x = matrix_from_memory(mem, X_BASE)
    y = [[sum(w[r][k] * x[k][c] for k in range(4)) for c in range(4)] for r in range(4)]
    for c, label in enumerate(CASES[name][1]):
        scores = [row[c] for row in y]
        winners = [i for i, score in enumerate(scores) if score == max(scores)]
        if (winners[0] if len(winners) == 1 else 4) != label:
            raise ValueError(f"{name}: unexpected class for sample {c}")
    return blocks(y)
