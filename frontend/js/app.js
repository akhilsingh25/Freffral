/* ============================================
   Freffral — Application Logic
   ============================================ */

const API = '/api';

// --- State ---
const state = {
    currentView: 'landing',
    currentResults: [],
    theme: localStorage.getItem('theme') || 'system',
    searchHistory: JSON.parse(localStorage.getItem('frfSearchHistory') || '[]'),
    // Visualization state
    vizNodes: [],
    vizInit: false,
    vizPanX: 0, vizPanY: 0, vizScale: 1,
    vizDragging: false, vizDragX: 0, vizDragY: 0,
    vizHovered: null,
};

// --- Theme Manager ---
function initTheme() {
    const toggle = document.getElementById('theme-toggle');
    applyTheme(state.theme);
    toggle.addEventListener('click', () => {
        state.theme = state.theme === 'dark' ? 'light' : 'dark';
        localStorage.setItem('theme', state.theme);
        applyTheme(state.theme);
    });
}

function applyTheme(theme) {
    const toggle = document.getElementById('theme-toggle');
    if (theme === 'system') {
        const prefersDark = window.matchMedia('(prefers-color-scheme: dark)').matches;
        document.documentElement.setAttribute('data-theme', prefersDark ? 'dark' : 'light');
        toggle.textContent = '🌓';
    } else if (theme === 'dark') {
        document.documentElement.setAttribute('data-theme', 'dark');
        toggle.textContent = '🌙';
    } else {
        document.documentElement.setAttribute('data-theme', 'light');
        toggle.textContent = '☀️';
    }
}

// --- Toast System ---
function showToast(message, type = 'info', duration = 4000) {
    const container = document.getElementById('toast-container');
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.setAttribute('role', 'alert');
    const icons = { success: '✓', error: '✗', info: 'ℹ', warning: '⚠' };
    toast.innerHTML = `<span>${icons[type] || ''}</span><span>${escapeHtml(message)}</span>`;
    container.appendChild(toast);
    setTimeout(() => { toast.style.animation = 'slideIn 0.3s ease reverse'; setTimeout(() => toast.remove(), 300); }, duration);
    toast.addEventListener('click', () => toast.remove());
}

// --- Search History ---
function addSearchHistory(query) {
    state.searchHistory = [query, ...state.searchHistory.filter(q => q !== query)].slice(0, 10);
    localStorage.setItem('frfSearchHistory', JSON.stringify(state.searchHistory));
    renderSearchHistory();
}

function renderSearchHistory() {
    const container = document.getElementById('search-history');
    if (!container) return;
    if (!state.searchHistory.length) { container.innerHTML = ''; return; }
    container.innerHTML = state.searchHistory.map(q =>
        `<button class="search-history-chip" onclick="searchFromHistory('${escapeHtml(q)}')">${escapeHtml(q)}</button>`
    ).join('');
}

function searchFromHistory(query) {
    document.getElementById('company-input').value = query;
    searchCompany();
}

// --- Navigation ---
document.querySelectorAll('.nav-item').forEach(btn => {
    btn.addEventListener('click', (e) => {
        e.preventDefault();
        const view = btn.dataset.view;
        if (view) switchView(view);
    });
});

// Direct bindings as fallback
['nav-landing','nav-search','nav-visualize','nav-connections','nav-import','nav-profile'].forEach(id => {
    const el = document.getElementById(id);
    if (el) {
        el.addEventListener('click', (e) => {
            e.preventDefault();
            switchView(el.dataset.view);
        });
    }
});

function switchView(view) {
    state.currentView = view;

    document.querySelectorAll('.nav-item').forEach(b => b.classList.remove('active'));
    const navBtn = document.querySelector(`[data-view="${view}"]`);
    if (navBtn) navBtn.classList.add('active');

    document.querySelectorAll('.view').forEach(v => v.classList.remove('active'));
    const viewEl = document.getElementById(`view-${view}`);
    if (!viewEl) { console.error('View not found:', view); return; }
    viewEl.classList.add('active');

    try {
        if (view === 'landing') refreshLandingStats();
        if (view === 'connections') loadConnections();
        if (view === 'profile') loadProfile();
        if (view === 'visualize') loadVizStats();
        if (view === 'search') loadPopularCompanies();
    } catch (e) {
        console.error('switchView init error:', e);
    }
}

