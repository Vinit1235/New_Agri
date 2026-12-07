/*
 * SoilEdge Frontend Config — Single Source of Truth
 *
 * Loads once and provides:
 *   - API_BASE: the backend base URL
 *   - Token helpers: saveToken / getToken / clearToken
 *   - Field management: fetches user's fields, populates a universal
 *     dropdown in the navbar, and stores the active field ID in localStorage
 *
 * Every page that needs backend access should include this script BEFORE
 * any page-specific script:
 *
 *     <script src="js/config.js"></script>
 *     <script> ... page logic ... </script>
 */
const API_BASE = (window.location.protocol.startsWith('http'))
    ? window.location.origin
    : 'http://localhost:8000';
const TOKEN_KEY = 'krishi_token';
const USER_KEY = 'krishi_user';
const FIELD_KEY = 'current_field_id';

// ---------------------------------------------------------------------------
// Token management
// ---------------------------------------------------------------------------
function saveToken(token) {
    localStorage.setItem(TOKEN_KEY, token);
}

function getToken() {
    return localStorage.getItem(TOKEN_KEY);
}

function clearToken() {
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
}

function getUserId() {
    return localStorage.getItem(USER_KEY);
}

// ---------------------------------------------------------------------------
// Auth guard — redirect to login if no token
// ---------------------------------------------------------------------------
function requireAuth() {
    const token = getToken();
    if (!token) {
        window.location.href = 'login.html';
        return false;
    }
    return true;
}

// ---------------------------------------------------------------------------
// Shared auth headers for fetch calls
// ---------------------------------------------------------------------------
function authHeaders() {
    const token = getToken();
    return {
        'Authorization': token ? `Bearer ${token}` : '',
        'Content-Type': 'application/json',
    };
}

// ---------------------------------------------------------------------------
// Field management — universal dropdown + persistence
// ---------------------------------------------------------------------------
let _fieldsCache = [];

async function loadFields() {
    const res = await fetch(`${API_BASE}/api/fields`, {
        headers: authHeaders(),
    });
    if (!res.ok) return [];
    const fields = await res.json();
    _fieldsCache = fields;
    return fields;
}

function currentFieldId() {
    const stored = localStorage.getItem(FIELD_KEY);
    if (stored) return parseInt(stored, 10);
    // fall back to first field when available
    const first = _fieldsCache[0];
    return first ? first.id : 1;
}

function setCurrentFieldId(id) {
    localStorage.setItem(FIELD_KEY, String(id));
}

// Populate the #fieldSwitcher dropdown (or .field-switcher) with the user's
// fields, mark the current one as selected, and wire up change events.
async function populateFieldSwitcher() {
    const fields = await loadFields();

    // look for the dropdown element by id, or by class
    const dropdown = document.getElementById('fieldSwitcher')
        || document.querySelector('.field-switcher')
        || document.querySelector('select[name="field"]');

    if (!dropdown) return;

    // remember current selection before we wipe options
    const prev = currentFieldId();

    dropdown.innerHTML = '';
    fields.forEach(f => {
        const opt = document.createElement('option');
        opt.value = f.id;
        opt.textContent = f.name || `Field #${f.id}`;
        if (f.id === prev) opt.selected = true;
        dropdown.appendChild(opt);
    });

    // if no field was persisted and we have at least one, pick the first
    if (!localStorage.getItem(FIELD_KEY) && fields.length) {
        setCurrentFieldId(fields[0].id);
    }

    dropdown.addEventListener('change', () => {
        const val = parseInt(dropdown.value, 10);
        setCurrentFieldId(val);
        // trigger a re-fetch — pages should listen for this event
        window.dispatchEvent(new CustomEvent('fieldChanged', {
            detail: { fieldId: val }
        }));
    });
}

const KRISHINAYAN_PAGES = [
    { href: 'app.html', label: 'Farmer App (PWA)', icon: '🌱', group: 'Core' },
    { href: 'dashboard.html', label: 'Classic Dashboard', icon: '📊', group: 'Core' },
    { href: 'index.html', label: 'Landing Home', icon: '🏠', group: 'Core' },
    { href: 'smart-watering.html', label: 'Smart Watering', icon: '💧', group: 'Operations' },
    { href: 'smart-fertilizer.html', label: 'Smart Fertilizer', icon: '🧪', group: 'Operations' },
    { href: 'crop-health.html', label: 'Crop Health & Vision', icon: '🌿', group: 'Operations' },
    { href: 'ai-yield-prediction.html', label: 'AI Yield Prediction', icon: '📈', group: 'Analytics' },
    { href: 'watershed-wells.html', label: 'Watershed & Wells', icon: '🗺️', group: 'Analytics' },
    { href: 'field-compare.html', label: 'Compare Fields', icon: '⚖️', group: 'Analytics' },
    { href: 'task-calendar.html', label: 'Task Calendar', icon: '📅', group: 'Analytics' },
    { href: 'esp32-monitor.html', label: 'ESP32 Serial Monitor', icon: '🔌', group: 'Hardware & AI' },
    { href: 'voice-assistant.html', label: 'Voice Assistant', icon: '🎤', group: 'Hardware & AI' },
    { href: 'fields-devices.html', label: 'Fields & Devices', icon: '📡', group: 'Hardware & AI' },
    { href: 'login.html', label: 'Login', icon: '🔑', group: 'Account' },
    { href: 'signup.html', label: 'Sign Up', icon: '📝', group: 'Account' },
    { href: 'privacy-policy.html', label: 'Privacy Policy', icon: '🛡️', group: 'Account' },
    { href: 'terms-of-service.html', label: 'Terms of Service', icon: '📄', group: 'Account' }
];

