/* ============================================================
   ASYV MIS — theme controller (light / dark)
   A single external store shared by the public homepage and every
   signed-in workspace so the toggle stays in sync everywhere.
   Preference is persisted to localStorage and applied to <html>.
   ============================================================ */
import {useSyncExternalStore} from 'react';
import {Sun, Moon} from 'lucide-react';

const STORAGE_KEY = 'asyv-theme';

function readStoredTheme() {
  if (typeof window === 'undefined') return 'light';
  try {
    const stored = window.localStorage.getItem(STORAGE_KEY);
    if (stored === 'dark' || stored === 'light') return stored;
    // Fall back to the operating-system preference on first visit.
    if (window.matchMedia && window.matchMedia('(prefers-color-scheme: dark)').matches) return 'dark';
  } catch { /* storage unavailable — ignore */ }
  return 'light';
}

export function applyTheme(theme) {
  if (typeof document === 'undefined') return;
  const root = document.documentElement;
  root.setAttribute('data-theme', theme);
  try { root.style.colorScheme = theme; } catch { /* ignore */ }
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute('content', theme === 'dark' ? '#0b120e' : '#153f33');
}

let currentTheme = readStoredTheme();
const listeners = new Set();

function emit() { listeners.forEach((fn) => fn()); }
function subscribe(callback) { listeners.add(callback); return () => listeners.delete(callback); }
function getSnapshot() { return currentTheme; }

export function setTheme(next) {
  const value = next === 'dark' ? 'dark' : 'light';
  if (value === currentTheme) return;
  currentTheme = value;
  try { window.localStorage.setItem(STORAGE_KEY, value); } catch { /* ignore */ }
  applyTheme(value);
  emit();
}

export function toggleTheme() { setTheme(currentTheme === 'dark' ? 'light' : 'dark'); }

export function useTheme() { return useSyncExternalStore(subscribe, getSnapshot, getSnapshot); }

/* Apply the persisted theme as soon as this module loads. */
applyTheme(currentTheme);

export function ThemeToggle({className = '', showLabel = true}) {
  const theme = useTheme();
  const isDark = theme === 'dark';
  return (
    <button
      type="button"
      className={'asyv-theme-toggle' + (isDark ? ' is-dark' : '') + (className ? ' ' + className : '')}
      onClick={toggleTheme}
      role="switch"
      aria-checked={isDark}
      aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
      title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
    >
      <span className="asyv-theme-toggle-track" aria-hidden="true">
        <Sun className="asyv-theme-toggle-icon asyv-theme-sun" size={14} />
        <Moon className="asyv-theme-toggle-icon asyv-theme-moon" size={14} />
        <span className="asyv-theme-toggle-thumb" />
      </span>
      {showLabel && <span className="asyv-theme-toggle-label">{isDark ? 'Dark' : 'Light'}</span>}
    </button>
  );
}

export default ThemeToggle;