// --- Landing Page ---
async function refreshLandingStats() {
    try {
        const res = await fetch(`${API}/stats`);
        const data = await res.json();
        document.getElementById('land-stat-connections').textContent = data.total_connections;
        document.getElementById('land-stat-companies').textContent = data.total_companies;
        document.getElementById('land-stat-l1').textContent = data.l1_connections;
    } catch (e) { /* silent */ }
}

// --- Search Tabs ---
document.querySelectorAll('.search-tab').forEach(tab => {
    tab.addEventListener('click', () => {
        document.querySelectorAll('.search-tab').forEach(t => t.classList.remove('active'));
        document.querySelectorAll('.search-panel').forEach(p => p.classList.remove('active'));
        tab.classList.add('active');
        document.getElementById(`panel-${tab.dataset.tab}`).classList.add('active');
        document.getElementById('results-container').style.display = 'none';
        document.getElementById('score-filter').style.display = 'none';
    });
});

// --- Company Autocomplete ---
const companyInput = document.getElementById('company-input');
let suggestTimeout;
let suggestIdx = -1;

companyInput.addEventListener('input', () => {
    clearTimeout(suggestTimeout);
    suggestTimeout = setTimeout(() => fetchSuggestions(companyInput.value), 250);
});
companyInput.addEventListener('keydown', (e) => {
    const container = document.getElementById('company-suggestions');
    const items = container.querySelectorAll('.company-suggestion-item');
    if (e.key === 'ArrowDown') { e.preventDefault(); suggestIdx = Math.min(suggestIdx + 1, items.length - 1); updateSuggestionFocus(items); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); suggestIdx = Math.max(suggestIdx - 1, -1); updateSuggestionFocus(items); }
    else if (e.key === 'Enter' && suggestIdx >= 0 && items.length) {
        e.preventDefault(); items[suggestIdx].click();
    } else if (e.key === 'Escape') {
        container.style.display = 'none'; suggestIdx = -1;
    }
});
document.addEventListener('click', (e) => {
    const container = document.getElementById('company-suggestions');
    if (container && !container.contains(e.target) && e.target !== companyInput) {
        container.style.display = 'none'; suggestIdx = -1;
    }
});

function updateSuggestionFocus(items) {
    items.forEach((item, i) => item.classList.toggle('focused', i === suggestIdx));
}

async function fetchSuggestions(query) {
    const container = document.getElementById('company-suggestions');
    const q = query.trim();
    if (q.length < 2) { container.style.display = 'none'; return; }

    const results = [];
    try {
        const res = await fetch(`${API}/companies?q=${encodeURIComponent(q)}&limit=5`);
        const data = await res.json();
        (data.companies || []).forEach(c => results.push({ name: c.name, source: 'network' }));
    } catch (e) { /* ignore */ }

    try {
        const res = await fetch(`https://autocomplete.clearbit.com/v1/companies/suggest?query=${encodeURIComponent(q)}`);
        const data = await res.json();
        (data || []).slice(0, 5).forEach(c => {
            if (!results.find(r => r.name.toLowerCase() === c.name.toLowerCase())) {
                results.push({ name: c.name, logo: c.logo, source: 'web' });
            }
        });
    } catch (e) { /* ignore */ }

    if (!results.length) { container.style.display = 'none'; return; }

    suggestIdx = -1;
    container.innerHTML = results.map(c =>
        `<div class="company-suggestion-item" onclick="selectCompany('${escapeHtml(c.name)}')">
            ${c.logo ? `<img src="${c.logo}" width="16" height="16" onerror="this.style.display='none'" style="border-radius:2px;">` : '<span style="width:16px;text-align:center;">🏢</span>'}
            <span>${escapeHtml(c.name)}</span>
            <span class="source-tag">${c.source === 'network' ? 'in network' : 'web'}</span>
        </div>`
    ).join('');
    container.style.display = 'block';
}

function selectCompany(name) {
    document.getElementById('company-input').value = name;
    document.getElementById('company-suggestions').style.display = 'none';
    suggestIdx = -1;
    searchCompany();
}

// --- Company Search ---
const roleInput = document.getElementById('role-input');
const btnSearchCompany = document.getElementById('btn-search-company');

btnSearchCompany.addEventListener('click', searchCompany);
companyInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && suggestIdx < 0) searchCompany();
});

