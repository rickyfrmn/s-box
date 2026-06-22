"""
============================================================
PROJECT KONSTRUKSI DAN EVALUASI S-BOX GF(2^8)
============================================================

Fitur utama:
1. Konstruksi S-box otomatis:
   - Invers multiplikatif GF(2^8)
   - Transformasi affine input dan output
   - Pencarian kandidat terbaik

2. Input S-box manual:
   - Format desimal
   - Format heksadesimal

3. Evaluasi 6 parameter utama:
   - NL
   - SAC
   - BIC-NL
   - BIC-SAC
   - LAP
   - DAP

4. Pemeriksaan tambahan:
   - Bijectivity
   - Fixed point
   - Opposite fixed point

============================================================
CARA PAKAI:
  Terminal (interaktif) : python sbox_engine.py
  Web API (JSON mode)   : python sbox_engine.py --api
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

N = 8
SIZE = 1 << N
MODULUS = 0x11B

# Jumlah kandidat yang dicoba saat konstruksi otomatis
ITERATIONS = 300

# Seed agar hasil eksperimen konsisten
SEED = 20260518


# ============================================================
# 2. UTILITAS DASAR
# ============================================================

def parity(x: int) -> int:
    """
    Menghitung paritas jumlah bit 1.
    Return:
    - 0 jika jumlah bit 1 genap
    - 1 jika jumlah bit 1 ganjil
    """
    return x.bit_count() & 1


def hamming_weight(x: int) -> int:
    """
    Menghitung jumlah bit bernilai 1.
    """
    return x.bit_count()


def print_separator():
    print("=" * 78)


# ============================================================
# 3. OPERASI GF(2^8)
# ============================================================

def gf_mul(a: int, b: int, modulus: int = MODULUS) -> int:
    """
    Perkalian dua elemen dalam GF(2^8).

    modulus = 0x11B merepresentasikan polinomial irreducible:
    x^8 + x^4 + x^3 + x + 1
    """
    result = 0

    for _ in range(8):
        if b & 1:
            result ^= a

        high_bit = a & 0x80
        a = (a << 1) & 0xFF

        if high_bit:
            a ^= modulus & 0xFF

        b >>= 1

    return result


def gf_pow(a: int, exponent: int) -> int:
    """
    Menghitung a^exponent dalam GF(2^8)
    menggunakan eksponensiasi cepat.
    """
    result = 1
    base = a

    while exponent > 0:
        if exponent & 1:
            result = gf_mul(result, base)

        base = gf_mul(base, base)
        exponent >>= 1

    return result


def gf_inverse(a: int) -> int:
    """
    Menghitung invers multiplikatif dalam GF(2^8).

    Untuk a != 0:
    a^(-1) = a^254
    """
    return 0 if a == 0 else gf_pow(a, 254)


# Tabel invers agar proses konstruksi lebih cepat
INVERSE_TABLE = [gf_inverse(x) for x in range(SIZE)]


# ============================================================
# 4. MATRIKS BINER DAN TRANSFORMASI AFFINE
# ============================================================

def binary_matrix_rank(rows: list[int]) -> int:
    """
    Menghitung rank matriks biner 8x8 menggunakan eliminasi Gauss GF(2).

    Matriks direpresentasikan sebagai list 8 bilangan 8-bit.
    """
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
    """
    Membuat matriks biner 8x8 acak yang invertible.
    """
    while True:
        rows = [rng.randrange(1, 256) for _ in range(N)]

        if binary_matrix_rank(rows) == N:
            return rows


def linear_transform(x: int, matrix_rows: list[int]) -> int:
    """
    Menerapkan transformasi linear:
    y = Mx

    Semua operasi dilakukan dalam GF(2).
    """
    y = 0

    for bit_index, row in enumerate(matrix_rows):
        y |= parity(row & x) << bit_index

    return y


def affine_transform(x: int, matrix_rows: list[int], constant: int) -> int:
    """
    Menerapkan transformasi affine:
    y = Mx XOR c
    """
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
    Membangun S-box dengan model:

    S(x) = A_out( inverse_GF( A_in(x) ) )

    Tahapan:
    1. x diubah dengan affine input
    2. hasilnya dicari invers GF(2^8)
    3. hasil invers diubah dengan affine output
    """
    sbox = []

    for x in range(SIZE):
        transformed_input = affine_transform(x, matrix_in, constant_in)
        inverse_value = INVERSE_TABLE[transformed_input]
        transformed_output = affine_transform(
            inverse_value,
            matrix_out,
            constant_out
        )

        sbox.append(transformed_output)

    return sbox


