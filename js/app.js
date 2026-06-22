'use strict';
/**
 * app.js
 * ============================================================
 * UI Controller — mengelola tampilan dan interaksi pengguna
 * Bergantung pada engine.js yang di-load sebelumnya
 * ============================================================
 */

// ============================================================
// STATE GLOBAL
// ============================================================
let currentSbox    = null;
let currentResults = null;
let currentCipherMode = '8bit';   // '4bit' | '8bit' | 'custom'


// ============================================================
// MODE SWITCHING (auto / manual)
// ============================================================
function switchMode(mode) {
    // Jangan bisa pindah ke Auto jika cipher mode = custom
    if (mode === 'auto' && currentCipherMode === 'custom') return;

    document.querySelectorAll('.tab').forEach(t => t.classList.remove('active'));
    document.querySelectorAll('.mode-panel').forEach(p => p.classList.add('hidden'));
    document.getElementById(`tab-${mode}`).classList.add('active');
    document.getElementById(`panel-${mode}`).classList.remove('hidden');
    hideResults();
}


// ============================================================
// CIPHER MODE SWITCHING (4bit / 8bit / custom)
// ============================================================
async function switchCipherMode(mode) {
    if (mode === currentCipherMode) return;
    currentCipherMode = mode;

    // Update cipher-btn active state
    document.querySelectorAll('.cipher-btn').forEach(b => b.classList.remove('active'));
    document.getElementById(`cipher-${mode}`).classList.add('active');

    // Custom mode: sembunyikan tab Auto, paksa ke Manual
    const tabAuto = document.getElementById('tab-auto');
    if (mode === 'custom') {
        tabAuto.classList.add('tab-disabled');
        tabAuto.disabled = true;
        switchMode('manual');
    } else {
        tabAuto.classList.remove('tab-disabled');
        tabAuto.disabled = false;
    }

    // Tampilkan / sembunyikan custom-N input
    const customNRow = document.getElementById('custom-n-row');
    if (customNRow) {
        customNRow.classList.toggle('hidden', mode !== 'custom');
    }

    // Sembunyikan Load AES button jika bukan 8-bit
    const loadAesBtn = document.querySelector('[onclick="loadAesSbox()"]');
    if (loadAesBtn) loadAesBtn.style.display = mode === '8bit' ? '' : 'none';

    // Update info header & hint
    _updateHeaderInfo(mode);
    _updateManualHint(mode);

    // Bersihkan hasil sebelumnya
    hideResults();
    clearMetaBar();

    // Beritahu engine.js untuk ganti mode (lazy load Python file)
    try {
        const pyoMsg = document.getElementById('pyodide-msg');
        const pyoBanner = document.getElementById('pyodide-banner');
        if (pyoMsg)   { pyoMsg.textContent = `Memuat engine ${mode}...`; }
        if (pyoBanner){ pyoBanner.classList.remove('hidden', 'ready', 'error'); }

        await setMode(mode);

        if (pyoMsg)   { pyoMsg.textContent = `\u2713 Engine ${mode} siap`; }
        if (pyoBanner){ pyoBanner.classList.add('ready'); setTimeout(() => pyoBanner.classList.add('hidden'), 1500); }
    } catch (err) {
        console.error('Gagal ganti engine:', err);
    }
}

function _updateHeaderInfo(mode) {
    const configs = {
        '4bit':   { gf: 'GF(2\u2074)', size: '16 elemen',  poly: 'x\u2074+x+1' },
        '8bit':   { gf: 'GF(2\u2078)', size: '256 elemen', poly: 'x\u2078+x\u2074+x\u00b3+x+1' },
        'custom': { gf: 'Custom N-bit', size: '2^N elemen', poly: 'N bebas' }
    };
    const c = configs[mode] || configs['8bit'];
    const pillGf   = document.getElementById('pill-gf');
    const pillSize = document.getElementById('pill-size');
    const sub      = document.getElementById('header-sub');
    if (pillGf)   pillGf.textContent   = c.gf;
    if (pillSize) pillSize.textContent  = c.size;
    if (sub && mode !== 'custom') {
        sub.innerHTML = `Model: S(x) = A<sub>out</sub>( GF<sup>\u22121</sup>( A<sub>in</sub>(x) ) ) &nbsp;\u00b7&nbsp; Polinomial: ${c.poly}`;
    } else if (sub) {
        sub.innerHTML = 'Evaluasi S-box dengan ukuran bit N yang bisa dikonfigurasi';
    }
}