async function searchCompany() {
    const name = companyInput.value.trim();
    if (!name) return;

    const role = roleInput.value.trim() || undefined;
    showLoading();
    addSearchHistory(name);

    try {
        const params = new URLSearchParams({ name });
        if (role) params.append('role', role);
        const res = await fetch(`${API}/search/company?${params}`);
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Search failed');
        state.currentResults = data.referrers || [];
        renderResults(data.company, state.currentResults, data.count);
    } catch (e) {
        showError(e.message || 'Search failed. Is the backend running?');
    }
}

// --- Job URL Search ---
const btnSearchURL = document.getElementById('btn-search-url');
const jobUrlInput = document.getElementById('job-url-input');
btnSearchURL.addEventListener('click', searchJobURL);
jobUrlInput.addEventListener('keydown', (e) => { if (e.key === 'Enter') searchJobURL(); });

async function searchJobURL() {
    const url = jobUrlInput.value.trim();
    if (!url) return;

    showLoading();

    try {
        const res = await fetch(`${API}/search/job-url`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ url }),
        });
        const data = await res.json();

        if (!res.ok) throw new Error(data.detail || 'Could not parse job URL');

        if (data.parsed) {
            state.currentResults = data.referrers || [];
            const title = data.parsed.company || 'Unknown Company';
            renderResults(title, state.currentResults, data.count, data.parsed);
        } else {
            showError('Could not parse job URL');
        }
    } catch (e) {
        showError(e.message || 'Failed to parse job URL.');
    }
}

// --- Render Results ---
function renderResults(company, referrers, count, parsed) {
    const container = document.getElementById('results-container');
    const list = document.getElementById('results-list');
    const emptyState = document.getElementById('search-empty');
    const sortEl = document.getElementById('results-sort');
    const scoreFilter = document.getElementById('score-filter');

    document.getElementById('results-title').textContent = `Referrers at ${company}`;
    document.getElementById('results-count').textContent = `${count} found`;
    emptyState.style.display = 'none';

    scoreFilter.style.display = 'flex';
    document.getElementById('score-range').value = 0;
    document.getElementById('score-range-label').textContent = '0';

    if (count > 1) sortEl.style.display = 'block';
    else sortEl.style.display = 'none';

    if (count === 0) {
        list.innerHTML = `
            <div class="empty-state" style="padding: 30px;">
                <div class="empty-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/></svg></div>
                <h3>No referrers found</h3>
                <p>No one in your network works at "${escapeHtml(company)}". Try importing more connections or search a different company.</p>
            </div>
        `;
    } else {
        filterAndRenderResults();
    }

    container.style.display = 'block';
}

function filterAndRenderResults() {
    const list = document.getElementById('results-list');
    const minScore = parseInt(document.getElementById('score-range').value);
    const sortBy = document.getElementById('sort-select').value;

    let filtered = state.currentResults.filter(r => r.score >= minScore);
    if (sortBy === 'name') filtered.sort((a, b) => a.name.localeCompare(b.name));
    else if (sortBy === 'layer') filtered.sort((a, b) => a.layer - b.layer);
    else filtered.sort((a, b) => b.score - a.score);

    document.getElementById('results-count').textContent = `${filtered.length} of ${state.currentResults.length} shown`;

    list.innerHTML = filtered.map(r => renderReferrerCard(r)).join('');
}

document.getElementById('score-range').addEventListener('input', function() {
    document.getElementById('score-range-label').textContent = this.value;
    filterAndRenderResults();
});
document.getElementById('sort-select').addEventListener('change', filterAndRenderResults);

