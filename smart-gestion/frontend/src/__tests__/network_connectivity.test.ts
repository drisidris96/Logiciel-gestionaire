import { describe, expect, it } from 'vitest';
import arLocale from '../i18n/locales/ar.json';
import enLocale from '../i18n/locales/en.json';
import frLocale from '../i18n/locales/fr.json';
import { getApiBase, getServerOrigin, setServerOrigin } from '../lib/api';

describe('Multi-Network Connectivity', () => {
  it('supports dynamic server origin with /api/v1 fallback', () => {
    setServerOrigin('');
    expect(getServerOrigin()).toBe('');
    expect(getApiBase()).toBe('/api/v1');

    setServerOrigin('https://192.168.1.100:8443/');
    expect(getServerOrigin()).toBe('https://192.168.1.100:8443');
    expect(getApiBase()).toBe('https://192.168.1.100:8443/api/v1');
    setServerOrigin('');
  });

  it('has identical networkPage i18n keys in ar/fr/en', () => {
    const ref = Object.keys(enLocale.networkPage).sort();
    expect(ref.length).toBeGreaterThan(10);
    for (const loc of [arLocale, frLocale]) {
      expect(Object.keys(loc.networkPage).sort()).toEqual(ref);
    }
  });
});