function _updateManualHint(mode) {
    const hints = {
        '4bit':   { count: '16 nilai',  dec: '0, 1, 14, 8, ...', hex: '0 1 E 8 ...' },
        '8bit':   { count: '256 nilai', dec: '99, 124, 119, 123, ...', hex: '63 7C 77 7B F2 ...' },
        'custom': { count: 'N nilai (sesuai N di bawah)', dec: 'nilai desimal 0..2^N-1', hex: 'nilai hex 00..FF' }
    };
    const h = hints[mode] || hints['8bit'];
    const hintCount = document.getElementById('hint-count');
    const exDec     = document.getElementById('ex-decimal');
    const exHex     = document.getElementById('ex-hex');
    const textarea  = document.getElementById('sbox-input');
    if (hintCount) hintCount.textContent = h.count;
    if (exDec)     exDec.textContent     = h.dec;
    if (exHex)     exHex.textContent     = h.hex;
    if (textarea)  textarea.placeholder  = `Tempel nilai S-box di sini...\nDesimal: ${h.dec}\nHex: ${h.hex}`;

    // Update custom-n-size span saat N berubah
    if (mode === 'custom') {
        const nInput = document.getElementById('custom-n');
        if (nInput) {
            const updateSize = () => {
                const nVal = parseInt(nInput.value) || 6;
                const sizeSpan = document.getElementById('custom-n-size');
                if (sizeSpan) sizeSpan.textContent = `${1 << nVal} nilai`;
            };
            nInput.addEventListener('input', updateSize);
            updateSize();
        }
    }
}

function hideResults() {
    document.getElementById('results-section').classList.add('hidden');
}

function showResults() {
    const el = document.getElementById('results-section');
    el.classList.remove('hidden');
    setTimeout(() => el.scrollIntoView({ behavior: 'smooth', block: 'start' }), 100);
}


// ============================================================
// MODE OTOMATIS
// ============================================================
async function runAutoMode() {
    const iterations = parseInt(document.getElementById('input-iterations').value) || ITERATIONS_DEFAULT;
    const seed       = parseInt(document.getElementById('input-seed').value)       || SEED_DEFAULT;

    if (iterations < 1 || iterations > 10000) {
        alert('Jumlah iterasi harus antara 1 dan 10.000.');
        return;
    }

    const btn  = document.getElementById('btn-generate');
    btn.disabled = true;
    btn.innerHTML = '<span class="spinner"></span> Menjalankan Python...';

    showProgress(`Menjalankan Python · ${iterations} iterasi...`);
    hideResults();
    clearMetaBar();

    try {
        // search_best_sbox kini memanggil api.php → Python
        // Mengembalikan hasil lengkap (sbox + semua parameter + meta)
        const results = await search_best_sbox(iterations, seed, (pct) => {
            updateProgressPct(pct, `Menjalankan Python · ${iterations} iterasi...`);
        });

        currentSbox    = results.sbox;
        currentResults = results;

        renderResults(results);
        hideProgress();
        showResults();

    } catch (err) {
        console.error(err);
        hideProgress();
        showAutoError(err.message);
    } finally {
        btn.disabled = false;
        btn.innerHTML = '<span class="btn-icon">⚡</span> Generate S-Box Terbaik';
    }
}


// ============================================================
// PROGRESS BAR
// ============================================================
function showProgress(label) {
    document.getElementById('progress-container').classList.remove('hidden');
    document.getElementById('progress-text').textContent = label || 'Memproses...';
    document.getElementById('progress-meta').textContent = 'Python sedang berjalan di server...';
    updateProgressPct(0);
}

function hideProgress() {
    document.getElementById('progress-container').classList.add('hidden');
}

function updateProgressPct(pct, label) {
    document.getElementById('progress-fill').style.width = `${pct}%`;
    document.getElementById('progress-pct').textContent  = `${pct}%`;
    if (label) document.getElementById('progress-text').textContent = label;
    if (pct === 100) {
        document.getElementById('progress-meta').textContent = 'Selesai!';
    }
}

function showAutoError(msg) {
    const container = document.getElementById('panel-auto');
    let box = document.getElementById('auto-error');
    if (!box) {
        box = document.createElement('div');
        box.id = 'auto-error';
        box.className = 'error-box';
        container.appendChild(box);
    }
    box.textContent = msg;
    box.classList.remove('hidden');
}