function renderReferrerCard(r) {
    const initials = getInitials(r.name);
    const scoreClass = r.score >= 60 ? 'score-high' : r.score >= 30 ? 'score-med' : 'score-low';
    const circumference = 2 * Math.PI * 18;
    const offset = circumference - (Math.min(r.score, 100) / 100) * circumference;
    const breakdown = r.breakdown || {};

    return `
        <div class="referrer-card" onclick="this.querySelector('.score-breakdown').classList.toggle('open'); this.querySelector('.expand-btn').classList.toggle('open');">
            <div class="referrer-avatar">${initials}</div>
            <div class="referrer-info">
                <div class="referrer-name">${escapeHtml(r.name)}</div>
                <div class="referrer-detail">
                    ${escapeHtml(r.position || 'Position unknown')} · ${escapeHtml(r.company || '')}
                </div>
                ${r.email ? `<div class="referrer-email">${escapeHtml(r.email)}</div>` : ''}
            </div>
            <div class="referrer-meta">
                <span class="layer-badge ${r.layer === 1 ? 'l1' : 'l2'}">L${r.layer}</span>
                <div class="score-ring ${scoreClass}">
                    <svg viewBox="0 0 40 40">
                        <circle class="bg" cx="20" cy="20" r="18"/>
                        <circle class="progress" cx="20" cy="20" r="18"
                            stroke-dasharray="${circumference}"
                            stroke-dashoffset="${offset}"/>
                    </svg>
                    <span class="value">${Math.round(r.score)}</span>
                </div>
                <button class="expand-btn" onclick="event.stopPropagation(); this.classList.toggle('open'); this.closest('.referrer-card').querySelector('.score-breakdown').classList.toggle('open');">▾</button>
            </div>
            <div class="score-breakdown" style="width:100%;">
                ${renderBreakdownRow('Layer', breakdown.layer || 0, '30%')}
                ${renderBreakdownRow('College Overlap', breakdown.college || 0, '20%')}
                ${renderBreakdownRow('Company Overlap', breakdown.company_overlap || 0, '15%')}
                ${renderBreakdownRow('Mutual Connections', breakdown.mutual || 0, '15%')}
                ${renderBreakdownRow('Role Relevance', breakdown.role || 0, '15%')}
                ${renderBreakdownRow('Recency', breakdown.recency || 0, '5%')}
            </div>
        </div>
    `;
}

function renderBreakdownRow(label, value, weight) {
    return `
        <div class="breakdown-row">
            <span class="breakdown-label">${label}</span>
            <div class="breakdown-bar"><div class="breakdown-fill" style="width:${Math.min(value, 100)}%;"></div></div>
            <span class="breakdown-value">${Math.round(value)}</span>
            <span class="breakdown-weight">${weight}</span>
        </div>
    `;
}

function showLoading() {
    const container = document.getElementById('results-container');
    const list = document.getElementById('results-list');
    document.getElementById('search-empty').style.display = 'none';
    document.getElementById('score-filter').style.display = 'none';
    document.getElementById('results-sort').style.display = 'none';
    container.style.display = 'block';
    document.getElementById('results-title').textContent = 'Searching...';
    document.getElementById('results-count').textContent = '';
    list.innerHTML = showSkeleton(3);
}

function showSkeleton(count) {
    return Array(count).fill(0).map(() => `
        <div class="skeleton-card">
            <div class="skeleton-avatar pulse"></div>
            <div class="skeleton-lines">
                <div class="skeleton-line pulse"></div>
                <div class="skeleton-line short pulse"></div>
            </div>
        </div>
    `).join('');
}

function showError(msg) {
    const list = document.getElementById('results-list');
    document.getElementById('results-title').textContent = 'Error';
    document.getElementById('results-count').textContent = '';
    document.getElementById('score-filter').style.display = 'none';
    list.innerHTML = `<div class="empty-state" style="padding: 20px;">
        <p style="color: var(--red);">${escapeHtml(msg)}</p>
        <button class="btn-secondary" style="margin-top:12px;" onclick="searchCompany()">Retry</button>
    </div>`;
    showToast(msg, 'error');
}

// --- CSV Upload ---
const uploadZone = document.getElementById('upload-zone');
const csvInput = document.getElementById('csv-file');

uploadZone.addEventListener('click', () => csvInput.click());
uploadZone.addEventListener('dragover', (e) => {
    e.preventDefault(); uploadZone.classList.add('drag-over');
});
uploadZone.addEventListener('dragleave', () => uploadZone.classList.remove('drag-over'));
uploadZone.addEventListener('drop', (e) => {
    e.preventDefault(); uploadZone.classList.remove('drag-over');
    if (e.dataTransfer.files.length) handleCSVUpload(e.dataTransfer.files[0]);
});
csvInput.addEventListener('change', () => {
    if (csvInput.files.length) handleCSVUpload(csvInput.files[0]);
});

