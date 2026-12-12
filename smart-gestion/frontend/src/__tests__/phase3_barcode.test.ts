import { describe, expect, it, vi } from 'vitest';
import { renderHook } from '@testing-library/react';
import {
  computeEan13CheckDigit,
  encodeCode128bBits,
  encodeEan13Bits,
  isValidCode128,
  isValidEan13,
  renderBarcodeSvgMarkup,
} from '../lib/barcode';
import { useBarcodeScanner } from '../lib/useBarcodeScanner';

describe('SMART GESTION Phase 3 Barcode Engine & HID Scanner Suite', () => {
  it('computes and validates exact GS1 modulo-10 EAN-13 check digits', () => {
    expect(computeEan13CheckDigit('200000000010')).toBe('7');
    expect(computeEan13CheckDigit('200000000020')).toBe('6');
    expect(computeEan13CheckDigit('200000000030')).toBe('5');
    expect(computeEan13CheckDigit('613000123456')).toBe('3');

    expect(isValidEan13('2000000000107')).toBe(true);
    expect(isValidEan13('2000000000108')).toBe(false);
    expect(isValidEan13('ABC123')).toBe(false);
  });

  it('encodes 95-module EAN-13 and Code 128-B binary patterns and renders crisp vector SVG', () => {
    const eanBits = encodeEan13Bits('2000000000107');
    expect(eanBits).toHaveLength(95);
    expect(eanBits.startsWith('101')).toBe(true);
    expect(eanBits.endsWith('101')).toBe(true);

    expect(isValidCode128('SG-POS-SCN-2D')).toBe(true);
    const c128Bits = encodeCode128bBits('SG-POS-SCN-2D');
    expect(c128Bits.length).toBeGreaterThan(100);
    // Code 128 Stop pattern (2331112) always ends with 2 bars ('11')
    expect(c128Bits.endsWith('11')).toBe(true);

    const svg = renderBarcodeSvgMarkup('2000000000107', 'EAN13');
    expect(svg).toContain('<svg');
    expect(svg).toContain('2000000000107');
    expect(svg).toContain('<rect');
  });

  it('captures rapid USB / Bluetooth HID keyboard-wedge scanner bursts terminated by Enter', () => {
    const onScan = vi.fn();
    renderHook(() => useBarcodeScanner({ enabled: true, onScan }));

    const code = '2000000000107';
    for (const ch of code) {
      window.dispatchEvent(new KeyboardEvent('keydown', { key: ch, bubbles: true }));
    }
    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));

    expect(onScan).toHaveBeenCalledTimes(1);
    expect(onScan).toHaveBeenCalledWith('2000000000107');
  });
});