// ============================================================
// MODE MANUAL
// ============================================================
async function runManualMode() {
    const raw    = document.getElementById('sbox-input').value;
    const errBox = document.getElementById('manual-error');
    errBox.classList.add('hidden');
    hideResults();
    clearMetaBar();

    if (!raw.trim()) {
        showError('Masukkan nilai S-box terlebih dahulu.');
        return;
    }

    // Untuk custom mode: ambil N dari input
    let customN = null;
    if (currentCipherMode === 'custom') {
        customN = parseInt(document.getElementById('custom-n')?.value) || 6;
        if (customN < 3 || customN > 12) {
            showError('N harus antara 3 dan 12.');
            return;
        }
    }

    const expectedSize = currentCipherMode === 'custom'
        ? (1 << customN)
        : (currentCipherMode === '4bit' ? 16 : 256);

    const btn = document.getElementById('btn-eval');
    btn.disabled    = true;
    btn.textContent = '\u23F3 Menjalankan Python...';

    try {
        const sbox = parse_manual_sbox(raw, expectedSize);

        const results = await full_evaluate(sbox, customN);

        currentSbox    = sbox;
        currentResults = results;

        renderResults(results);
        showResults();

    } catch (err) {
        showError(err.message);
    } finally {
        btn.disabled    = false;
        btn.textContent = '\uD83D\uDD0D Evaluasi S-Box';
    }
}

function showError(msg) {
    const errBox = document.getElementById('manual-error');
    errBox.textContent = msg;
    errBox.classList.remove('hidden');
}

function loadAesSbox() {
    const hex = AES_SBOX
        .map(v => v.toString(16).padStart(2, '0').toUpperCase())
        .join(' ');
    document.getElementById('sbox-input').value = hex;
}

function clearManual() {
    document.getElementById('sbox-input').value = '';
    document.getElementById('manual-error').classList.add('hidden');
    hideResults();
}


// ============================================================
// COPY & EXPORT
// ============================================================
function copySbox() {
    if (!currentSbox) return;
    const hex = currentSbox
        .map(v => v.toString(16).padStart(2, '0').toUpperCase())
        .join(' ');
    navigator.clipboard.writeText(hex).then(() => {
        const btn = document.getElementById('btn-copy');
        const orig = btn.textContent;
        btn.textContent = '✓ Tersalin!';
        btn.style.color = '#22c55e';
        setTimeout(() => { btn.textContent = orig; btn.style.color = ''; }, 2000);
    });
}

function exportResults() {
    if (!currentResults) return;
    const data = JSON.stringify(currentResults, null, 2);
    const blob = new Blob([data], { type: 'application/json' });
    const url  = URL.createObjectURL(blob);
    const a    = document.createElement('a');
    a.href     = url;
    a.download = 'sbox_evaluation.json';
    a.click();
    URL.revokeObjectURL(url);
}

function clearMetaBar() {
    const bar = document.getElementById('meta-bar');
    if (bar) bar.remove();
}


// ============================================================
// RENDER SEMUA HASIL
// ============================================================
function renderResults(results) {
    renderMeta(results);
    renderSboxTable(results.sbox);
    renderBasicChecks(results);
    renderParamCards(results);
    renderMatrices(results);
}


// ============================================================
// RENDER META-INFO (MODE OTOMATIS)
// ============================================================
function renderMeta(results) {
    const { meta } = results;
    if (!meta || meta.mode !== 'auto') return;

    const existing = document.getElementById('meta-bar');
    if (existing) existing.remove();

    const bar = document.createElement('div');
    bar.id        = 'meta-bar';
    bar.className = 'meta-bar';
    bar.innerHTML = `
        <div class="meta-item"><span class="meta-label">Iterasi terpilih</span><strong>${meta.iteration} / ${meta.total_iterations}</strong></div>
        <div class="meta-item"><span class="meta-label">Skor optimasi</span><strong>${meta.score.toFixed(6)}</strong></div>
        <div class="meta-item"><span class="meta-label">Seed</span><strong>${meta.seed}</strong></div>
        <div class="meta-item"><span class="meta-label">Konstanta A_in</span><strong>0x${meta.constant_in.toString(16).toUpperCase().padStart(2,'0')}</strong></div>
        <div class="meta-item"><span class="meta-label">Konstanta A_out</span><strong>0x${meta.constant_out.toString(16).toUpperCase().padStart(2,'0')}</strong></div>
    `;
    document.getElementById('results-section').prepend(bar);
}