async function handleCSVUpload(file) {
    const statusEl = document.getElementById('upload-status');
    statusEl.style.display = 'block';
    statusEl.className = 'upload-status loading';
    statusEl.innerHTML = '<div class="spinner"></div> Importing connections... This may take a moment.';

    const formData = new FormData();
    formData.append('file', file);

    try {
        const res = await fetch(`${API}/import/csv`, { method: 'POST', body: formData });
        const data = await res.json();

        if (res.ok && data.status === 'success') {
            statusEl.className = 'upload-status success';
            statusEl.innerHTML = `✓ Imported <strong>${data.imported}</strong> connections (${data.skipped} skipped, ${data.companies_found} companies found)`;
            showToast(`Imported ${data.imported} connections`, 'success');
            loadStats();
            refreshLandingStats();
        } else {
            statusEl.className = 'upload-status error';
            statusEl.textContent = `✗ ${data.detail || 'Upload failed'}`;
            showToast(data.detail || 'Upload failed', 'error');
        }
    } catch (e) {
        statusEl.className = 'upload-status error';
        statusEl.textContent = '✗ Upload failed. Is the backend running?';
        showToast('Upload failed. Is the backend running?', 'error');
    }
}

// --- LinkedIn ZIP Upload ---
const zipUploadZone = document.getElementById('zip-upload-zone');
const zipInput = document.getElementById('zip-file');

if (zipUploadZone && zipInput) {
    zipUploadZone.addEventListener('click', () => zipInput.click());
    zipUploadZone.addEventListener('dragover', (e) => {
        e.preventDefault(); zipUploadZone.classList.add('drag-over');
    });
    zipUploadZone.addEventListener('dragleave', () => zipUploadZone.classList.remove('drag-over'));
    zipUploadZone.addEventListener('drop', (e) => {
        e.preventDefault(); zipUploadZone.classList.remove('drag-over');
        if (e.dataTransfer.files.length) handleZipUpload(e.dataTransfer.files[0]);
    });
    zipInput.addEventListener('change', () => {
        if (zipInput.files.length) handleZipUpload(zipInput.files[0]);
    });
}

async function handleZipUpload(file) {
    const statusEl = document.getElementById('zip-upload-status');
    statusEl.style.display = 'block';
    statusEl.className = 'upload-status loading';
    statusEl.innerHTML = '<div class="spinner"></div> Extracting profile data from ZIP...';

    const formData = new FormData();
    formData.append('file', file);

    try {
        const res = await fetch(`${API}/import/linkedin-zip`, { method: 'POST', body: formData });
        const data = await res.json();

        if (res.ok && data.status === 'success') {
            statusEl.className = 'upload-status success';
            const parts = [];
            parts.push(`Profile data extracted`);
            if (data.schools_found) parts.push(`${data.schools_found} schools`);
            if (data.positions_found) parts.push(`${data.positions_found} positions`);
            if (data.skills_found) parts.push(`${data.skills_found} skills`);
            if (data.certifications_found) parts.push(`${data.certifications_found} certifications`);
            statusEl.innerHTML = `✓ ${parts.join(' · ')}`;
            showToast('Profile auto-populated from LinkedIn export!', 'success');
            // Reload profile if on that view
            if (state.currentView === 'profile') loadProfile();
        } else {
            statusEl.className = 'upload-status error';
            statusEl.textContent = `✗ ${data.detail || 'Import failed'}`;
            showToast(data.detail || 'ZIP import failed', 'error');
        }
    } catch (e) {
        statusEl.className = 'upload-status error';
        statusEl.textContent = '✗ Import failed. Is the backend running?';
        showToast('ZIP import failed', 'error');
    }
}

// Directory path import button
const btnImportDir = document.getElementById('btn-import-dir');
if (btnImportDir) {
    btnImportDir.addEventListener('click', async () => {
        const path = document.getElementById('linkedin-dir-path').value.trim();
        if (!path) { showToast('Please enter the folder path', 'warning'); return; }

        const statusEl = document.getElementById('zip-upload-status');
        statusEl.style.display = 'block';
        statusEl.className = 'upload-status loading';
        statusEl.innerHTML = '<div class="spinner"></div> Importing from directory...';
        btnImportDir.disabled = true;

        try {
            const res = await fetch(`${API}/import/linkedin-dir`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ path }),
            });
            const data = await res.json();

            if (res.ok) {
                statusEl.className = 'upload-status success';
                const parts = ['Profile data extracted'];
                if (data.schools_found) parts.push(`${data.schools_found} schools`);
                if (data.positions_found) parts.push(`${data.positions_found} positions`);
                if (data.skills_found) parts.push(`${data.skills_found} skills`);
                statusEl.innerHTML = `✓ ${parts.join(' · ')}`;
                showToast('Profile auto-populated!', 'success');
                if (state.currentView === 'profile') loadProfile();
            } else {
                statusEl.className = 'upload-status error';
                statusEl.textContent = `✗ ${data.detail || 'Import failed'}`;
                showToast(data.detail || 'Import failed', 'error');
            }
        } catch (e) {
            statusEl.className = 'upload-status error';
            statusEl.textContent = '✗ Import failed.';
        } finally {
            btnImportDir.disabled = false;
        }
    });
}

