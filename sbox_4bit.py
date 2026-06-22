"""
============================================================
PROJECT KONSTRUKSI DAN EVALUASI S-BOX GF(2^4) — 4-BIT
============================================================

Model: S(x) = A_out( GF^(-1)( A_in(x) ) )
Polinomial irredusibel: x^4 + x + 1 (0x13)
Ukuran: N=4, SIZE=16 elemen (0x0 - 0xF)

Fitur:
1. Konstruksi S-box otomatis (affine + GF invers)
2. Input S-box manual (desimal atau heksadesimal)
3. Evaluasi 6 parameter: NL, SAC, BIC-NL, BIC-SAC, LAP, DAP
4. Pemeriksaan: Bijectivity, Fixed Point, Opposite Fixed Point

Cara pakai:
  Terminal  : python sbox_4bit.py
  Web API   : python sbox_4bit.py --api
============================================================
"""

from itertools import combinations
import random
import re
import sys
import json


# ============================================================
# 1. KONFIGURASI GLOBAL
# ============================================================

N        = 4
SIZE     = 1 << N        # 16
MODULUS  = 0x13          # x^4 + x + 1 — irreducible di GF(2)

ITERATIONS = 500         # lebih banyak agar coverage lebih baik
SEED       = 20260518


# ============================================================
# 2. UTILITAS DASAR
# ============================================================

def parity(x: int) -> int:
    return x.bit_count() & 1


def hamming_weight(x: int) -> int:
    return x.bit_count()


def print_separator():
    print("=" * 78)


# ============================================================
# 3. OPERASI GF(2^4)
# ============================================================

def gf_mul(a: int, b: int, modulus: int = MODULUS) -> int:
    """
    Perkalian dua elemen dalam GF(2^4).
    Modulus = 0x13 merepresentasikan x^4 + x + 1.
    """
    result = 0
    for _ in range(4):
        if b & 1:
            result ^= a
        high_bit = a & 0x8          # bit tertinggi untuk 4-bit
        a = (a << 1) & 0xF          # jaga agar tetap 4-bit
        if high_bit:
            a ^= modulus & 0xF
        b >>= 1
    return result


def gf_pow(a: int, exponent: int) -> int:
    """Menghitung a^exponent dalam GF(2^4) menggunakan eksponensiasi cepat."""
    result = 1
    base   = a
    while exponent > 0:
        if exponent & 1:
            result = gf_mul(result, base)
        base = gf_mul(base, base)
        exponent >>= 1
    return result


def gf_inverse(a: int) -> int:
    """
    Invers multiplikatif dalam GF(2^4).
    a^(-1) = a^(SIZE-2) = a^14
    """
    return 0 if a == 0 else gf_pow(a, SIZE - 2)


INVERSE_TABLE = [gf_inverse(x) for x in range(SIZE)]


# ============================================================
# 4. MATRIKS BINER DAN TRANSFORMASI AFFINE
# ============================================================

def binary_matrix_rank(rows: list[int]) -> int:
    """Rank matriks biner 4x4 (eliminasi Gauss GF(2))."""
    rows = rows[:]
    rank = 0
    for col in range(N):
        pivot = None
        for r in range(rank, N):
            if (rows[r] >> col) & 1:
                pivot = r
                break
        if pivot is None:
            continue
        rows[rank], rows[pivot] = rows[pivot], rows[rank]
        for r in range(N):
            if r != rank and ((rows[r] >> col) & 1):
                rows[r] ^= rows[rank]
        rank += 1
    return rank


def random_invertible_matrix(rng: random.Random) -> list[int]:
    """Membuat matriks biner 4x4 acak yang invertible."""
    while True:
        rows = [rng.randrange(1, SIZE) for _ in range(N)]
        if binary_matrix_rank(rows) == N:
            return rows


def linear_transform(x: int, matrix_rows: list[int]) -> int:
    """Transformasi linear: y = Mx (GF(2))."""
    y = 0
    for bit_index, row in enumerate(matrix_rows):
        y |= parity(row & x) << bit_index
    return y


def affine_transform(x: int, matrix_rows: list[int], constant: int) -> int:
    """Transformasi affine: y = Mx XOR c."""
    return linear_transform(x, matrix_rows) ^ constant


# ============================================================
# 5. KONSTRUKSI S-BOX OTOMATIS
# ============================================================

def build_sbox(
    matrix_in: list[int],
    constant_in: int,
    matrix_out: list[int],
    constant_out: int
) -> list[int]:
    """
    S(x) = A_out( GF^(-1)( A_in(x) ) )
    """
    sbox = []
    for x in range(SIZE):
        t_in  = affine_transform(x, matrix_in, constant_in)
        inv   = INVERSE_TABLE[t_in]
        t_out = affine_transform(inv, matrix_out, constant_out)
        sbox.append(t_out)
    return sbox