// ============================================================
// RENDER TABEL S-BOX (adaptif berdasarkan N dan SIZE)
// ============================================================
function renderSboxTable(sbox) {
    const thead = document.querySelector('#sbox-table thead');
    const tbody = document.querySelector('#sbox-table tbody');

    // Hitung grid berdasarkan SIZE (dari engine.js)
    const cols     = Math.min(16, 1 << Math.ceil(N / 2));
    const numRows  = SIZE / cols;
    const hexDigs  = Math.max(1, Math.ceil(N / 4));

    // Update label dimensi
    const dimLabel = document.getElementById('sbox-dim-label');
    if (dimLabel) dimLabel.textContent = `${numRows}\u00d7${cols}`;

    // Header
    let hRow = '<tr><th class="sbox-corner">\u2193\\\u2192</th>';
    for (let c = 0; c < cols; c++) {
        hRow += `<th class="sbox-col-hdr">${c.toString(16).toUpperCase()}</th>`;
    }
    thead.innerHTML = hRow + '</tr>';

    // Body
    let rows = '';
    for (let r = 0; r < numRows; r++) {
        rows += `<tr><th class="sbox-row-hdr">${r.toString(16).toUpperCase()}</th>`;
        for (let c = 0; c < cols; c++) {
            const idx = r * cols + c;
            const val = sbox[idx];
            const hex = val.toString(16).toUpperCase().padStart(hexDigs, '0');
            rows += `<td class="sbox-cell" title="[${idx.toString(16).toUpperCase().padStart(hexDigs,'0')}] \u2192 ${hex}">${hex}</td>`;
        }
        rows += '</tr>';
    }
    tbody.innerHTML = rows;
}


// ============================================================
// RENDER PEMERIKSAAN DASAR
// ============================================================
function renderBasicChecks(results) {
    const { bijective, fixed, opposite_fixed } = results;
    const hDigs = Math.max(1, Math.ceil(N / 4));

    const fmtList = (arr) => arr.length === 0 ? '\u2014'
        : arr.slice(0, 8).map(v => '0x' + v.toString(16).toUpperCase().padStart(hDigs,'0')).join(', ')
          + (arr.length > 8 ? ` (+${arr.length - 8})` : '');

    const oppLabel = N === 8 ? 'S(x) = x\u2295FF' : `S(x) = x\u2295${(SIZE-1).toString(16).toUpperCase()}`;

    document.getElementById('basic-checks').innerHTML = `
        <div class="check-card ${bijective ? 'ok' : 'bad'}">
            <div class="check-icon">${bijective ? '\u2713' : '\u2717'}</div>
            <div class="check-body">
                <div class="check-label">Bijective</div>
                <div class="check-value">${bijective ? `Ya (${SIZE} output unik)` : 'Tidak!'}</div>
            </div>
        </div>
        <div class="check-card ${fixed.length === 0 ? 'ok' : 'warn'}">
            <div class="check-icon">${fixed.length === 0 ? '\u2713' : '!'}</div>
            <div class="check-body">
                <div class="check-label">Fixed Points \u2014 S(x) = x</div>
                <div class="check-value">${fixed.length} titik</div>
                <div class="check-sub">${fmtList(fixed)}</div>
            </div>
        </div>
        <div class="check-card ${opposite_fixed.length === 0 ? 'ok' : 'warn'}">
            <div class="check-icon">${opposite_fixed.length === 0 ? '\u2713' : '!'}</div>
            <div class="check-body">
                <div class="check-label">Opposite Fixed \u2014 ${oppLabel}</div>
                <div class="check-value">${opposite_fixed.length} titik</div>
                <div class="check-sub">${fmtList(opposite_fixed)}</div>
            </div>
        </div>
    `;
}