// Auto-fill profile button
const btnAutoProfile = document.getElementById('btn-auto-profile');
if (btnAutoProfile) {
    btnAutoProfile.addEventListener('click', () => switchView('import'));
}

// --- Connections List ---
async function loadConnections() {
    const list = document.getElementById('connections-list');
    list.innerHTML = showSkeleton(5);

    const layer = document.getElementById('filter-layer').value;
    const company = document.getElementById('filter-company').value.trim();

    try {
        const params = new URLSearchParams();
        if (layer) params.append('layer', layer);
        if (company) params.append('company', company);
        params.append('limit', '200');

        const res = await fetch(`${API}/connections?${params}`);
        const data = await res.json();

        if (data.connections.length === 0) {
            list.innerHTML = '<div class="empty-state"><div class="empty-icon"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg></div><p>No connections found. Import your LinkedIn data first.</p></div>';
            return;
        }

        list.innerHTML = data.connections.map(c => `
            <div class="connection-row">
                <div class="connection-avatar">${getInitials(c.name)}</div>
                <div style="flex:1; min-width:0;">
                    <div class="connection-name">${escapeHtml(c.name)}</div>
                    <div class="connection-detail">${escapeHtml(c.position || '')} ${c.company ? '· ' + escapeHtml(c.company) : ''}</div>
                </div>
                <span class="layer-badge ${c.layer === 1 ? 'l1' : 'l2'}">L${c.layer}</span>
            </div>
        `).join('');
    } catch (e) {
        list.innerHTML = '<div class="empty-state"><p style="color:var(--red)">Failed to load connections</p></div>';
    }
}

document.getElementById('filter-layer').addEventListener('change', loadConnections);
let filterTimeout;
document.getElementById('filter-company').addEventListener('input', () => {
    clearTimeout(filterTimeout);
    filterTimeout = setTimeout(loadConnections, 400);
});

// --- Profile ---
async function loadProfile() {
    try {
        const res = await fetch(`${API}/profile`);
        const data = await res.json();
        if (data.profile) {
            document.getElementById('profile-name').value = data.profile.full_name || '';
            document.getElementById('profile-email').value = data.profile.email || '';
            document.getElementById('profile-company').value = data.profile.current_company || '';
            document.getElementById('profile-position').value = data.profile.current_position || '';
            document.getElementById('profile-schools').value = (data.profile.schools || []).join(', ');
            document.getElementById('profile-companies').value = (data.profile.past_companies || []).join(', ');

            // Show source if data exists
            const sourceEl = document.getElementById('profile-source');
            if (sourceEl && (data.profile.schools.length > 0 || data.profile.past_companies.length > 0)) {
                sourceEl.style.display = 'flex';
            } else if (sourceEl) {
                sourceEl.style.display = 'none';
            }
        }
    } catch (e) { /* silent */ }
}

document.getElementById('btn-save-profile').addEventListener('click', async () => {
    const statusEl = document.getElementById('profile-status');
    const schools = document.getElementById('profile-schools').value.split(',').map(s => s.trim()).filter(Boolean);
    const pastCompanies = document.getElementById('profile-companies').value.split(',').map(s => s.trim()).filter(Boolean);

    try {
        const res = await fetch(`${API}/profile`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                full_name: document.getElementById('profile-name').value.trim(),
                email: document.getElementById('profile-email').value.trim() || null,
                current_company: document.getElementById('profile-company').value.trim() || null,
                current_position: document.getElementById('profile-position').value.trim() || null,
                schools: schools.length ? schools : null,
                past_companies: pastCompanies.length ? pastCompanies : null,
            }),
        });
        const data = await res.json();
        if (res.ok) {
            statusEl.textContent = '✓ Profile saved';
            statusEl.style.color = 'var(--green)';
            showToast('Profile saved successfully', 'success');
        } else {
            throw new Error(data.detail || 'Save failed');
        }
    } catch (e) {
        statusEl.textContent = '✗ Save failed';
        statusEl.style.color = 'var(--red)';
        showToast('Failed to save profile', 'error');
    }
    setTimeout(() => { statusEl.textContent = ''; }, 3000);
});

