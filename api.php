<?php
/**
 * api.php
 * ============================================================
 * PHP backend yang memanggil sbox_engine.py via subprocess
 * Menerima JSON POST → jalankan Python → kembalikan JSON
 * ============================================================
 */

// Header CORS & JSON
header('Content-Type: application/json; charset=utf-8');
header('Access-Control-Allow-Origin: *');
header('Access-Control-Allow-Methods: POST, OPTIONS');
header('Access-Control-Allow-Headers: Content-Type');

// Handle preflight OPTIONS request
if ($_SERVER['REQUEST_METHOD'] === 'OPTIONS') {
    http_response_code(200);
    exit;
}

// Timeout lebih lama (300 iterasi bisa butuh waktu)
set_time_limit(300);
ini_set('max_execution_time', 300);

// ─── Fungsi helper ──────────────────────────────────────────

function jsonError(string $message, int $code = 500): void
{
    http_response_code($code);
    echo json_encode(['error' => $message], JSON_UNESCAPED_UNICODE);
    exit;
}

function findPython(): ?string
{
    // Coba berbagai nama perintah Python yang umum di Windows
    $candidates = ['python', 'python3', 'py'];

    foreach ($candidates as $cmd) {
        $output = @shell_exec($cmd . ' --version 2>&1');
        if ($output && stripos($output, 'Python') !== false) {
            return $cmd;
        }
    }

    return null;
}

// ─── Validasi request ────────────────────────────────────────

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    jsonError('Hanya menerima POST request.', 405);
}

$rawBody = file_get_contents('php://input');
if (!$rawBody) {
    jsonError('Request body kosong.', 400);
}

$inputData = json_decode($rawBody, true);
if (json_last_error() !== JSON_ERROR_NONE) {
    jsonError('JSON tidak valid: ' . json_last_error_msg(), 400);
}

$mode = $inputData['mode'] ?? 'manual';
if (!in_array($mode, ['auto', 'manual'])) {
    jsonError("Mode tidak dikenal: {$mode}", 400);
}

// ─── Cari Python ─────────────────────────────────────────────

$pythonCmd = findPython();
if (!$pythonCmd) {
    jsonError(
        'Python tidak ditemukan. ' .
        'Pastikan Python sudah terinstall dan bisa dipanggil ' .
        'dengan perintah "python" dari terminal.'
    );
}

// ─── Path script Python ──────────────────────────────────────

$scriptPath = __DIR__ . DIRECTORY_SEPARATOR . 'sbox_engine.py';

if (!file_exists($scriptPath)) {
    jsonError('File sbox_engine.py tidak ditemukan di: ' . $scriptPath);
}

// ─── Jalankan Python via proc_open ───────────────────────────

$command = $pythonCmd . ' ' . escapeshellarg($scriptPath) . ' --api';

$descriptors = [
    0 => ['pipe', 'r'],   // stdin  ← kita tulis JSON ke sini
    1 => ['pipe', 'w'],   // stdout ← kita baca hasil dari sini
    2 => ['pipe', 'w'],   // stderr ← tangkap error
];

$process = proc_open($command, $descriptors, $pipes, __DIR__);

if (!is_resource($process)) {
    jsonError('Gagal membuka proses Python.');
}

// Tulis JSON input ke stdin Python
fwrite($pipes[0], $rawBody);
fclose($pipes[0]);

// Baca output dari Python
$output = stream_get_contents($pipes[1]);
$errors = stream_get_contents($pipes[2]);

fclose($pipes[1]);
fclose($pipes[2]);

$exitCode = proc_close($process);

// ─── Cek hasil ───────────────────────────────────────────────

if ($exitCode !== 0) {
    // Python mengembalikan exit code selain 0
    $errorMsg = trim($errors) ?: 'Python keluar dengan kode: ' . $exitCode;

    // Jika Python tetap mengembalikan JSON error, teruskan
    if ($output) {
        $decoded = json_decode($output, true);
        if ($decoded && isset($decoded['error'])) {
            jsonError($decoded['error']);
        }
    }

    jsonError('Kesalahan Python: ' . $errorMsg);
}

if (!$output) {
    jsonError('Python tidak menghasilkan output apapun. stderr: ' . trim($errors));
}

// Validasi output JSON dari Python
$result = json_decode($output, true);
if (json_last_error() !== JSON_ERROR_NONE) {
    jsonError('Output Python bukan JSON valid. Output: ' . substr($output, 0, 200));
}

// ─── Kirim hasil ke browser ──────────────────────────────────

echo json_encode($result, JSON_UNESCAPED_UNICODE | JSON_PRESERVE_ZERO_FRACTION);