// ============================================================
// RENDER KARTU PARAMETER (nilai ideal adaptif berdasarkan N)
// ============================================================
function renderParamCards(results) {
    const { nl, sac, bic_nl, bic_sac, lap, dap } = results;

    // ── Thresholds ideal berdasarkan N saat ini ───────────────
    const idealNL   = (SIZE / 2) - Math.sqrt(SIZE);          // contoh: 4-bit=4, 8-bit=112
    const nlGood    = Math.round(idealNL * 0.93);
    const nlWarn    = Math.round(idealNL * 0.70);
    const lapIdeal  = 1 / (2 * Math.sqrt(SIZE));
    const lapGood   = lapIdeal * 2;
    const lapWarn   = lapIdeal * 4;
    const dapIdeal  = 2 / SIZE;
    const dapGood   = dapIdeal * 2;
    const dapWarn   = dapIdeal * 4;

    const idealNLStr  = Math.round(idealNL).toString();
    const idealLAPStr = lapGood.toFixed(6);
    const idealDAPStr = dapGood.toFixed(6);

    const grade     = (val, good, warn) => val <= good ? 'good' : val <= warn ? 'warn' : 'bad';
    const gradeHigh = (val, good, warn) => val >= good ? 'good' : val >= warn ? 'warn' : 'bad';
    const badge     = q => q === 'good' ? ['\u2713 Baik','badge-good'] : q === 'warn' ? ['\u26A0 Cukup','badge-warn'] : ['\u2717 Rendah','badge-bad'];

    function card(icon, title, quality, rows) {
        const [badgeText, badgeClass] = badge(quality);
        const rowsHtml = rows.map(r => `
            <div class="prow ${r.hi ? 'hi' : ''} ${r.muted ? 'muted' : ''}">
                <span class="prow-label">${r.label}</span>
                <span class="prow-val">${r.val}</span>
            </div>`).join('');
        return `
        <div class="param-card">
            <div class="param-hdr">
                <span class="param-icon">${icon}</span>
                <span class="param-title">${title}</span>
                <span class="badge ${badgeClass}">${badgeText}</span>
            </div>
            <div class="param-body">${rowsHtml}</div>
        </div>`;
    }

    const hDigs = Math.max(1, Math.ceil(N / 4));
    const h = v => `0x${v.toString(16).toUpperCase().padStart(hDigs,'0')}`;

    document.getElementById('param-cards').innerHTML =
        card('\u25C8', 'Nonlinearity (NL)', gradeHigh(nl.NL_min, nlGood, nlWarn), [
            { label: 'Minimum (NL)',    val: nl.NL_min,                hi: true },
            { label: 'Maksimum',        val: nl.NL_max },
            { label: 'Rata-rata',       val: nl.NL_avg.toFixed(4) },
            { label: `Ideal (N=${N})`,  val: idealNLStr,               muted: true },
        ]) +
        card('\u25C7', 'Strict Avalanche (SAC)', grade(sac.SAC_deviation, 0.02, 0.05), [
            { label: 'Rata-rata',       val: sac.SAC_avg.toFixed(6),       hi: true },
            { label: 'Deviasi',         val: sac.SAC_deviation.toFixed(6), hi: true },
            { label: 'Ideal avg',       val: '0.5',                        muted: true },
            { label: 'Ideal deviasi',   val: '0.0',                        muted: true },
        ]) +
        card('\u25C6', 'BIC-NL', gradeHigh(bic_nl.BIC_NL_min, nlGood, nlWarn), [
            { label: 'Minimum',         val: bic_nl.BIC_NL_min,            hi: true },
            { label: 'Maksimum',        val: bic_nl.BIC_NL_max },
            { label: 'Rata-rata',       val: bic_nl.BIC_NL_avg.toFixed(4) },
            { label: `Ideal (N=${N})`,  val: idealNLStr,                   muted: true },
        ]) +
        card('\u25C9', 'BIC-SAC', grade(bic_sac.BIC_SAC_deviation, 0.02, 0.05), [
            { label: 'Rata-rata',       val: bic_sac.BIC_SAC_avg.toFixed(6),       hi: true },
            { label: 'Deviasi',         val: bic_sac.BIC_SAC_deviation.toFixed(6), hi: true },
            { label: 'Min / Max',       val: `${bic_sac.BIC_SAC_min.toFixed(4)} / ${bic_sac.BIC_SAC_max.toFixed(4)}` },
            { label: 'Ideal deviasi',   val: '0.0',                                muted: true },
        ]) +
        card('\u25BD', 'Linear App. Prob. (LAP)', grade(lap.LAP, lapGood, lapWarn), [
            { label: 'LAP',             val: lap.LAP.toFixed(6),           hi: true },
            { label: 'Max |Walsh|',     val: lap.max_abs_walsh },
            { label: 'Best mask (a,b)', val: `(${h(lap.best_mask_pair[0])}, ${h(lap.best_mask_pair[1])})` },
            { label: `Ideal (N=${N})`,  val: idealLAPStr,                  muted: true },
        ]) +
        card('\u25BF', 'Diff. App. Prob. (DAP)', grade(dap.DAP, dapGood, dapWarn), [
            { label: 'DAP',             val: dap.DAP.toFixed(6),           hi: true },
            { label: 'Max DDT entry',   val: dap.max_DDT_entry },
            { label: 'Best (dx, dy)',   val: `(${h(dap.best_difference_pair[0])}, ${h(dap.best_difference_pair[1])})` },
            { label: `Ideal (N=${N})`,  val: idealDAPStr,                  muted: true },
        ]);
}