# ============================================================
# 6. VALIDASI S-BOX
# ============================================================

def is_bijective(sbox: list[int]) -> bool:
    return len(set(sbox)) == SIZE


def fixed_points(sbox: list[int]) -> list[int]:
    return [x for x in range(SIZE) if sbox[x] == x]


def opposite_fixed_points(sbox: list[int]) -> list[int]:
    mask = SIZE - 1   # 0xF untuk 4-bit
    return [x for x in range(SIZE) if sbox[x] == (x ^ mask)]


# ============================================================
# 7. INPUT MANUAL S-BOX
# ============================================================

def parse_manual_sbox(raw_input: str) -> list[int]:
    cleaned = raw_input.replace(",", " ")
    tokens  = cleaned.split()
    sbox = []
    for token in tokens:
        token = token.strip()
        if token.lower().startswith("0x"):
            value = int(token, 16)
        elif re.search(r"[A-Fa-f]", token):
            value = int(token, 16)
        else:
            value = int(token, 10)
        sbox.append(value)
    validate_manual_sbox(sbox)
    return sbox


def validate_manual_sbox(sbox: list[int]) -> None:
    if len(sbox) != SIZE:
        raise ValueError(
            f"Jumlah nilai S-box harus {SIZE}, terbaca {len(sbox)} nilai."
        )
    for index, value in enumerate(sbox):
        if not 0 <= value <= SIZE - 1:
            raise ValueError(
                f"Nilai tidak valid pada indeks {index}: {value}. "
                f"Harus 0 sampai {SIZE - 1}."
            )


def input_multiline_sbox() -> list[int]:
    print()
    print(f"Masukkan {SIZE} nilai S-box (4-bit, nilai 0–{SIZE-1}).")
    print("Format desimal     : 0, 1, 14, 8, ...")
    print("Format heksadesimal: 0 1 E 8 ...")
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