# ============================================================
# 6. VALIDASI S-BOX
# ============================================================

def is_bijective(sbox: list[int]) -> bool:
    """
    Mengecek apakah S-box bijective.
    Untuk 8x8, harus ada 256 output unik.
    """
    return len(set(sbox)) == SIZE


def fixed_points(sbox: list[int]) -> list[int]:
    """
    Mengembalikan daftar x dengan S(x) = x.
    """
    return [x for x in range(SIZE) if sbox[x] == x]


def opposite_fixed_points(sbox: list[int]) -> list[int]:
    """
    Mengembalikan daftar x dengan:
    S(x) = x XOR 255
    """
    mask = 0xFF
    return [x for x in range(SIZE) if sbox[x] == (x ^ mask)]


# ============================================================
# 7. INPUT MANUAL S-BOX
# ============================================================

def parse_manual_sbox(raw_input: str) -> list[int]:
    """
    Mengubah teks input menjadi list S-box.

    Format yang didukung:
    1. Desimal:
       99, 124, 119, 123, 242, ...

    2. Heksadesimal:
       63 7C 77 7B F2 ...

    3. Format campuran dengan koma atau spasi.
    """
    cleaned = raw_input.replace(",", " ")
    tokens = cleaned.split()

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
    """
    Validasi S-box manual:
    - Harus tepat 256 nilai
    - Setiap nilai harus 0 sampai 255
    """
    if len(sbox) != SIZE:
        raise ValueError(
            f"Jumlah nilai S-box harus 256, tetapi terbaca {len(sbox)} nilai."
        )

    for index, value in enumerate(sbox):
        if not 0 <= value <= 255:
            raise ValueError(
                f"Nilai tidak valid pada indeks {index}: {value}. "
                "Nilai harus berada pada rentang 0 sampai 255."
            )


def input_multiline_sbox() -> list[int]:
    """
    Meminta input S-box secara manual dari terminal.
    Pengguna dapat menempel banyak baris.
    Input selesai saat pengguna mengetik END.
    """
    print()
    print("Masukkan 256 nilai S-box.")
    print("Format boleh desimal atau heksadesimal.")
    print("Contoh desimal     : 99, 124, 119, 123, ...")
    print("Contoh heksadesimal: 63 7C 77 7B F2 ...")
    print()
    print("Tempel seluruh S-box. Ketik END pada baris baru jika selesai.")
    print()

    lines = []

    while True:
        line = input()

        if line.strip().upper() == "END":
            break

        lines.append(line)

    raw_input = " ".join(lines)
    return parse_manual_sbox(raw_input)


# ============================================================
# 8. FAST WALSH-HADAMARD TRANSFORM
# ============================================================

def fwht(values: list[int]) -> list[int]:
    """
    Fast Walsh-Hadamard Transform.
    Digunakan untuk menghitung spektrum Walsh.
    """
    arr = values[:]
    h = 1
    length = len(arr)

    while h < length:
        for i in range(0, length, 2 * h):
            for j in range(i, i + h):
                x = arr[j]
                y = arr[j + h]

                arr[j] = x + y
                arr[j + h] = x - y

        h *= 2

    return arr


