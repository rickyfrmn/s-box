"""
============================================================
EVALUASI S-BOX CUSTOM N-BIT
============================================================

Mendukung S-box dengan ukuran bit N bebas (N = 3 sampai 12).
SIZE = 2^N nilai (contoh: N=4 → 16, N=6 → 64, N=8 → 256)

Tidak ada konstruksi otomatis — hanya evaluasi S-box manual.
Evaluasi: NL, SAC, BIC-NL, BIC-SAC, LAP, DAP.

Cara pakai:
  Terminal  : python sbox_custom.py
  Web API   : python sbox_custom.py --api
============================================================
"""

from itertools import combinations
import random
import re
import sys
import json


# ============================================================
# 1. KONFIGURASI — diset saat runtime
# ============================================================

N    = 8        # default 8-bit, diubah via set_n()
SIZE = 1 << N   # 256


def set_n(n: int) -> None:
    """Set ukuran bit S-box secara global."""
    global N, SIZE
    N    = n
    SIZE = 1 << n


# ============================================================
# 2. UTILITAS
# ============================================================

def parity(x: int) -> int:
    return x.bit_count() & 1


def print_separator():
    print("=" * 78)


# ============================================================
# 3. VALIDASI S-BOX
# ============================================================

def is_bijective(sbox: list[int]) -> bool:
    return len(set(sbox)) == SIZE


def fixed_points(sbox: list[int]) -> list[int]:
    return [x for x in range(SIZE) if sbox[x] == x]


def opposite_fixed_points(sbox: list[int]) -> list[int]:
    mask = SIZE - 1
    return [x for x in range(SIZE) if sbox[x] == (x ^ mask)]


def parse_manual_sbox(raw_input: str) -> list[int]:
    cleaned = raw_input.replace(",", " ")
    tokens  = cleaned.split()
    sbox    = []
    for token in tokens:
        token = token.strip()
        if token.lower().startswith("0x"):
            val = int(token, 16)
        elif re.search(r"[A-Fa-f]", token):
            val = int(token, 16)
        else:
            val = int(token, 10)
        sbox.append(val)
    validate_manual_sbox(sbox)
    return sbox


def validate_manual_sbox(sbox: list[int]) -> None:
    if len(sbox) != SIZE:
        raise ValueError(
            f"Jumlah nilai S-box harus {SIZE} (untuk N={N}), "
            f"terbaca {len(sbox)} nilai."
        )
    for idx, val in enumerate(sbox):
        if not 0 <= val <= SIZE - 1:
            raise ValueError(
                f"Nilai tidak valid pada indeks {idx}: {val}. "
                f"Harus 0 sampai {SIZE - 1}."
            )


# ============================================================
# 4. FAST WALSH-HADAMARD TRANSFORM
# ============================================================

def fwht(values: list[int]) -> list[int]:
    arr = values[:]
    h   = 1
    length = len(arr)
    while h < length:
        for i in range(0, length, 2 * h):
            for j in range(i, i + h):
                x = arr[j]; y = arr[j + h]
                arr[j] = x + y; arr[j + h] = x - y
        h *= 2
    return arr


