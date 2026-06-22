'use strict';
/**
 * worker.js — Multi-Mode Pyodide Web Worker
 * Mendukung 3 engine Python: sbox_4bit, sbox_engine (8-bit), sbox_custom
 */

importScripts('https://cdn.jsdelivr.net/pyodide/v0.27.0/full/pyodide.js');

let pyodide       = null;
let loadedMode    = null;   // '4bit' | '8bit' | 'custom'

// ─── Map mode → file Python ──────────────────────────────────────────
const ENGINE_FILES = {
    '4bit':   '../sbox_4bit.py',
    '8bit':   '../sbox_engine.py',
    'custom': '../sbox_custom.py'
};

// ─── Inisialisasi Pyodide (satu kali) ────────────────────────────────
const pyodideReady = (async () => {
    self.postMessage({ type: 'init_progress', pct: 10, message: 'Memuat runtime Pyodide...' });

    pyodide = await loadPyodide({
        indexURL: 'https://cdn.jsdelivr.net/pyodide/v0.27.0/full/'
    });

    self.postMessage({ type: 'init_progress', pct: 50, message: 'Pyodide siap. Memuat engine 8-bit...' });

    // Muat engine default (8-bit) saat startup
    await loadEngine('8bit');

    self.postMessage({ type: 'init_progress', pct: 100, message: 'Python siap!' });
    self.postMessage({ type: 'ready' });
})();


// ─── Loader engine Python (lazy, hanya reload jika mode berubah) ─────
async function loadEngine(mode) {
    if (mode === loadedMode) return;

    self.postMessage({ type: 'init_progress', pct: 70, message: `Memuat engine ${mode}...` });

    const url  = ENGINE_FILES[mode];
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(`Gagal memuat ${url} (HTTP ${resp.status})`);

    const code = await resp.text();

    // Set argv → cegah eksekusi main()/api_mode()
    pyodide.runPython("import sys; sys.argv = ['sbox', '--pyodide']");
    pyodide.runPython(code);

    // Definisikan helper evaluasi sesuai mode
    if (mode === 'custom') {
        // Custom: perlu set_n(n) sebelum evaluate
        pyodide.runPython(`
import json as _json

def _evaluate_full(sbox_list, meta_dict, n=None):
    if n is not None:
        set_n(n)
    sbox_list = list(sbox_list)
    return _json.dumps({
        'n':              N,
        'size':           SIZE,
        'sbox':           sbox_list,
        'bijective':      is_bijective(sbox_list),
        'fixed':          fixed_points(sbox_list),
        'opposite_fixed': opposite_fixed_points(sbox_list),
        'nl':             evaluate_nonlinearity(sbox_list),
        'sac':            evaluate_sac(sbox_list),
        'bic_nl':         evaluate_bic_nl(sbox_list),
        'bic_sac':        evaluate_bic_sac(sbox_list),
        'lap':            evaluate_lap(sbox_list),
        'dap':            evaluate_dap(sbox_list),
        'meta':           meta_dict
    })
`);
    } else {
        // 4-bit & 8-bit: N sudah terdefinisi di file Python
        pyodide.runPython(`
import json as _json

def _evaluate_full(sbox_list, meta_dict, n=None):
    sbox_list = list(sbox_list)
    return _json.dumps({
        'n':              N,
        'size':           SIZE,
        'sbox':           sbox_list,
        'bijective':      is_bijective(sbox_list),
        'fixed':          fixed_points(sbox_list),
        'opposite_fixed': opposite_fixed_points(sbox_list),
        'nl':             evaluate_nonlinearity(sbox_list),
        'sac':            evaluate_sac(sbox_list),
        'bic_nl':         evaluate_bic_nl(sbox_list),
        'bic_sac':        evaluate_bic_sac(sbox_list),
        'lap':            evaluate_lap(sbox_list),
        'dap':            evaluate_dap(sbox_list),
        'meta':           meta_dict
    })
`);
    }

    loadedMode = mode;
    self.postMessage({ type: 'engine_loaded', mode });
}


// ─── Handler pesan dari main thread ──────────────────────────────────
self.onmessage = async function (e) {
    const { id, type, mode } = e.data;

    try {
        await pyodideReady;

        // ── Ganti engine (saat user pindah mode) ──
        if (type === 'load_engine') {
            await loadEngine(mode);
            self.postMessage({ id, type: 'result', data: { ok: true, mode } });
            return;
        }

        // ── Konstruksi otomatis ────────────────────
        if (type === 'auto') {
            const { iterations, seed } = e.data;
            await loadEngine(mode || '8bit');

            self.postMessage({ id, type: 'progress', pct: 5,
                message: `Mencari S-box terbaik (${iterations} kandidat)...` });

            const jsonStr = pyodide.runPython(`
_best = search_best_sbox(${iterations}, ${seed})
_sbox = _best['sbox']
_evaluate_full(_sbox, {
    'mode':             'auto',
    'iteration':        _best['iteration'],
    'score':            _best['score'],
    'total_iterations': ${iterations},
    'seed':             ${seed},
    'constant_in':      _best['constant_in'],
    'constant_out':     _best['constant_out']
})
`);
            self.postMessage({ id, type: 'result', data: JSON.parse(jsonStr) });
            return;
        }

        // ── Evaluasi manual ───────────────────────
        if (type === 'manual') {
            const { sbox, n } = e.data;
            await loadEngine(mode || '8bit');

            self.postMessage({ id, type: 'progress', pct: 5,
                message: 'Mengevaluasi parameter...' });

            pyodide.globals.set('_input_sbox', pyodide.toPy(sbox));
            const nArg = (mode === 'custom' && n) ? n : 'None';

            const jsonStr = pyodide.runPython(
                `_evaluate_full(list(_input_sbox), {'mode': 'manual'}, ${nArg})`
            );
            self.postMessage({ id, type: 'result', data: JSON.parse(jsonStr) });
            return;
        }

        throw new Error(`Tipe pesan tidak dikenal: ${type}`);

    } catch (err) {
        self.postMessage({ id, type: 'error', error: err.message || String(err) });
    }
};
