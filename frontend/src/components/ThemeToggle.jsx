import React from 'react';
import { Moon, Sun } from 'lucide-react';

export default function ThemeToggle({ theme, setTheme, full = false }) {
  const isLight = theme === 'light';
  return (
    <button
      className={`theme-toggle ${full ? 'full' : ''}`}
      aria-label={isLight ? 'Switch to dark mode' : 'Switch to light mode'}
      onClick={() => setTheme(isLight ? 'dark' : 'light')}
      type="button"
    >
      {isLight ? <Moon size={16} /> : <Sun size={16} />}
      {full && <span>{isLight ? 'Dark Mode' : 'Light Mode'}</span>}
    </button>
  );
}