def boolean_nonlinearity(truth_table: list[int]) -> int:
    walsh_input = [1 if b == 0 else -1 for b in truth_table]
    spectrum    = fwht(walsh_input)
    max_abs     = max(abs(v) for v in spectrum)
    return (SIZE // 2) - (max_abs // 2)


# ============================================================
# 5. EVALUASI: NONLINEARITY
# ============================================================

def evaluate_nonlinearity(sbox: list[int]) -> dict:
    values = []
    for out_mask in range(1, SIZE):
        tt = [parity(out_mask & sbox[x]) for x in range(SIZE)]
        values.append(boolean_nonlinearity(tt))
    return {
        "NL_min": min(values),
        "NL_max": max(values),
        "NL_avg": sum(values) / len(values)
    }


# ============================================================
# 6. EVALUASI: SAC
# ============================================================

def evaluate_sac(sbox: list[int]) -> dict:
    matrix = []; all_values = []
    for in_bit in range(N):
        flip = 1 << in_bit; row = []
        for out_bit in range(N):
            changes = sum(
                ((sbox[x] ^ sbox[x ^ flip]) >> out_bit) & 1
                for x in range(SIZE)
            )
            p = changes / SIZE; row.append(p); all_values.append(p)
        matrix.append(row)
    avg = sum(all_values) / len(all_values)
    dev = sum(abs(v - 0.5) for v in all_values) / len(all_values)
    return {"matrix": matrix, "SAC_avg": avg, "SAC_deviation": dev}


# ============================================================
# 7. EVALUASI: BIC-NL
# ============================================================

def evaluate_bic_nl(sbox: list[int]) -> dict:
    matrix = [[0]*N for _ in range(N)]
    values = []
    for i, j in combinations(range(N), 2):
        tt = [((sbox[x] >> i) & 1) ^ ((sbox[x] >> j) & 1) for x in range(SIZE)]
        nl = boolean_nonlinearity(tt)
        matrix[i][j] = nl; matrix[j][i] = nl; values.append(nl)
    return {
        "matrix":     matrix,
        "BIC_NL_min": min(values),
        "BIC_NL_max": max(values),
        "BIC_NL_avg": sum(values) / len(values)
    }


# ============================================================
# 8. EVALUASI: BIC-SAC
# ============================================================

def evaluate_bic_sac(sbox: list[int]) -> dict:
    matrix = [[0.0]*N for _ in range(N)]
    pair_vals = []
    for i, j in combinations(range(N), 2):
        pair_probs = []
        for in_bit in range(N):
            flip = 1 << in_bit
            changes = 0
            for x in range(SIZE):
                v1 = ((sbox[x] >> i) & 1) ^ ((sbox[x] >> j) & 1)
                v2 = ((sbox[x ^ flip] >> i) & 1) ^ ((sbox[x ^ flip] >> j) & 1)
                changes += v1 ^ v2
            pair_probs.append(changes / SIZE)
        avg_p = sum(pair_probs) / len(pair_probs)
        matrix[i][j] = avg_p; matrix[j][i] = avg_p; pair_vals.append(avg_p)
    avg = sum(pair_vals) / len(pair_vals)
    dev = sum(abs(v - 0.5) for v in pair_vals) / len(pair_vals)
    return {
        "matrix":           matrix,
        "BIC_SAC_avg":      avg,
        "BIC_SAC_min":      min(pair_vals),
        "BIC_SAC_max":      max(pair_vals),
        "BIC_SAC_deviation": dev
    }


# ============================================================
# 9. EVALUASI: LAP
# ============================================================

def evaluate_lap(sbox: list[int]) -> dict:
    max_abs = 0; best_pair = None
    for out_mask in range(1, SIZE):
        tt     = [parity(out_mask & sbox[x]) for x in range(SIZE)]
        inp    = [1 if b == 0 else -1 for b in tt]
        spec   = fwht(inp)
        for in_mask in range(1, SIZE):
            cur = abs(spec[in_mask])
            if cur > max_abs:
                max_abs = cur; best_pair = (in_mask, out_mask)
    return {
        "LAP":            max_abs / (2 * SIZE),
        "max_abs_walsh":  max_abs,
        "best_mask_pair": list(best_pair) if best_pair else None
    }


# ============================================================
# 10. EVALUASI: DAP
# ============================================================

def evaluate_dap(sbox: list[int]) -> dict:
    max_count = 0; best_pair = None
    for dx in range(1, SIZE):
        counts = [0] * SIZE
        for x in range(SIZE):
            counts[sbox[x] ^ sbox[x ^ dx]] += 1
        lm = max(counts)
        if lm > max_count:
            max_count = lm; best_pair = (dx, counts.index(lm))
    return {
        "DAP":                  max_count / SIZE,
        "max_DDT_entry":        max_count,
        "best_difference_pair": list(best_pair) if best_pair else None
    }


# ============================================================
# 11. FORMAT CETAK (TERMINAL)
# ============================================================

def print_sbox_hex(sbox: list[int]) -> None:
    print()
    print("S-BOX DALAM FORMAT HEKSADESIMAL")
    print("-" * 78)
    # Tentukan lebar kolom berdasarkan SIZE
    cols = min(16, 2 ** ((N + 1) // 2))
    digits = max(1, (N + 3) // 4)     # hex digits per nilai
    for start in range(0, SIZE, cols):
        row = sbox[start:start + cols]
        print("  ".join(f"{v:0{digits}X}" for v in row))


def print_float_matrix(matrix):
    for row in matrix:
        print("  ".join(f"{v:.4f}" for v in row))


def print_int_matrix(matrix):
    for row in matrix:
        print("  ".join(f"{v:3d}" for v in row))


def print_evaluation_results(sbox: list[int]) -> None:
    print_separator()
    print(f"HASIL EVALUASI S-BOX CUSTOM {N}-BIT")
    print_separator()

    print("\nA. PEMERIKSAAN DASAR")
    print("Bijective              :", is_bijective(sbox))
    fp  = fixed_points(sbox)
    ofp = opposite_fixed_points(sbox)
    print(f"Fixed point            : {len(fp)} titik — {fp}")
    print(f"Opposite fixed point   : {len(ofp)} titik — {ofp}")

    nl = evaluate_nonlinearity(sbox)
    print(f"\nB. NONLINEARITY  (ideal min ≥ {SIZE//2 - 2**(N//2-1)})")
    print("NL minimum :", nl["NL_min"])
    print("NL maximum :", nl["NL_max"])
    print("NL average :", round(nl["NL_avg"], 6))

    sac = evaluate_sac(sbox)
    print("\nC. STRICT AVALANCHE CRITERION  (ideal avg = 0.5, dev = 0)")
    print("SAC average   :", round(sac["SAC_avg"], 6))
    print("SAC deviation :", round(sac["SAC_deviation"], 6))
    print(f"SAC matrix ({N}x{N}):"); print_float_matrix(sac["matrix"])

    bic_nl = evaluate_bic_nl(sbox)
    print("\nD. BIC-NL")
    print("BIC-NL minimum :", bic_nl["BIC_NL_min"])
    print("BIC-NL maximum :", bic_nl["BIC_NL_max"])
    print("BIC-NL average :", round(bic_nl["BIC_NL_avg"], 6))
    print(f"BIC-NL matrix ({N}x{N}):"); print_int_matrix(bic_nl["matrix"])

    bic_sac = evaluate_bic_sac(sbox)
    print("\nE. BIC-SAC")
    print("BIC-SAC average   :", round(bic_sac["BIC_SAC_avg"], 6))
    print("BIC-SAC deviation :", round(bic_sac["BIC_SAC_deviation"], 6))
    print(f"BIC-SAC matrix ({N}x{N}):"); print_float_matrix(bic_sac["matrix"])

    lap = evaluate_lap(sbox)
    print(f"\nF. LAP  (ideal ≤ {1/(2**(N//2)):.6f})")
    print("LAP                    :", lap["LAP"])
    print("Maximum absolute Walsh :", lap["max_abs_walsh"])
    print("Best mask pair         :", lap["best_mask_pair"])

    dap = evaluate_dap(sbox)
    print(f"\nG. DAP  (ideal ≤ {2/SIZE:.6f})")
    print("DAP                  :", dap["DAP"])
    print("Maximum DDT entry    :", dap["max_DDT_entry"])
    print("Best difference pair :", dap["best_difference_pair"])


# ============================================================
# 12. MODE TERMINAL
# ============================================================

def ask_n() -> int:
    print()
    print("Masukkan ukuran bit S-box (N).")
    print("Contoh: 4 (16 nilai), 6 (64 nilai), 8 (256 nilai)")
    print("Rentang yang didukung: 3 sampai 12")
    print()
    while True:
        try:
            n = int(input("N = ").strip())
            if 3 <= n <= 12:
                return n
            print("N harus antara 3 dan 12.")
        except ValueError:
            print("Masukkan angka bulat.")


def input_sbox_terminal() -> list[int]:
    print()
    print(f"Masukkan {SIZE} nilai S-box (nilai 0 – {SIZE-1}).")
    print("Format desimal     : 0, 1, 14, 8, ...")
    print("Format heksadesimal: 00 01 0E 08 ...")
    print()
    print("Ketik END pada baris baru jika selesai.")
    print()
    lines = []
    while True:
        line = input()
        if line.strip().upper() == "END":
            break
        lines.append(line)
    return parse_manual_sbox(" ".join(lines))


def main() -> None:
    print_separator()
    print("EVALUASI S-BOX CUSTOM N-BIT")
    print_separator()

    n = ask_n()
    set_n(n)

    print(f"\nN = {N}, SIZE = {SIZE} elemen")
    print()

    try:
        sbox = input_sbox_terminal()
        print("\nS-box berhasil dibaca.")
        print_sbox_hex(sbox)
        print_evaluation_results(sbox)
    except ValueError as e:
        print("\nKesalahan:", e)


# ============================================================
# 13. MODE API — untuk web app (python sbox_custom.py --api)
# ============================================================

def api_mode() -> None:
    try:
        data = json.loads(sys.stdin.read())
        n    = int(data.get("n", 8))
        set_n(n)

        sbox = data.get("sbox", [])
        validate_manual_sbox(sbox)

        meta = {"mode": "manual", "n": N, "size": SIZE}

        result = {
            "n":              N,
            "size":           SIZE,
            "sbox":           sbox,
            "bijective":      is_bijective(sbox),
            "fixed":          fixed_points(sbox),
            "opposite_fixed": opposite_fixed_points(sbox),
            "nl":             evaluate_nonlinearity(sbox),
            "sac":            evaluate_sac(sbox),
            "bic_nl":         evaluate_bic_nl(sbox),
            "bic_sac":        evaluate_bic_sac(sbox),
            "lap":            evaluate_lap(sbox),
            "dap":            evaluate_dap(sbox),
            "meta":           meta
        }
        sys.stdout.write(json.dumps(result))

    except Exception as e:
        sys.stdout.write(json.dumps({"error": str(e)}))
        sys.exit(1)


# ============================================================
# 14. EKSEKUSI
# ============================================================

if __name__ == "__main__":
    if "--api" in sys.argv:
        api_mode()
    elif "--pyodide" not in sys.argv:
        main()
    # --pyodide: hanya definisikan fungsi
