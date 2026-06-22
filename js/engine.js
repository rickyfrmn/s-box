'use strict';
/**
 * engine.js — Pyodide Worker Manager (Multi-Mode)
 * Mengelola komunikasi dengan worker.js untuk 3 mode S-box
 */

// ─── Konstanta dinamis (diperbarui saat mode berubah) ──────────────
let N    = 8;
let SIZE = 256;

const ITERATIONS_DEFAULT = 300;
const SEED_DEFAULT       = 20260518;

// Mode aktif: '4bit' | '8bit' | 'custom'
let CURRENT_MODE = '8bit';

// AES S-box (untuk tombol "Load AES")
const AES_SBOX = [
    0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,
    0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
    0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,
    0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
    0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,
    0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
    0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,
    0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
    0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,
    0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
    0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,
    0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
    0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,
    0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
    0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,
    0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16
];

// ─── Worker State ──────────────────────────────────────────────────
let _worker       = null;
let _workerReady  = false;
let _pending      = {};
let _callId       = 0;

function _startWorker() {
    if (_worker) return;
    _worker = new Worker('js/worker.js');

    _worker.onmessage = function (e) {
        const msg = e.data;
        switch (msg.type) {
            case 'init_progress':
                if (typeof window.onPyodideProgress === 'function')
                    window.onPyodideProgress(msg.pct, msg.message);
                break;
            case 'ready':
                _workerReady = true;
                if (typeof window.onPyodideReady === 'function')
                    window.onPyodideReady();
                break;
            case 'init_error':
                if (typeof window.onPyodideError === 'function')
                    window.onPyodideError(msg.error);
                break;
            case 'engine_loaded':
                if (typeof window.onEngineLoaded === 'function')
                    window.onEngineLoaded(msg.mode);
                break;
            case 'progress': {
                const cb = _pending[msg.id];
                if (cb && cb.onProgress) cb.onProgress(msg.pct, msg.message);
                break;
            }
            case 'result': {
                const cb = _pending[msg.id];
                if (cb) { cb.resolve(msg.data); delete _pending[msg.id]; }
                break;
            }
            case 'error': {
                const cb = _pending[msg.id];
                if (cb) { cb.reject(new Error(msg.error)); delete _pending[msg.id]; }
                break;
            }
        }
    };
    _worker.onerror = function (e) {
        if (typeof window.onPyodideError === 'function')
            window.onPyodideError('Worker error: ' + e.message);
    };
}

function _post(message, onProgress) {
    return new Promise((resolve, reject) => {
        const id = ++_callId;
        _pending[id] = { resolve, reject, onProgress };
        _worker.postMessage({ ...message, id });
    });
}


// ─── API Publik ────────────────────────────────────────────────────

/**
 * Ganti mode engine (4bit / 8bit / custom)
 * Memuat Python file baru jika berbeda dari sebelumnya
 */
async function setMode(mode) {
    CURRENT_MODE = mode;
    // Update N dan SIZE dari config
    const nMap = { '4bit': 4, '8bit': 8, 'custom': null };
    if (nMap[mode] !== null) {
        N    = nMap[mode];
        SIZE = 1 << N;
    }
    // Beritahu worker untuk preload engine (opsional, bisa lazy)
    return _post({ type: 'load_engine', mode });
}

async function search_best_sbox(iterations, seed, onProgress) {
    let simPct = 5, sim = null;
    if (onProgress) {
        sim = setInterval(() => {
            simPct = Math.min(simPct + (simPct < 40 ? 2.5 : simPct < 70 ? 1 : 0.3), 88);
            onProgress(Math.round(simPct));
        }, 280);
    }
    try {
        const result = await _post(
            { type: 'auto', mode: CURRENT_MODE, iterations, seed },
            (pct) => {
                if (sim) { clearInterval(sim); sim = null; }
                if (onProgress) onProgress(pct);
            }
        );
        if (sim) clearInterval(sim);
        if (onProgress) onProgress(100);
        // Sinkronkan N dan SIZE dari hasil Python
        if (result.n) { N = result.n; SIZE = result.size; }
        return result;
    } catch(e) {
        if (sim) clearInterval(sim);
        throw e;
    }
}

async function full_evaluate(sbox, customN) {
    const payload = { type: 'manual', mode: CURRENT_MODE, sbox };
    if (CURRENT_MODE === 'custom' && customN) payload.n = customN;
    const result = await _post(payload);
    if (result.n) { N = result.n; SIZE = result.size; }
    return result;
}

function parse_manual_sbox(raw, expectedSize) {
    const sz      = expectedSize || SIZE;
    const cleaned = raw.replace(/,/g, ' ').replace(/\s+/g, ' ').trim();
    const tokens  = cleaned.split(' ').filter(t => t.length > 0);

    const sbox = tokens.map((token, idx) => {
        let val;
        if (/^0x/i.test(token))           val = parseInt(token, 16);
        else if (/[A-Fa-f]/.test(token))  val = parseInt(token, 16);
        else                               val = parseInt(token, 10);
        if (isNaN(val))
            throw new Error(`Token tidak valid pada posisi ${idx + 1}: "${token}"`);
        return val;
    });

    if (sbox.length !== sz)
        throw new Error(`Jumlah nilai harus ${sz}, terbaca ${sbox.length}.`);

    sbox.forEach((val, idx) => {
        if (val < 0 || val > sz - 1)
            throw new Error(`Nilai tidak valid pada indeks ${idx}: ${val} (harus 0–${sz-1}).`);
    });

    return sbox;
}

// ─── Mulai worker saat script dimuat ──────────────────────────────
_startWorker();
