import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import ar from './locales/ar.json';
import fr from './locales/fr.json';
import en from './locales/en.json';

export type Language = 'ar' | 'fr' | 'en';
export type Direction = 'rtl' | 'ltr';

const DICTIONARIES: Record<Language, Record<string, unknown>> = { ar, fr, en };
const STORAGE_KEY = 'sg_language';

interface I18nContextValue {
  language: Language;
  dir: Direction;
  setLanguage: (lang: Language) => void;
  t: (path: string, vars?: Record<string, string | number>) => string;
  pickLocalized: (item: { name_ar?: string; name_fr?: string; name_en?: string }) => string;
}

const I18nContext = createContext<I18nContextValue | undefined>(undefined);

function lookupKey(dict: Record<string, unknown>, path: string): string | undefined {
  const parts = path.split('.');
  let cursor: unknown = dict;
  for (let i = 0; i < parts.length; i += 1) {
    if (!cursor || typeof cursor !== 'object') {
      return undefined;
    }
    const obj = cursor as Record<string, unknown>;
    const remaining = parts.slice(i).join('.');
    if (remaining in obj && typeof obj[remaining] === 'string') {
      return obj[remaining] as string;
    }
    const part = parts[i];
    if (part in obj) {
      cursor = obj[part];
    } else {
      return undefined;
    }
  }
  return typeof cursor === 'string' ? cursor : undefined;
}

export const I18nProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [language, setLanguageState] = useState<Language>(() => {
    try {
      const saved = window.localStorage.getItem(STORAGE_KEY);
      if (saved === 'ar' || saved === 'fr' || saved === 'en') {
        return saved;
      }
    } catch {
      // Ignore storage access errors in restricted webviews
    }
    return 'ar';
  });

  const dir: Direction = language === 'ar' ? 'rtl' : 'ltr';

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = dir;
    try {
      window.localStorage.setItem(STORAGE_KEY, language);
    } catch {
      // Ignore storage errors
    }
  }, [language, dir]);

  const setLanguage = useCallback((lang: Language) => {
    setLanguageState(lang);
  }, []);

  const t = useCallback(
    (path: string, vars?: Record<string, string | number>): string => {
      const raw =
        lookupKey(DICTIONARIES[language], path) ??
        lookupKey(DICTIONARIES.ar, path) ??
        path;
      if (!vars) return raw;
      return Object.entries(vars).reduce(
        (acc, [k, v]) => acc.replace(new RegExp(`\\{${k}\\}`, 'g'), String(v)),
        raw
      );
    },
    [language]
  );

  const pickLocalized = useCallback(
    (item: { name_ar?: string; name_fr?: string; name_en?: string }): string => {
      if (language === 'fr') return item.name_fr || item.name_ar || item.name_en || '';
      if (language === 'en') return item.name_en || item.name_fr || item.name_ar || '';
      return item.name_ar || item.name_fr || item.name_en || '';
    },
    [language]
  );

  const value = useMemo(
    () => ({ language, dir, setLanguage, t, pickLocalized }),
    [language, dir, setLanguage, t, pickLocalized]
  );

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
};

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) {
    throw new Error('useI18n must be used inside an I18nProvider');
  }
  return ctx;
}
