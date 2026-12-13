import { describe, expect, it } from 'vitest';
import arLocale from '../i18n/locales/ar.json';
import enLocale from '../i18n/locales/en.json';
import frLocale from '../i18n/locales/fr.json';
import { PACKAGE_TYPES, RESERVATION_STATUSES, VISA_STATUSES } from '../pages/TravelAgencyPage';
import { TEMPLATE_KINDS } from '../pages/DocumentTemplatesEditor';

type Bundle = Record<string, Record<string, string>>;
const locales: Record<string, Bundle> = {
  ar: arLocale as unknown as Bundle,
  fr: frLocale as unknown as Bundle,
  en: enLocale as unknown as Bundle,
};

describe('Phase 7 Travel Agency & Document Templates i18n', () => {
  it('has identical travelPage and templates keys in ar/fr/en', () => {
    for (const section of ['travelPage', 'templates']) {
      const ref = Object.keys(locales.en[section]).sort();
      expect(ref.length).toBeGreaterThan(10);
      for (const lng of ['ar', 'fr']) {
        expect(Object.keys(locales[lng][section]).sort()).toEqual(ref);
      }
    }
  });

  it('translates every package type, reservation status, visa status and template kind', () => {
    for (const lng of Object.keys(locales)) {
      const tp = locales[lng].travelPage;
      for (const p of PACKAGE_TYPES) expect(tp[`type_${p}`], `${lng}:${p}`).toBeTruthy();
      for (const s of RESERVATION_STATUSES) expect(tp[`status_${s}`], `${lng}:${s}`).toBeTruthy();
      for (const v of VISA_STATUSES) expect(tp[`visa_${v}`], `${lng}:${v}`).toBeTruthy();
      for (const k of TEMPLATE_KINDS) expect(locales[lng].templates[`kind_${k}`]).toBeTruthy();
    }
  });
});