def boolean_nonlinearity(truth_table: list[int]) -> int:
    """
    Menghitung nonlinearity fungsi Boolean.

    Rumus:
    NL = 2^(n-1) - 1/2 * max(|Walsh|)
    """
    walsh_input = [1 if bit == 0 else -1 for bit in truth_table]
    spectrum = fwht(walsh_input)
    max_abs_walsh = max(abs(value) for value in spectrum)

    return (SIZE // 2) - (max_abs_walsh // 2)


# ============================================================
# 9. PARAMETER 1: NONLINEARITY
# ============================================================

def evaluate_nonlinearity(sbox: list[int]) -> dict:
    """
    Menghitung NL seluruh komponen Boolean non-nol:
    f_b(x) = b . S(x)

    Nilai NL S-box diambil dari nilai minimum.
    """
    values = []

    for output_mask in range(1, SIZE):
        truth_table = [
            parity(output_mask & sbox[x])
            for x in range(SIZE)
        ]

        nl = boolean_nonlinearity(truth_table)
        values.append(nl)

    return {
        "NL_min": min(values),
        "NL_max": max(values),
        "NL_avg": sum(values) / len(values)
    }


# ============================================================
# 10. PARAMETER 2: SAC
# ============================================================

def evaluate_sac(sbox: list[int]) -> dict:
    """
    Menghitung Strict Avalanche Criterion.

    SAC memeriksa probabilitas perubahan bit output
    ketika satu bit input dibalik.

    Nilai ideal mendekati 0.5.
    """
    matrix = []
    all_values = []

    for input_bit in range(N):
        flip_mask = 1 << input_bit
        row = []

        for output_bit in range(N):
            changes = 0

            for x in range(SIZE):
                difference = sbox[x] ^ sbox[x ^ flip_mask]
                changed = (difference >> output_bit) & 1
                changes += changed

            probability = changes / SIZE
            row.append(probability)
            all_values.append(probability)

        matrix.append(row)

    average = sum(all_values) / len(all_values)
    deviation = sum(abs(value - 0.5) for value in all_values) / len(all_values)

    return {
        "matrix": matrix,
        "SAC_avg": average,
        "SAC_deviation": deviation
    }


# ============================================================
# 11. PARAMETER 3: BIC-NL
# ============================================================

def evaluate_bic_nl(sbox: list[int]) -> dict:
    """
    Menghitung BIC-NL.

    Setiap pasangan dua bit output di-XOR:
    y_i XOR y_j

    Lalu dihitung nilai nonlinearitasnya.
    """
    matrix = [[0 for _ in range(N)] for _ in range(N)]
    values = []

    for i, j in combinations(range(N), 2):
        truth_table = [
            ((sbox[x] >> i) & 1) ^ ((sbox[x] >> j) & 1)
            for x in range(SIZE)
        ]

        nl = boolean_nonlinearity(truth_table)

        matrix[i][j] = nl
        matrix[j][i] = nl
        values.append(nl)

    return {
        "matrix": matrix,
        "BIC_NL_min": min(values),
        "BIC_NL_max": max(values),
        "BIC_NL_avg": sum(values) / len(values)
    }


# ============================================================
# 12. PARAMETER 4: BIC-SAC
# ============================================================

def evaluate_bic_sac(sbox: list[int]) -> dict:
    """
    Menghitung BIC-SAC.

    Untuk setiap pasangan bit output:
    y_i XOR y_j

    Diuji probabilitas perubahannya saat satu bit input dibalik.
    Nilai ideal mendekati 0.5.
    """
    matrix = [[0.0 for _ in range(N)] for _ in range(N)]
    pair_values = []

    for i, j in combinations(range(N), 2):
        pair_probabilities = []

        for input_bit in range(N):
            flip_mask = 1 << input_bit
            changes = 0

            for x in range(SIZE):
                first_value = (
                    ((sbox[x] >> i) & 1)
                    ^ ((sbox[x] >> j) & 1)
                )

                second_value = (
                    ((sbox[x ^ flip_mask] >> i) & 1)
                    ^ ((sbox[x ^ flip_mask] >> j) & 1)
                )

                changes += first_value ^ second_value

            probability = changes / SIZE
            pair_probabilities.append(probability)

        average_pair_probability = (
            sum(pair_probabilities) / len(pair_probabilities)
        )

        matrix[i][j] = average_pair_probability
        matrix[j][i] = average_pair_probability
        pair_values.append(average_pair_probability)

    average = sum(pair_values) / len(pair_values)
    deviation = sum(abs(value - 0.5) for value in pair_values) / len(pair_values)

    return {
        "matrix": matrix,
        "BIC_SAC_avg": average,
        "BIC_SAC_min": min(pair_values),
        "BIC_SAC_max": max(pair_values),
        "BIC_SAC_deviation": deviation
    }


# ============================================================
# 13. PARAMETER 5: LAP
# ============================================================

def evaluate_lap(sbox: list[int]) -> dict:
    """
    Menghitung Linear Approximation Probability.

    Rumus:
    LAP = max(|Walsh(a,b)|) / (2 * 2^n)

    Evaluasi dilakukan untuk:
    - input mask a != 0
    - output mask b != 0
    """
    max_abs_walsh = 0
    best_mask_pair = None

    for output_mask in range(1, SIZE):
        truth_table = [
            parity(output_mask & sbox[x])
            for x in range(SIZE)
        ]

        walsh_input = [1 if bit == 0 else -1 for bit in truth_table]
        spectrum = fwht(walsh_input)

        for input_mask in range(1, SIZE):
            current = abs(spectrum[input_mask])

            if current > max_abs_walsh:
                max_abs_walsh = current
                best_mask_pair = (input_mask, output_mask)

    lap_value = max_abs_walsh / (2 * SIZE)

    return {
        "LAP": lap_value,
        "max_abs_walsh": max_abs_walsh,
        "best_mask_pair": list(best_mask_pair) if best_mask_pair else None
    }


# ============================================================
# 14. PARAMETER 6: DAP
# ============================================================

def evaluate_dap(sbox: list[int]) -> dict:
    """
    Menghitung Differential Approximation Probability.

    DAP diperoleh dari nilai maksimum DDT:
    DAP = max_DDT_entry / 256
    """
    max_count = 0
    best_pair = None

    for dx in range(1, SIZE):
        counts = [0] * SIZE

        for x in range(SIZE):
            dy = sbox[x] ^ sbox[x ^ dx]
            counts[dy] += 1

        local_max = max(counts)

        if local_max > max_count:
            max_count = local_max
            best_pair = (dx, counts.index(local_max))

    dap_value = max_count / SIZE

    return {
        "DAP": dap_value,
        "max_DDT_entry": max_count,
        "best_difference_pair": list(best_pair) if best_pair else None
    }


# ============================================================
# 15. FUNGSI SKOR OPTIMASI
# ============================================================

def optimization_score(sbox: list[int]) -> dict:
    """
    Menentukan kualitas kandidat S-box saat pencarian otomatis.

    Skor kecil lebih baik.
    Fungsi objektif:
    Score = SAC deviation + BIC-SAC deviation
    """
    sac_result = evaluate_sac(sbox)
    bic_sac_result = evaluate_bic_sac(sbox)

    score = (
        sac_result["SAC_deviation"]
        + bic_sac_result["BIC_SAC_deviation"]
    )

    return {
        "score": score,
        "sac_result": sac_result,
        "bic_sac_result": bic_sac_result
    }


# ============================================================
# 16. PENCARIAN S-BOX TERBAIK
# ============================================================

def search_best_sbox(
    iterations: int = ITERATIONS,
    seed: int = SEED
) -> dict:
    """
    Mencari S-box terbaik dari beberapa kandidat.

    Setiap kandidat dibangun dari:
    - matriks affine input acak
    - konstanta affine input acak
    - matriks affine output acak
    - konstanta affine output acak
    """
    rng = random.Random(seed)
    best = None

    for iteration in range(1, iterations + 1):
        matrix_in = random_invertible_matrix(rng)
        matrix_out = random_invertible_matrix(rng)

        constant_in = rng.randrange(256)
        constant_out = rng.randrange(256)

        candidate = build_sbox(
            matrix_in,
            constant_in,
            matrix_out,
            constant_out
        )

        score_result = optimization_score(candidate)

        if best is None or score_result["score"] < best["score"]:
            best = {
                "iteration": iteration,
                "score": score_result["score"],
                "sbox": candidate,
                "matrix_in": matrix_in,
                "matrix_out": matrix_out,
                "constant_in": constant_in,
                "constant_out": constant_out
            }

    return best


# ============================================================
# 17. FORMAT CETAK OUTPUT (MODE TERMINAL)
# ============================================================

def print_sbox_hex(sbox: list[int]) -> None:
    print()
    print("S-BOX DALAM FORMAT HEKSADESIMAL")
    print("-" * 78)

    for start in range(0, SIZE, 16):
        row = sbox[start:start + 16]
        print(" ".join(f"{value:02X}" for value in row))


def print_float_matrix(matrix: list[list[float]]) -> None:
    for row in matrix:
        print("  ".join(f"{value:.4f}" for value in row))


def print_int_matrix(matrix: list[list[int]]) -> None:
    for row in matrix:
        print("  ".join(f"{value:3d}" for value in row))


def print_evaluation_results(sbox: list[int]) -> None:
    print_separator()
    print("HASIL EVALUASI S-BOX")
    print_separator()

    print("\nA. PEMERIKSAAN DASAR")
    print("Bijective              :", is_bijective(sbox))
    print("Jumlah fixed point     :", len(fixed_points(sbox)))
    print("Fixed point            :", fixed_points(sbox))
    print("Jumlah opposite fixed  :", len(opposite_fixed_points(sbox)))
    print("Opposite fixed point   :", opposite_fixed_points(sbox))

    nl_result = evaluate_nonlinearity(sbox)
    print("\nB. NONLINEARITY")
    print("NL minimum :", nl_result["NL_min"])
    print("NL maximum :", nl_result["NL_max"])
    print("NL average :", round(nl_result["NL_avg"], 6))

    sac_result = evaluate_sac(sbox)
    print("\nC. STRICT AVALANCHE CRITERION")
    print("SAC average   :", round(sac_result["SAC_avg"], 6))
    print("SAC deviation :", round(sac_result["SAC_deviation"], 6))
    print("SAC matrix:")
    print_float_matrix(sac_result["matrix"])

    bic_nl_result = evaluate_bic_nl(sbox)
    print("\nD. BIC-NL")
    print("BIC-NL minimum :", bic_nl_result["BIC_NL_min"])
    print("BIC-NL maximum :", bic_nl_result["BIC_NL_max"])
    print("BIC-NL average :", round(bic_nl_result["BIC_NL_avg"], 6))
    print("BIC-NL matrix:")
    print_int_matrix(bic_nl_result["matrix"])

    bic_sac_result = evaluate_bic_sac(sbox)
    print("\nE. BIC-SAC")
    print("BIC-SAC average   :", round(bic_sac_result["BIC_SAC_avg"], 6))
    print("BIC-SAC minimum   :", round(bic_sac_result["BIC_SAC_min"], 6))
    print("BIC-SAC maximum   :", round(bic_sac_result["BIC_SAC_max"], 6))
    print("BIC-SAC deviation :", round(bic_sac_result["BIC_SAC_deviation"], 6))
    print("BIC-SAC matrix:")
    print_float_matrix(bic_sac_result["matrix"])

    lap_result = evaluate_lap(sbox)
    print("\nF. LINEAR APPROXIMATION PROBABILITY")
    print("LAP                    :", lap_result["LAP"])
    print("Maximum absolute Walsh :", lap_result["max_abs_walsh"])
    print("Best mask pair         :", lap_result["best_mask_pair"])

    dap_result = evaluate_dap(sbox)
    print("\nG. DIFFERENTIAL APPROXIMATION PROBABILITY")
    print("DAP                  :", dap_result["DAP"])
    print("Maximum DDT entry    :", dap_result["max_DDT_entry"])
    print("Best difference pair :", dap_result["best_difference_pair"])


# ============================================================
# 18. MODE KONSTRUKSI OTOMATIS (TERMINAL)
# ============================================================

def automatic_mode() -> None:
    print_separator()
    print("MODE 1: KONSTRUKSI S-BOX OTOMATIS")
    print_separator()

    print(f"Jumlah kandidat diuji : {ITERATIONS}")
    print(f"Seed eksperimen       : {SEED}")
    print()

    best = search_best_sbox()

    print("Kandidat terbaik ditemukan.")
    print("Iterasi terbaik         :", best["iteration"])
    print("Skor optimasi           :", round(best["score"], 6))
    print("Konstanta affine input  :", best["constant_in"])
    print("Konstanta affine output :", best["constant_out"])

    sbox = best["sbox"]

    print_sbox_hex(sbox)
    print_evaluation_results(sbox)


# ============================================================
# 19. MODE INPUT MANUAL (TERMINAL)
# ============================================================

def manual_mode() -> None:
    print_separator()
    print("MODE 2: INPUT S-BOX MANUAL")
    print_separator()

    try:
        sbox = input_multiline_sbox()

        print()
        print("S-box berhasil dibaca dan divalidasi.")

        print_sbox_hex(sbox)
        print_evaluation_results(sbox)

    except ValueError as error:
        print()
        print("Terjadi kesalahan pada input:")
        print(error)


# ============================================================
# 20. MENU UTAMA (TERMINAL)
# ============================================================

def main() -> None:
    print_separator()
    print("PROJECT KONSTRUKSI DAN EVALUASI S-BOX GF(2^8)")
    print_separator()

    print("Pilih mode yang ingin dijalankan:")
    print("1. Konstruksi S-box otomatis")
    print("2. Input S-box manual")
    print()

    choice = input("Masukkan pilihan [1/2]: ").strip()

    if choice == "1":
        automatic_mode()

    elif choice == "2":
        manual_mode()

    else:
        print("Pilihan tidak valid. Program dihentikan.")


# ============================================================
# 21. MODE API — digunakan oleh web app (api.php)
#     Input : JSON dari stdin
#     Output: JSON ke stdout
#
#     Jalankan: python sbox_engine.py --api
# ============================================================

def api_mode() -> None:
    """
    Mode JSON untuk integrasi web.
    Menerima JSON dari stdin, mengembalikan JSON ke stdout.

    Format input JSON:
      Mode otomatis : {"mode": "auto", "iterations": 300, "seed": 20260518}
      Mode manual   : {"mode": "manual", "sbox": [99, 124, 119, ...]}
    """
    try:
        raw = sys.stdin.read()
        data = json.loads(raw)
        mode = data.get("mode", "manual")

        if mode == "auto":
            iterations = int(data.get("iterations", ITERATIONS))
            seed       = int(data.get("seed", SEED))

            best = search_best_sbox(iterations, seed)
            sbox = best["sbox"]

            meta = {
                "mode": "auto",
                "iteration":        best["iteration"],
                "score":            best["score"],
                "total_iterations": iterations,
                "seed":             seed,
                "constant_in":      best["constant_in"],
                "constant_out":     best["constant_out"]
            }

        else:  # manual
            sbox = data.get("sbox", [])
            validate_manual_sbox(sbox)
            meta = {"mode": "manual"}

        result = {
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
        error_response = {"error": str(e)}
        sys.stdout.write(json.dumps(error_response))
        sys.exit(1)


# ============================================================
# 22. EKSEKUSI PROGRAM
# ============================================================

if __name__ == "__main__":
    if "--api" in sys.argv:
        api_mode()
    elif "--pyodide" not in sys.argv:
        main()
    # --pyodide: hanya mendefinisikan fungsi, tidak menjalankan apapun
    # (digunakan saat script dimuat oleh Pyodide di browser)
