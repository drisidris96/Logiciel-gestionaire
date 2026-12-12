/**
 * Global USB & Bluetooth HID keyboard-wedge barcode scanner listener hook.
 *
 * Physical USB and Bluetooth HID scanners emit rapid printable ASCII keystrokes
 * (< 30-45ms between characters) terminated by `Enter`. This hook captures scanner
 * bursts cleanly without interfering with normal human typing inside form inputs.
 */

import { useEffect, useRef } from 'react';

interface UseBarcodeScannerOptions {
  enabled?: boolean;
  minLength?: number;
  maxInterKeyMs?: number;
  onScan: (barcode: string) => void;
}

export function useBarcodeScanner({
  enabled = true,
  minLength = 4,
  maxInterKeyMs = 45,
  onScan,
}: UseBarcodeScannerOptions): void {
  const onScanRef = useRef(onScan);
  useEffect(() => {
    onScanRef.current = onScan;
  }, [onScan]);

  const bufferRef = useRef<string>('');
  const lastKeyTimeRef = useRef<number>(0);

  useEffect(() => {
    if (!enabled) return;

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.ctrlKey || event.altKey || event.metaKey) {
        return;
      }

      const now = performance.now();
      const elapsed = now - lastKeyTimeRef.current;

      if (event.key === 'Enter') {
        const candidate = bufferRef.current.trim();
        bufferRef.current = '';
        lastKeyTimeRef.current = 0;

        if (candidate.length >= minLength && elapsed <= maxInterKeyMs * 2.5) {
          event.preventDefault();
          event.stopPropagation();
          onScanRef.current(candidate);
        }
        return;
      }

      if (event.key.length === 1) {
        const code = event.key.charCodeAt(0);
        if (code >= 32 && code <= 126) {
          if (elapsed > maxInterKeyMs && bufferRef.current.length > 0) {
            bufferRef.current = event.key;
          } else {
            bufferRef.current += event.key;
          }
          lastKeyTimeRef.current = now;
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown, true);
    return () => {
      window.removeEventListener('keydown', handleKeyDown, true);
    };
  }, [enabled, minLength, maxInterKeyMs]);
}