function initUniversalPageSwitcher() {
    if (document.getElementById('knPageSwitcherWrap')) return;
    const currentFile = (window.location.pathname.split('/').pop() || 'index.html').toLowerCase();
    const hasBottomNav = Boolean(document.querySelector('.bottom-nav'));
    const bottomPx = hasBottomNav ? 74 : 18;

    const style = document.createElement('style');
    style.id = 'knPageSwitcherStyle';
    style.textContent = `
        #knPageSwitcherWrap { position: fixed; left: 16px; bottom: ${bottomPx}px; z-index: 9998; font-family: system-ui, -apple-system, 'Segoe UI', sans-serif; }
        #knPageSwitcherBtn {
            display: inline-flex; align-items: center; gap: 7px;
            background: #143627; color: #ffffff; border: 1px solid rgba(255,255,255,0.22);
            border-radius: 999px; padding: 9px 14px; font-size: 13px; font-weight: 700;
            cursor: pointer; box-shadow: 0 8px 22px rgba(10,35,22,0.28);
            transition: transform 0.15s ease, background 0.15s ease;
        }
        #knPageSwitcherBtn:hover { background: #1c4a36; transform: translateY(-1px); }
        #knPageSwitcherMenu {
            position: absolute; left: 0; bottom: 48px; width: 270px; max-height: 70vh; overflow-y: auto;
            background: #ffffff; color: #17251e; border: 1px solid #d5e1da;
            border-radius: 14px; padding: 10px; box-shadow: 0 18px 42px rgba(10,35,22,0.24);
            display: none;
        }
        #knPageSwitcherMenu.open { display: block; }
        .kn-sw-hdr { font-size: 11px; font-weight: 800; letter-spacing: .06em; text-transform: uppercase; color: #5b7266; padding: 6px 8px 4px; }
        .kn-sw-link {
            display: flex; align-items: center; gap: 8px; padding: 7px 10px; border-radius: 9px;
            font-size: 13px; font-weight: 600; color: #1b3126; text-decoration: none;
        }
        .kn-sw-link:hover { background: #edf5f0; }
        .kn-sw-link.active { background: #dff1e7; color: #0f5132; font-weight: 800; }
    `;
    document.head.appendChild(style);

    const wrap = document.createElement('div');
    wrap.id = 'knPageSwitcherWrap';

    const menu = document.createElement('div');
    menu.id = 'knPageSwitcherMenu';
    menu.setAttribute('role', 'menu');

    const groups = [...new Set(KRISHINAYAN_PAGES.map((p) => p.group))];
    groups.forEach((grp) => {
        const hdr = document.createElement('div');
        hdr.className = 'kn-sw-hdr';
        hdr.textContent = grp;
        menu.appendChild(hdr);
        KRISHINAYAN_PAGES.filter((p) => p.group === grp).forEach((p) => {
            const a = document.createElement('a');
            a.className = 'kn-sw-link' + (currentFile === p.href.toLowerCase() ? ' active' : '');
            a.href = p.href;
            a.textContent = `${p.icon} ${p.label}`;
            menu.appendChild(a);
        });
    });

    const btn = document.createElement('button');
    btn.id = 'knPageSwitcherBtn';
    btn.type = 'button';
    btn.setAttribute('aria-expanded', 'false');
    const activePage = KRISHINAYAN_PAGES.find((p) => p.href.toLowerCase() === currentFile);
    btn.textContent = `🧭 ${activePage ? activePage.label : 'Switch Page'} ▾`;

    btn.addEventListener('click', (e) => {
        e.stopPropagation();
        const isOpen = menu.classList.toggle('open');
        btn.setAttribute('aria-expanded', isOpen ? 'true' : 'false');
    });
    document.addEventListener('click', (e) => {
        if (!wrap.contains(e.target)) {
            menu.classList.remove('open');
            btn.setAttribute('aria-expanded', 'false');
        }
    });

    wrap.appendChild(menu);
    wrap.appendChild(btn);
    document.body.appendChild(wrap);
}

// Boot: attach a universal field switcher and global page switcher to every page.
// Run on DOMContentLoaded so the elements exist.
document.addEventListener('DOMContentLoaded', () => {
    populateFieldSwitcher();
    initUniversalPageSwitcher();
});