// ============================================================
// RENDER HEATMAP MATRIKS (adaptif N×N)
// ============================================================
function renderMatrices(results) {
    const dim = `${N}\u00d7${N}`;
    const idealNL = Math.round((SIZE / 2) - Math.sqrt(SIZE));
    document.getElementById('matrix-section').innerHTML = `
        <div class="matrix-grid">
            <div class="matrix-card">
                <h3 class="matrix-title">Matriks SAC <span class="matrix-dim">${dim}</span></h3>
                <p class="matrix-hint">Setiap sel = probabilitas perubahan bit output terhadap flip bit input<br>Ideal = <strong>0.500</strong> &nbsp;|&nbsp; Hijau = mendekati ideal</p>
                <div id="mat-sac" class="matrix-wrap"></div>
            </div>
            <div class="matrix-card">
                <h3 class="matrix-title">Matriks BIC-NL <span class="matrix-dim">${dim}</span></h3>
                <p class="matrix-hint">Nonlinearity dari XOR pasangan bit output<br>Ideal = <strong>\u2265 ${idealNL}</strong> &nbsp;|&nbsp; Hijau = nilai tinggi</p>
                <div id="mat-bic-nl" class="matrix-wrap"></div>
            </div>
            <div class="matrix-card">
                <h3 class="matrix-title">Matriks BIC-SAC <span class="matrix-dim">${dim}</span></h3>
                <p class="matrix-hint">SAC dari XOR pasangan bit output<br>Ideal = <strong>0.500</strong> &nbsp;|&nbsp; Hijau = mendekati ideal</p>
                <div id="mat-bic-sac" class="matrix-wrap"></div>
            </div>
        </div>
    `;

    buildHeatmapSAC('mat-sac',     results.sac.matrix,     'a', 'b');
    buildHeatmapNL( 'mat-bic-nl',  results.bic_nl.matrix,  idealNL);
    buildHeatmapSAC('mat-bic-sac', results.bic_sac.matrix, 'b', 'b');
}

// Heatmap untuk SAC / BIC-SAC (ideal = 0.5)
function buildHeatmapSAC(id, matrix, rowLabel, colLabel) {
    let html = `<table class="hmap"><thead><tr><th></th>`;
    for (let c = 0; c < N; c++) html += `<th>${colLabel}${c}</th>`;
    html += '</tr></thead><tbody>';

    for (let r = 0; r < N; r++) {
        html += `<tr><th>${rowLabel}${r}</th>`;
        for (let c = 0; c < N; c++) {
            const val  = matrix[r][c];
            const bg   = sacColor(val);
            const text = textColor(val, 0.5);
            html += `<td class="hcell" style="background:${bg};color:${text}" title="${rowLabel}${r}, ${colLabel}${c} = ${val.toFixed(6)}">${val.toFixed(3)}</td>`;
        }
        html += '</tr>';
    }
    html += '</tbody></table>';
    document.getElementById(id).innerHTML = html;
}