# ============================================================
# 8. FAST WALSH-HADAMARD TRANSFORM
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
    walsh_input = [1 if bit == 0 else -1 for bit in truth_table]
    spectrum    = fwht(walsh_input)
    max_abs     = max(abs(v) for v in spectrum)
    return (SIZE // 2) - (max_abs // 2)


# ============================================================
# 9. PARAMETER 1: NONLINEARITY
# ============================================================

def evaluate_nonlinearity(sbox: list[int]) -> dict:
    values = []
    for output_mask in range(1, SIZE):
        tt = [parity(output_mask & sbox[x]) for x in range(SIZE)]
        values.append(boolean_nonlinearity(tt))
    return {
        "NL_min": min(values),
        "NL_max": max(values),
        "NL_avg": sum(values) / len(values)
    }


# ============================================================
# 10. PARAMETER 2: SAC
# ============================================================

def evaluate_sac(sbox: list[int]) -> dict:
    matrix = []; all_values = []
    for input_bit in range(N):
        flip_mask = 1 << input_bit
        row = []
        for output_bit in range(N):
            changes = sum(
                ((sbox[x] ^ sbox[x ^ flip_mask]) >> output_bit) & 1
                for x in range(SIZE)
            )
            prob = changes / SIZE
            row.append(prob); all_values.append(prob)
        matrix.append(row)
    avg = sum(all_values) / len(all_values)
    dev = sum(abs(v - 0.5) for v in all_values) / len(all_values)
    return {"matrix": matrix, "SAC_avg": avg, "SAC_deviation": dev}


# ============================================================
# 11. PARAMETER 3: BIC-NL
# ============================================================

def evaluate_bic_nl(sbox: list[int]) -> dict:
    matrix = [[0]*N for _ in range(N)]
    values = []
    for i, j in combinations(range(N), 2):
        tt = [((sbox[x] >> i) & 1) ^ ((sbox[x] >> j) & 1) for x in range(SIZE)]
        nl = boolean_nonlinearity(tt)
        matrix[i][j] = nl; matrix[j][i] = nl; values.append(nl)
    return {
        "matrix":      matrix,
        "BIC_NL_min":  min(values),
        "BIC_NL_max":  max(values),
        "BIC_NL_avg":  sum(values) / len(values)
    }


# ============================================================
# 12. PARAMETER 4: BIC-SAC
# ============================================================

def evaluate_bic_sac(sbox: list[int]) -> dict:
    matrix = [[0.0]*N for _ in range(N)]
    pair_values = []
    for i, j in combinations(range(N), 2):
        pair_probs = []
        for input_bit in range(N):
            flip = 1 << input_bit
            changes = 0
            for x in range(SIZE):
                v1 = ((sbox[x] >> i) & 1) ^ ((sbox[x] >> j) & 1)
                v2 = ((sbox[x ^ flip] >> i) & 1) ^ ((sbox[x ^ flip] >> j) & 1)
                changes += v1 ^ v2
            pair_probs.append(changes / SIZE)
        avg_pair = sum(pair_probs) / len(pair_probs)
        matrix[i][j] = avg_pair; matrix[j][i] = avg_pair; pair_values.append(avg_pair)
    avg = sum(pair_values) / len(pair_values)
    dev = sum(abs(v - 0.5) for v in pair_values) / len(pair_values)
    return {
        "matrix":          matrix,
        "BIC_SAC_avg":     avg,
        "BIC_SAC_min":     min(pair_values),
        "BIC_SAC_max":     max(pair_values),
        "BIC_SAC_deviation": dev
    }


# ============================================================
# 13. PARAMETER 5: LAP
# ============================================================

def evaluate_lap(sbox: list[int]) -> dict:
    max_abs = 0; best_pair = None
    for output_mask in range(1, SIZE):
        tt          = [parity(output_mask & sbox[x]) for x in range(SIZE)]
        walsh_input = [1 if b == 0 else -1 for b in tt]
        spectrum    = fwht(walsh_input)
        for input_mask in range(1, SIZE):
            cur = abs(spectrum[input_mask])
            if cur > max_abs:
                max_abs = cur; best_pair = (input_mask, output_mask)
    return {
        "LAP":            max_abs / (2 * SIZE),
        "max_abs_walsh":  max_abs,
        "best_mask_pair": list(best_pair) if best_pair else None
    }


# ============================================================
# 14. PARAMETER 6: DAP
# ============================================================

def evaluate_dap(sbox: list[int]) -> dict:
    max_count = 0; best_pair = None
    for dx in range(1, SIZE):
        counts = [0] * SIZE
        for x in range(SIZE):
            counts[sbox[x] ^ sbox[x ^ dx]] += 1
        local_max = max(counts)
        if local_max > max_count:
            max_count = local_max
            best_pair = (dx, counts.index(local_max))
    return {
        "DAP":                  max_count / SIZE,
        "max_DDT_entry":        max_count,
        "best_difference_pair": list(best_pair) if best_pair else None
    }


# ============================================================
# 15. FUNGSI SKOR OPTIMASI
# ============================================================

def optimization_score(sbox: list[int]) -> dict:
    sac_r    = evaluate_sac(sbox)
    bic_sac_r = evaluate_bic_sac(sbox)
    score    = sac_r["SAC_deviation"] + bic_sac_r["BIC_SAC_deviation"]
    return {"score": score, "sac_result": sac_r, "bic_sac_result": bic_sac_r}


# ============================================================
# 16. PENCARIAN S-BOX TERBAIK
# ============================================================

def search_best_sbox(iterations: int = ITERATIONS, seed: int = SEED) -> dict:
    rng  = random.Random(seed)
    best = None
    for iteration in range(1, iterations + 1):
        matrix_in  = random_invertible_matrix(rng)
        matrix_out = random_invertible_matrix(rng)
        c_in       = rng.randrange(SIZE)
        c_out      = rng.randrange(SIZE)
        candidate  = build_sbox(matrix_in, c_in, matrix_out, c_out)
        score_r    = optimization_score(candidate)
        if best is None or score_r["score"] < best["score"]:
            best = {
                "iteration":   iteration,
                "score":       score_r["score"],
                "sbox":        candidate,
                "matrix_in":   matrix_in,
                "matrix_out":  matrix_out,
                "constant_in": c_in,
                "constant_out": c_out
            }
    return best


# ============================================================
# 17. FORMAT CETAK OUTPUT (MODE TERMINAL)
# ============================================================

def print_sbox_hex(sbox: list[int]) -> None:
    print()
    print("S-BOX DALAM FORMAT HEKSADESIMAL")
    print("-" * 78)
    cols = 4      # 4 kolom untuk 4-bit (4x4 = 16)
    for start in range(0, SIZE, cols):
        row = sbox[start:start + cols]
        print("  ".join(f"{v:1X}" for v in row))


def print_float_matrix(matrix: list[list[float]]) -> None:
    for row in matrix:
        print("  ".join(f"{v:.4f}" for v in row))


def print_int_matrix(matrix: list[list[int]]) -> None:
    for row in matrix:
        print("  ".join(f"{v:3d}" for v in row))


def print_evaluation_results(sbox: list[int]) -> None:
    print_separator()
    print("HASIL EVALUASI S-BOX 4-BIT")
    print_separator()

    print("\nA. PEMERIKSAAN DASAR")
    print("Bijective              :", is_bijective(sbox))
    print("Fixed point            :", fixed_points(sbox))
    print("Opposite fixed point   :", opposite_fixed_points(sbox))

    nl = evaluate_nonlinearity(sbox)
    print("\nB. NONLINEARITY")
    print("NL minimum :", nl["NL_min"])
    print("NL maximum :", nl["NL_max"])
    print("NL average :", round(nl["NL_avg"], 6))

    sac = evaluate_sac(sbox)
    print("\nC. STRICT AVALANCHE CRITERION")
    print("SAC average   :", round(sac["SAC_avg"], 6))
    print("SAC deviation :", round(sac["SAC_deviation"], 6))
    print("SAC matrix:"); print_float_matrix(sac["matrix"])

    bic_nl = evaluate_bic_nl(sbox)
    print("\nD. BIC-NL")
    print("BIC-NL minimum :", bic_nl["BIC_NL_min"])
    print("BIC-NL maximum :", bic_nl["BIC_NL_max"])
    print("BIC-NL average :", round(bic_nl["BIC_NL_avg"], 6))
    print("BIC-NL matrix:"); print_int_matrix(bic_nl["matrix"])

    bic_sac = evaluate_bic_sac(sbox)
    print("\nE. BIC-SAC")
    print("BIC-SAC average   :", round(bic_sac["BIC_SAC_avg"], 6))
    print("BIC-SAC deviation :", round(bic_sac["BIC_SAC_deviation"], 6))
    print("BIC-SAC matrix:"); print_float_matrix(bic_sac["matrix"])

    lap = evaluate_lap(sbox)
    print("\nF. LINEAR APPROXIMATION PROBABILITY")
    print("LAP                    :", lap["LAP"])
    print("Maximum absolute Walsh :", lap["max_abs_walsh"])
    print("Best mask pair         :", lap["best_mask_pair"])

    dap = evaluate_dap(sbox)
    print("\nG. DIFFERENTIAL APPROXIMATION PROBABILITY")
    print("DAP                  :", dap["DAP"])
    print("Maximum DDT entry    :", dap["max_DDT_entry"])
    print("Best difference pair :", dap["best_difference_pair"])


# ============================================================
# 18. MODE TERMINAL
# ============================================================

def automatic_mode() -> None:
    print_separator()
    print("MODE 1: KONSTRUKSI S-BOX OTOMATIS (4-bit, GF(2^4))")
    print_separator()
    print(f"Jumlah kandidat: {ITERATIONS}  |  Seed: {SEED}")
    print()
    best = search_best_sbox()
    print("Kandidat terbaik:")
    print("  Iterasi      :", best["iteration"])
    print("  Skor         :", round(best["score"], 6))
    print("  Konstanta in :", best["constant_in"])
    print("  Konstanta out:", best["constant_out"])
    sbox = best["sbox"]
    print_sbox_hex(sbox)
    print_evaluation_results(sbox)


def manual_mode() -> None:
    print_separator()
    print("MODE 2: INPUT S-BOX MANUAL (4-bit)")
    print_separator()
    try:
        sbox = input_multiline_sbox()
        print("\nS-box berhasil dibaca.")
        print_sbox_hex(sbox)
        print_evaluation_results(sbox)
    except ValueError as e:
        print("\nKesalahan input:", e)


def main() -> None:
    print_separator()
    print("KONSTRUKSI DAN EVALUASI S-BOX GF(2^4) — 4-BIT")
    print_separator()
    print("1. Konstruksi S-box otomatis")
    print("2. Input S-box manual")
    print()
    choice = input("Pilihan [1/2]: ").strip()
    if choice == "1":
        automatic_mode()
    elif choice == "2":
        manual_mode()
    else:
        print("Pilihan tidak valid.")


# ============================================================
# 19. MODE API — untuk web app (python sbox_4bit.py --api)
# ============================================================

def api_mode() -> None:
    try:
        data = json.loads(sys.stdin.read())
        mode = data.get("mode", "manual")

        if mode == "auto":
            iterations = int(data.get("iterations", ITERATIONS))
            seed       = int(data.get("seed", SEED))
            best       = search_best_sbox(iterations, seed)
            sbox       = best["sbox"]
            meta = {
                "mode": "auto",
                "iteration":        best["iteration"],
                "score":            best["score"],
                "total_iterations": iterations,
                "seed":             seed,
                "constant_in":      best["constant_in"],
                "constant_out":     best["constant_out"],
                "n":                N,
                "size":             SIZE
            }
        else:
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
# 20. EKSEKUSI PROGRAM
# ============================================================

if __name__ == "__main__":
    if "--api" in sys.argv:
        api_mode()
    elif "--pyodide" not in sys.argv:
        main()
    # --pyodide: hanya definisikan fungsi, tidak jalankan apapun
