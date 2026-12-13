// Converts Tailwind v4 oklch() and color-mix() in built CSS to sRGB rgb()/rgba() for Electron 22 (Chromium 108 / Win 7-8.1).
import fs from 'fs';
import path from 'path';

const distDir = process.argv[2];
if (!distDir) {
  console.error('Usage: node downlevel-legacy-css.mjs <dist-assets-dir>');
  process.exit(1);
}

function oklchToRgb(l, c, hDeg, alpha) {
  const h = (hDeg * Math.PI) / 180;
  const a = c * Math.cos(h);
  const b = c * Math.sin(h);

  const l_ = l + 0.3963377774 * a + 0.2158037573 * b;
  const m_ = l - 0.1055613458 * a - 0.0638541728 * b;
  const s_ = l - 0.0894841775 * a - 1.291485548 * b;

  const l3 = l_ * l_ * l_;
  const m3 = m_ * m_ * m_;
  const s3 = s_ * s_ * s_;

  const linToSrgb = (v) => {
    const clamped = Math.max(0, Math.min(1, v));
    return clamped <= 0.0031308
      ? 12.92 * clamped
      : 1.055 * Math.pow(clamped, 1 / 2.4) - 0.055;
  };

  const r = Math.round(linToSrgb(+4.0767416621 * l3 - 3.3077115913 * m3 + 0.2309699292 * s3) * 255);
  const g = Math.round(linToSrgb(-1.2684380046 * l3 + 2.6097574011 * m3 - 0.3413193965 * s3) * 255);
  const bl = Math.round(linToSrgb(-0.0041960863 * l3 - 0.7034186147 * m3 + 1.707614701 * s3) * 255);

  if (alpha !== undefined && alpha < 1) {
    return `rgba(${r}, ${g}, ${bl}, ${alpha})`;
  }
  return `rgb(${r}, ${g}, ${bl})`;
}

for (const file of fs.readdirSync(distDir)) {
  if (!file.endsWith('.css')) continue;
  const fp = path.join(distDir, file);
  let css = fs.readFileSync(fp, 'utf-8');

  css = css.replace(
    /oklch\(\s*([\d.]+)(%?)\s+([\d.]+)\s+([\d.]+)(?:\s*\/\s*([\d.]+%?))?\s*\)/g,
    (_, lStr, lPct, cStr, hStr, aStr) => {
      const l = lPct ? parseFloat(lStr) / 100 : parseFloat(lStr);
      const c = parseFloat(cStr);
      const h = parseFloat(hStr);
      let alpha;
      if (aStr !== undefined) {
        alpha = aStr.endsWith('%') ? parseFloat(aStr) / 100 : parseFloat(aStr);
      }
      return oklchToRgb(l, c, h, alpha);
    }
  );

  // Fallback color-mix() for Chromium 108
  css = css.replace(/color-mix\([^)]+\)/g, 'rgba(15, 118, 110, 0.14)');

  fs.writeFileSync(fp, css, 'utf-8');
  console.log(`Downleveled CSS for Legacy Chromium 108: ${file}`);
}
