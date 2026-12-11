"""Assemble test programs and produce cycle-independent scoreboard inputs."""
from pathlib import Path

from . import fc8x8, light_sensor
from .iss import NPUVerifier

PROGRAMS = Path(__file__).parent / "programs"
CASES = ("isa", "edge", *light_sensor.CASES, *fc8x8.CASES)


def write_words(path, words, width=3):
    path.write_text("".join(f"{v:0{width}x}\n" for v in words), encoding="ascii")


def generate(name, out):
    out.mkdir(parents=True, exist_ok=True)
    source = out / "program.s"
    model = NPUVerifier(trace=False)
    if name in light_sensor.CASES:
        source.write_text(light_sensor.make_asm(name), encoding="utf-8")
    elif name in fc8x8.CASES:
        case = fc8x8.CASES[name]()
        fc8x8.check_ranges(name, case)
        source.write_text(fc8x8.make_asm(name, case, fc8x8.address_table()), encoding="utf-8")
    else:
        source = PROGRAMS / {"isa": "integrity_check.s", "edge": "edge.s"}[name]

    model.load_s_file(source)
    initial = model.sram.copy()
    model.run()
    if model.warnings:
        raise RuntimeError("\n".join(model.warnings))

    # Cross-check the ISS against fixed ISA signatures or a matrix equation.
    if name == "isa":
        expected = {0x200: [-2], 0x204: [3, 5, -2, 7, 13, 1, 4, -1,
                                         10, -4, 6, -8, 38, 22, 34, -26]}
        count = 17
    elif name == "edge":
        expected, count = {0x200: [22], 0x204: [23]}, 2
    elif name in light_sensor.CASES:
        expected, count = {light_sensor.Y_BASE: light_sensor.golden(name, initial)}, 48
    else:
        expected, count = {fc8x8.Y_BASE: fc8x8.to_tiles(fc8x8.golden(case))}, 320

    if len(model.writes) != count:
        raise ValueError(f"{name}: expected {count} writes, got {len(model.writes)}")
    for base, values in expected.items():
        actual = model.sram[base:base + len(values)]
        if actual != [v & 0xfff for v in values]:
            raise ValueError(f"{name}: reference mismatch at 0x{base:03x}")

    write_words(out / "firmware.hex", initial)
    write_words(out / "memory.hex", model.sram)
    write_words(out / "writes.hex", [(a << 12) | d for a, d in model.writes], 6)
    # Valid bit above each 12-bit register avoids checking uninitialized words.
    write_words(out / "regs.hex", [(model.rf_valid[i] << 12) | model.rf[i]
                                    for i in range(1, 11)], 4)
    return count, model.pc, model.step_count