// --- Stats ---
async function loadStats() {
    try {
        const res = await fetch(`${API}/stats`);
        const data = await res.json();
        document.getElementById('stat-connections').textContent = data.total_connections;
        document.getElementById('stat-companies').textContent = data.total_companies;

        const emptyState = document.getElementById('search-empty');
        if (data.total_connections > 0 && emptyState) {
            emptyState.style.display = 'none';
        }
    } catch (e) { /* Backend may not be running */ }
}

// ============================================
// VISUALIZATION WIP
// ============================================
const vizSelect = document.getElementById('viz-type-select');

const layers = {
    graph: document.getElementById('view-graph'),
    pathfinder: document.getElementById('view-path-finder'),
    heatmap: document.getElementById('view-heatmap'),
    charts: document.getElementById('view-charts')
};

function selectVizType() {
    const selectedValue = vizSelect.value;
    Object.values(layers).forEach(layer => {
        layer.classList.remove('active');
    });
    if (layers[selectedValue]) {
        layers[selectedValue].classList.add('active');
    }
}

// On dropdown change
vizSelect.addEventListener('change', selectVizType);

async function loadVizStats() {
    try {
        const res = await fetch(`${API}/stats`);
        const data = await res.json();
        const connEl = document.getElementById('viz-stat-connections');
        const compEl = document.getElementById('viz-stat-companies');
        if (connEl) connEl.textContent = data.total_connections;
        if (compEl) compEl.textContent = data.total_companies;
    } catch (e) { /* silent */ }
    selectVizType();
}

// ============================================
// POPULAR COMPANIES ON SEARCH PAGE
// ============================================

async function loadPopularCompanies() {
    try {
        const [statsRes, companiesRes] = await Promise.all([
            fetch(`${API}/stats`),
            fetch(`${API}/companies?limit=12`)
        ]);
        const stats = await statsRes.json();
        const companies = await companiesRes.json();

        if (stats.total_connections === 0) return;

        const grid = document.getElementById('company-cards-grid');
        const container = document.getElementById('popular-companies');
        const countEl = document.getElementById('popular-count');

        if (!companies.companies || companies.companies.length === 0) {
            container.style.display = 'none';
            return;
        }

        countEl.textContent = `${companies.companies.length} of ${stats.total_companies} companies`;
        grid.innerHTML = companies.companies.map(c =>
            `<div class="company-card" onclick="document.getElementById('company-input').value='${escapeHtml(c.name)}';searchCompany();">
                <div class="company-card-icon">${getInitials(c.name)}</div>
                <div class="company-card-info">
                    <div class="company-card-name">${escapeHtml(c.name)}</div>
                    <div class="company-card-meta">Click to find referrers</div>
                </div>
            </div>`
        ).join('');
        container.style.display = 'block';

        // Collapse toggle
        const toggleHeader = document.getElementById('popular-header');
        const toggleChevron = document.getElementById('popular-chevron');
        if (toggleHeader && grid && toggleChevron) {
            toggleHeader.onclick = () => {
                grid.classList.toggle('collapsed');
                toggleChevron.classList.toggle('collapsed');
            };
        }
    } catch (e) { /* silent */ }
}

// --- Keyboard Shortcuts ---
document.addEventListener('keydown', (e) => {
    if (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA' || e.target.tagName === 'SELECT') {
        if (e.key !== 'Escape') return;
    }

    if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault();
        switchView('search');
        document.getElementById('company-input').focus();
    }
    const views = { '1': 'landing', '2': 'search', '3': 'visualize', '4': 'connections', '5': 'import', '6': 'profile' };
    if (!e.ctrlKey && !e.metaKey && !e.altKey && views[e.key]) {
        e.preventDefault(); switchView(views[e.key]);
    }
});

// --- Utils ---
function getInitials(name) {
    if (!name) return '?';
    return name.split(' ').map(n => n[0]).join('').toUpperCase().slice(0, 2);
}

function escapeHtml(str) {
    if (!str) return '';
    const div = document.createElement('div');
    div.textContent = str;
    return div.innerHTML;
}

// --- Init ---
initTheme();
loadStats();
refreshLandingStats();
renderSearchHistory();