// Heatmap untuk BIC-NL (diagonal kosong)
function buildHeatmapNL(id, matrix, idealVal) {
    const nlGoodThreshold = idealVal || Math.round((SIZE / 2) - Math.sqrt(SIZE)) * 0.93;
    let html = `<table class="hmap"><thead><tr><th></th>`;
    for (let c = 0; c < N; c++) html += `<th>b${c}</th>`;
    html += '</tr></thead><tbody>';

    for (let r = 0; r < N; r++) {
        html += `<tr><th>b${r}</th>`;
        for (let c = 0; c < N; c++) {
            if (r === c) {
                html += `<td class="hcell hcell-diag">\u2014</td>`;
            } else {
                const val = matrix[r][c];
                const bg  = nlColor(val, nlGoodThreshold);
                html += `<td class="hcell" style="background:${bg};color:#fff" title="b${r}\u2295b${c} = ${val}">${val}</td>`;
            }
        }
        html += '</tr>';
    }
    html += '</tbody></table>';
    document.getElementById(id).innerHTML = html;
}

// Warna untuk nilai SAC/BIC-SAC (ideal = 0.5)
function sacColor(val) {
    const dev = Math.abs(val - 0.5) / 0.5;   // 0 = perfect, 1 = worst
    const hue = Math.round((1 - dev) * 130);   // 130=green → 0=red
    return `hsl(${hue}, 65%, 30%)`;
}

// Warna teks kontras
function textColor(val, ideal) {
    return '#e2e8f0';
}

// Warna untuk BIC-NL (semakin tinggi semakin baik)
function nlColor(val, goodThreshold) {
    const top = goodThreshold || Math.round((SIZE / 2) - Math.sqrt(SIZE));
    const t   = Math.max(0, Math.min(1, val / top));
    const hue = Math.round(t * 130);
    return `hsl(${hue}, 65%, 30%)`;
}


// ============================================================
// PYODIDE LOADING HANDLERS
// ============================================================

// Dipanggil oleh engine.js saat Pyodide melaporkan progress
window.onPyodideProgress = function (pct, message) {
    const banner = document.getElementById('pyodide-banner');
    const bar    = document.getElementById('pyodide-bar');
    const msg    = document.getElementById('pyodide-msg');
    const pctEl  = document.getElementById('pyodide-pct');

    if (banner) banner.classList.remove('ready', 'error');
    if (bar)    bar.style.width = pct + '%';
    if (msg)    msg.textContent = message || 'Memuat Python...';
    if (pctEl)  pctEl.textContent = pct + '%';
};

// Dipanggil oleh engine.js saat Pyodide selesai loading
window.onPyodideReady = function () {
    const banner = document.getElementById('pyodide-banner');
    const bar    = document.getElementById('pyodide-bar');
    const msg    = document.getElementById('pyodide-msg');
    const pctEl  = document.getElementById('pyodide-pct');
    const btn    = document.getElementById('btn-generate');
    const btnEv  = document.getElementById('btn-eval');

    if (bar)    bar.style.width = '100%';
    if (pctEl)  pctEl.textContent = '100%';
    if (msg)    msg.textContent = '✓ Python siap digunakan';
    if (banner) {
        banner.classList.add('ready');
        // Sembunyikan banner setelah 2.5 detik
        setTimeout(() => banner.classList.add('hidden'), 2500);
    }

    // Aktifkan tombol
    if (btn)  { btn.disabled = false;  btn.innerHTML = '<span class="btn-icon">⚡</span> Generate S-Box Terbaik'; }
    if (btnEv){ btnEv.disabled = false; }
};

// Dipanggil oleh engine.js jika Pyodide gagal loading
window.onPyodideError = function (errorMsg) {
    const banner = document.getElementById('pyodide-banner');
    const msg    = document.getElementById('pyodide-msg');
    const bar    = document.getElementById('pyodide-bar');

    if (banner) banner.classList.add('error');
    if (bar)    bar.style.background = 'var(--red)';
    if (msg)    msg.textContent = '✗ Gagal memuat Python: ' + errorMsg;

    console.error('Pyodide error:', errorMsg);
};


// ============================================================
// INISIALISASI
// ============================================================
document.addEventListener('DOMContentLoaded', () => {
    // Nonaktifkan tombol sampai Pyodide selesai loading
    const btn   = document.getElementById('btn-generate');
    const btnEv = document.getElementById('btn-eval');
    if (btn)  { btn.disabled = true;  btn.innerHTML = '<span class="spinner"></span> Memuat Python...'; }
    if (btnEv){ btnEv.disabled = true; }

    // Tooltip pada input iterasi
    document.getElementById('input-iterations').addEventListener('input', function () {
        const v = parseInt(this.value);
        if (v > 1000) {
            this.title = 'Iterasi banyak → waktu lebih lama';
        }
    });
});
