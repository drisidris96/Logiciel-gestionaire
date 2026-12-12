import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Barcode,
  Camera,
  CameraOff,
  CheckCircle2,
  FileDown,
  Info,
  Plus,
  Printer,
  QrCode,
  Search,
  Sparkles,
  Star,
  Trash2,
  X,
} from 'lucide-react';
import { useI18n, type Language } from '../i18n';
import {
  assignBarcodeApi,
  bulkGenerateBarcodesApi,
  deleteBarcodeApi,
  downloadBarcodeLabelsPdfApi,
  fetchItems,
  generateInternalBarcodeApi,
  lookupBarcodeApi,
  setPrimaryBarcodeApi,
} from '../lib/api';
import {
  computeEan13CheckDigit,
  isValidEan13,
  openPrintableBarcodeSheet,
  renderBarcodeSvgMarkup,
} from '../lib/barcode';
import { formatDzd } from '../lib/format';
import { useBarcodeScanner } from '../lib/useBarcodeScanner';
import type {
  BarcodeLookupResult,
  BarcodeStandard,
  ItemBarcodeRecord,
  ItemRecord,
  LabelPrintQueueEntry,
  LabelSize,
  OrganizationSettings,
  UserProfile,
} from '../types';

interface BarcodesPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
  focusedItemId?: string | null;
}

type BarcodeTab = 'registry' | 'labels' | 'scanner';

interface BarcodeDetectorLike {
  detect(source: HTMLVideoElement): Promise<Array<{ rawValue?: string }>>;
}

export const BarcodesPage: React.FC<BarcodesPageProps> = ({
  user,
  orgSettings,
  focusedItemId,
}) => {
  const { language, t, pickLocalized } = useI18n();

  const canManageBarcodes =
    user.is_superuser || user.permissions.includes('barcodes.manage');

  const numberFormat = orgSettings?.number_format || '1 234,56';
  const currencySymbol = orgSettings?.default_currency_symbol || 'دج';

  const [activeTab, setActiveTab] = useState<BarcodeTab>('registry');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Registry state
  const [items, setItems] = useState<ItemRecord[]>([]);
  const [search, setSearch] = useState('');
  const [onlyMissing, setOnlyMissing] = useState(false);
  const [genStandard, setGenStandard] = useState<BarcodeStandard>('EAN13');
  const [busyItemId, setBusyItemId] = useState<string | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);

  // Per-item manual barcode assignment inputs
  const [manualInputs, setManualInputs] = useState<
    Record<string, { code: string; standard: BarcodeStandard }>
  >({});

  // Label Print Studio state
  const [printQueue, setPrintQueue] = useState<LabelPrintQueueEntry[]>([]);
  const [selectedAddItemId, setSelectedAddItemId] = useState('');
  const [labelSize, setLabelSize] = useState<LabelSize>('50x30');
  const [printLanguage, setPrintLanguage] = useState<Language>(language);
  const [showPrice, setShowPrice] = useState(true);
  const [showSku, setShowSku] = useState(true);
  const [showOrgName, setShowOrgName] = useState(true);
  const [exportingPdf, setExportingPdf] = useState(false);

  // Scanner & POS Readiness Test state
  const [scanInput, setScanInput] = useState('');
  const [scanResult, setScanResult] = useState<BarcodeLookupResult | null>(null);
  const [scanBusy, setScanBusy] = useState(false);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraNotice, setCameraNotice] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const streamRef = useRef<MediaStream | null>(null);
  const rafRef = useRef<number | null>(null);

  const loadCatalogItems = useCallback(async () => {
    try {
      const res = await fetchItems({
        search: search.trim() || undefined,
        missing_barcode_only: onlyMissing,
        page: 1,
        page_size: 100,
      });
      const ordered = [...res.items];
      if (focusedItemId) {
        ordered.sort((a, b) =>
          a.id === focusedItemId ? -1 : b.id === focusedItemId ? 1 : 0
        );
      }
      setItems(ordered);

      // Initialize default queue preview with first barcoded item if queue is empty
      setPrintQueue((prev) => {
        if (prev.length > 0) return prev;
        const focusMatch = focusedItemId
          ? ordered.find((i) => i.id === focusedItemId && i.barcodes.length > 0)
          : null;
        const candidate = focusMatch || ordered.find((i) => i.barcodes.length > 0);
        if (!candidate || candidate.barcodes.length === 0) return prev;
        const primary =
          candidate.barcodes.find((b) => b.is_primary) || candidate.barcodes[0];
        return [
          {
            item: candidate,
            barcode_value: primary.barcode_value,
            barcode_standard: primary.barcode_standard,
            is_internal_generated: primary.is_internal_generated,
            copies: 2,
          },
        ];
      });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  }, [search, onlyMissing, focusedItemId]);

  useEffect(() => {
    loadCatalogItems();
  }, [loadCatalogItems]);

  const stopCamera = useCallback(() => {
    if (rafRef.current !== null) {
      window.cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      for (const track of streamRef.current.getTracks()) {
        track.stop();
      }
      streamRef.current = null;
    }
    setCameraActive(false);
  }, []);

  useEffect(() => {
    return () => {
      stopCamera();
    };
  }, [stopCamera]);

  const executeBarcodeLookup = useCallback(
    async (rawCode: string) => {
      const code = rawCode.trim();
      if (!code) return;
      setScanBusy(true);
      setBanner(null);
      try {
        const result = await lookupBarcodeApi(code);
        setScanResult(result);
        setScanInput(code);
      } catch {
        setScanResult(null);
        setBanner({
          type: 'err',
          text: t('barcodesPage.scanner.notFound').replace('{code}', code),
        });
      } finally {
        setScanBusy(false);
      }
    },
    [t]
  );

  // Global USB / Bluetooth HID keyboard-wedge scanner listener
  useBarcodeScanner({
    enabled: true,
    onScan: (scannedCode) => {
      setActiveTab('scanner');
      executeBarcodeLookup(scannedCode);
    },
  });

  const enqueueItemForPrinting = (
    itm: ItemRecord,
    bc?: ItemBarcodeRecord,
    switchToStudio = true
  ) => {
    const chosen =
      bc || itm.barcodes.find((b) => b.is_primary) || itm.barcodes[0];
    if (!chosen) return;

    setPrintQueue((prev) => {
      const idx = prev.findIndex(
        (e) =>
          e.item.id === itm.id && e.barcode_value === chosen.barcode_value
      );
      if (idx >= 0) {
        const updated = { ...prev[idx], item: itm, copies: prev[idx].copies + 1 };
        const rest = prev.filter((_, i) => i !== idx);
        return [updated, ...rest];
      }
      return [
        {
          item: itm,
          barcode_value: chosen.barcode_value,
          barcode_standard: chosen.barcode_standard,
          is_internal_generated: chosen.is_internal_generated,
          copies: 2,
        },
        ...prev,
      ];
    });

    if (switchToStudio) {
      setActiveTab('labels');
    }
  };

  const handleGenerateBarcode = async (itm: ItemRecord) => {
    setBanner(null);
    setBusyItemId(itm.id);
    try {
      const res = await generateInternalBarcodeApi(itm.id, {
        barcode_standard: genStandard,
        make_primary: !itm.primary_barcode,
      });
      setBanner({
        type: 'ok',
        text: t('barcodesPage.registry.generatedSuccess').replace(
          '{code}',
          res.barcode.barcode_value
        ),
      });
      await loadCatalogItems();
      const updatedItem: ItemRecord = {
        ...itm,
        primary_barcode: res.item_primary_barcode,
        barcodes: [res.barcode, ...itm.barcodes],
      };
      enqueueItemForPrinting(updatedItem, res.barcode, false);
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    } finally {
      setBusyItemId(null);
    }
  };

  const handleBulkGenerate = async () => {
    setBanner(null);
    setBulkBusy(true);
    try {
      const res = await bulkGenerateBarcodesApi({
        barcode_standard: genStandard,
      });
      setBanner({
        type: 'ok',
        text: t('barcodesPage.registry.bulkSuccess').replace(
          '{count}',
          String(res.generated_count)
        ),
      });
      await loadCatalogItems();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    } finally {
      setBulkBusy(false);
    }
  };

  const handleAssignManualBarcode = async (itm: ItemRecord) => {
    const entry = manualInputs[itm.id];
    if (!entry || !entry.code.trim()) return;
    setBanner(null);
    setBusyItemId(itm.id);
    try {
      const bc = await assignBarcodeApi(itm.id, {
        barcode_value: entry.code.trim(),
        barcode_standard: entry.standard,
        is_primary: !itm.primary_barcode,
      });
      setManualInputs((prev) => ({
        ...prev,
        [itm.id]: { code: '', standard: entry.standard },
      }));
      setBanner({
        type: 'ok',
        text: t('barcodesPage.registry.assignedSuccess')
          .replace('{code}', bc.barcode_value)
          .replace('{sku}', itm.sku),
      });
      await loadCatalogItems();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    } finally {
      setBusyItemId(null);
    }
  };

  const handleSetPrimary = async (bc: ItemBarcodeRecord) => {
    setBanner(null);
    try {
      await setPrimaryBarcodeApi(bc.id);
      await loadCatalogItems();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  };

  const handleDeleteBarcode = async (bc: ItemBarcodeRecord) => {
    setBanner(null);
    try {
      await deleteBarcodeApi(bc.id);
      setPrintQueue((prev) =>
        prev.filter((q) => q.barcode_value !== bc.barcode_value)
      );
      setBanner({ type: 'ok', text: t('barcodesPage.registry.deleteConfirm') });
      await loadCatalogItems();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  };

  const handleStartCamera = async () => {
    setCameraNotice(null);
    const DetectorCtor = (
      window as unknown as {
        BarcodeDetector?: new (opts: { formats: string[] }) => BarcodeDetectorLike;
      }
    ).BarcodeDetector;

    if (!DetectorCtor || !navigator.mediaDevices?.getUserMedia) {
      setCameraNotice(t('barcodesPage.scanner.cameraUnsupported'));
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'environment' },
      });
      streamRef.current = stream;
      setCameraActive(true);

      window.setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      }, 60);

      const detector = new DetectorCtor({ formats: ['ean_13', 'code_128'] });
      const scanLoop = async () => {
        if (!streamRef.current) return;
        if (videoRef.current && videoRef.current.readyState >= 2) {
          try {
            const codes = await detector.detect(videoRef.current);
            const hit = codes.find((c) => c.rawValue && c.rawValue.trim());
            if (hit?.rawValue) {
              stopCamera();
              await executeBarcodeLookup(hit.rawValue);
              return;
            }
          } catch {
            // Continue scanning frames
          }
        }
        rafRef.current = window.requestAnimationFrame(scanLoop);
      };
      rafRef.current = window.requestAnimationFrame(scanLoop);
    } catch {
      setCameraNotice(t('barcodesPage.scanner.cameraPermissionError'));
      stopCamera();
    }
  };

  const barcodedItems = useMemo(
    () => items.filter((i) => i.barcodes.length > 0),
    [items]
  );

  const totalQueuedLabels = useMemo(
    () => printQueue.reduce((acc, q) => acc + q.copies, 0),
    [printQueue]
  );

  const previewEntry = printQueue[0] || null;

  const orgPrintName = useMemo(() => {
    if (!orgSettings) return 'SMART GESTION';
    return printLanguage === 'ar'
      ? orgSettings.name_ar
      : printLanguage === 'fr'
        ? orgSettings.name_fr
        : orgSettings.name_en;
  }, [orgSettings, printLanguage]);

  const handlePrintNow = () => {
    if (printQueue.length === 0) return;
    const ok = openPrintableBarcodeSheet({
      entries: printQueue,
      labelSize,
      printLanguage,
      orgName: orgPrintName,
      numberFormat,
      currencySymbol,
      showPrice,
      showSku,
      showOrgName,
    });
    if (!ok) {
      setBanner({ type: 'err', text: t('barcodesPage.labels.popupBlocked') });
    }
  };

  const handleExportPdf = async () => {
    if (printQueue.length === 0) return;
    setBanner(null);
    setExportingPdf(true);
    try {
      await downloadBarcodeLabelsPdfApi({
        items: printQueue.map((q) => ({
          item_id: q.item.id,
          barcode_value: q.barcode_value,
          copies: q.copies,
        })),
        label_size: labelSize,
        language: printLanguage,
        show_price: showPrice,
        show_sku: showSku,
        show_org_name: showOrgName,
      });
      setBanner({ type: 'ok', text: t('barcodesPage.labels.pdfSuccess') });
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    } finally {
      setExportingPdf(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Page Title */}
      <div>
        <h1 className="text-2xl font-extrabold tracking-tight">
          {t('barcodesPage.title')}
        </h1>
        <p className="text-sm mt-1" style={{ color: 'var(--sg-text-secondary)' }}>
          {t('barcodesPage.subtitle')}
        </p>
      </div>

      {/* GS1 Internal Numbering Honesty Policy Notice */}
      <div
        className="rounded-xl p-4 flex items-start gap-3"
        style={{
          backgroundColor: 'var(--sg-brand-soft)',
          border: '1px solid var(--sg-border)',
        }}
      >
        <Info
          className="w-5 h-5 shrink-0 mt-0.5"
          style={{ color: 'var(--sg-brand)' }}
        />
        <div className="text-xs leading-relaxed">
          <div className="font-extrabold" style={{ color: 'var(--sg-brand)' }}>
            {t('barcodesPage.gs1NoticeTitle')}
          </div>
          <div className="mt-0.5" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('barcodesPage.gs1NoticeBody')}
          </div>
        </div>
      </div>

      {banner && (
        <div
          role="alert"
          className="rounded-xl px-4 py-3 text-sm font-semibold flex items-center justify-between gap-3"
          style={{
            backgroundColor:
              banner.type === 'ok' ? 'var(--sg-brand-soft)' : 'rgba(220,38,38,0.12)',
            color: banner.type === 'ok' ? 'var(--sg-brand)' : 'var(--sg-danger)',
          }}
        >
          <span>{banner.text}</span>
          <button
            type="button"
            onClick={() => setBanner(null)}
            className="cursor-pointer"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Sub-Tabs */}
      <div className="flex flex-wrap gap-2">
        {(
          [
            {
              key: 'registry',
              icon: Barcode,
              label: t('barcodesPage.tabs.registry'),
            },
            {
              key: 'labels',
              icon: Printer,
              label: `${t('barcodesPage.tabs.labels')} (${totalQueuedLabels})`,
            },
            {
              key: 'scanner',
              icon: QrCode,
              label: t('barcodesPage.tabs.scanner'),
            },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              id={`barcodes-tab-${tab.key}`}
              type="button"
              onClick={() => setActiveTab(tab.key)}
              className="px-4 py-2.5 rounded-xl text-sm font-bold flex items-center gap-2 transition-colors cursor-pointer"
              style={{
                backgroundColor: active ? 'var(--sg-brand)' : 'var(--sg-surface)',
                color: active ? '#ffffff' : 'var(--sg-text-secondary)',
                border: `1px solid ${active ? 'var(--sg-brand)' : 'var(--sg-border)'}`,
              }}
            >
              <Icon className="w-4 h-4" />
              <span>{tab.label}</span>
            </button>
          );
        })}
      </div>

      {/* TAB 1: BARCODE REGISTRY & GENERATION */}
      {activeTab === 'registry' && (
        <div className="space-y-4">
          <div className="sg-card p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap items-center gap-2 flex-1 min-w-[240px]">
              <div className="relative flex-1 min-w-[200px] max-w-md">
                <Search
                  className="w-4 h-4 absolute top-1/2 -translate-y-1/2 pointer-events-none"
                  style={{
                    color: 'var(--sg-text-muted)',
                    insetInlineStart: '0.85rem',
                  }}
                />
                <input
                  id="barcodes-search-input"
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder={t('itemsPage.filters.searchPlaceholder')}
                  className="sg-input w-full"
                  style={{ paddingInlineStart: '2.4rem' }}
                />
              </div>

              <button
                id="barcodes-filter-all"
                type="button"
                onClick={() => setOnlyMissing(false)}
                className="px-3 py-2 rounded-xl text-xs font-bold cursor-pointer"
                style={{
                  backgroundColor: !onlyMissing
                    ? 'var(--sg-brand-soft)'
                    : 'var(--sg-surface-muted)',
                  color: !onlyMissing
                    ? 'var(--sg-brand)'
                    : 'var(--sg-text-secondary)',
                }}
              >
                {t('barcodesPage.registry.filterAll')}
              </button>

              <button
                id="barcodes-filter-missing"
                type="button"
                onClick={() => setOnlyMissing(true)}
                className="px-3 py-2 rounded-xl text-xs font-bold cursor-pointer"
                style={{
                  backgroundColor: onlyMissing
                    ? 'rgba(217,119,6,0.16)'
                    : 'var(--sg-surface-muted)',
                  color: onlyMissing
                    ? 'var(--sg-warning)'
                    : 'var(--sg-text-secondary)',
                }}
              >
                {t('barcodesPage.registry.filterMissing')}
              </button>
            </div>

            {canManageBarcodes && (
              <div className="flex flex-wrap items-center gap-2">
                <select
                  id="barcodes-standard-select"
                  value={genStandard}
                  onChange={(e) => setGenStandard(e.target.value as BarcodeStandard)}
                  aria-label={t('barcodesPage.registry.standardLabel')}
                  className="sg-input text-xs"
                >
                  <option value="EAN13">EAN-13 (200 Internal)</option>
                  <option value="CODE128">Code 128 (SG-SKU)</option>
                </select>

                <button
                  id="barcodes-bulk-generate-btn"
                  type="button"
                  disabled={bulkBusy}
                  onClick={handleBulkGenerate}
                  className="sg-btn-primary text-xs"
                >
                  <Sparkles className="w-4 h-4" />
                  <span>{t('barcodesPage.registry.bulkGenerateBtn')}</span>
                </button>
              </div>
            )}
          </div>

          <div className="space-y-3">
            {items.map((itm) => {
              const manual = manualInputs[itm.id] || {
                code: '',
                standard: 'EAN13' as BarcodeStandard,
              };
              const trimmedManual = manual.code.trim();
              let eanHint: string | null = null;
              if (
                manual.standard === 'EAN13' &&
                /^\d{12,13}$/.test(trimmedManual) &&
                !isValidEan13(trimmedManual)
              ) {
                const expected = computeEan13CheckDigit(trimmedManual.slice(0, 12));
                eanHint = t('barcodesPage.registry.invalidEan13Hint').replace(
                  '{expected}',
                  expected
                );
              }

              return (
                <div
                  key={itm.id}
                  className="sg-card p-5 space-y-4"
                  style={{
                    borderColor:
                      focusedItemId === itm.id ? 'var(--sg-brand)' : undefined,
                  }}
                >
                  <div className="flex flex-wrap items-start justify-between gap-4">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-extrabold text-base">
                          {pickLocalized(itm)}
                        </span>
                        <span
                          className="sg-badge sg-num text-xs"
                          style={{
                            backgroundColor: 'var(--sg-surface-muted)',
                            color: 'var(--sg-text)',
                          }}
                        >
                          {itm.sku}
                        </span>
                        <span
                          className="font-extrabold sg-num text-sm"
                          style={{ color: 'var(--sg-brand)' }}
                        >
                          {formatDzd(
                            itm.selling_price,
                            language,
                            numberFormat,
                            currencySymbol
                          )}
                        </span>
                      </div>
                      <div
                        className="text-xs mt-0.5"
                        style={{ color: 'var(--sg-text-muted)' }}
                      >
                        {itm.name_ar} • {itm.name_fr} • {itm.name_en}
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {canManageBarcodes && (
                        <button
                          id={`bc-generate-btn-${itm.sku}`}
                          type="button"
                          disabled={busyItemId === itm.id}
                          onClick={() => handleGenerateBarcode(itm)}
                          className="sg-btn-primary text-xs"
                        >
                          <Sparkles className="w-3.5 h-3.5" />
                          <span>{t('barcodesPage.registry.generateBtn')}</span>
                        </button>
                      )}

                      {itm.barcodes.length > 0 && (
                        <button
                          id={`bc-queue-print-btn-${itm.sku}`}
                          type="button"
                          onClick={() => enqueueItemForPrinting(itm)}
                          className="sg-btn-secondary text-xs"
                        >
                          <Printer className="w-3.5 h-3.5" />
                          <span>{t('barcodesPage.registry.queuePrintBtn')}</span>
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Assigned Barcodes Cards */}
                  {itm.barcodes.length > 0 && (
                    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                      {itm.barcodes.map((bc) => {
                        let svgMarkup = '';
                        try {
                          svgMarkup = renderBarcodeSvgMarkup(
                            bc.barcode_value,
                            bc.barcode_standard,
                            { barHeight: 38, showText: true }
                          );
                        } catch {
                          svgMarkup = '';
                        }

                        return (
                          <div
                            key={bc.id}
                            className="rounded-xl p-3 space-y-2.5"
                            style={{
                              backgroundColor: 'var(--sg-surface-muted)',
                              border: `1px solid ${
                                bc.is_primary ? 'var(--sg-brand)' : 'var(--sg-border)'
                              }`,
                            }}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-1.5">
                              <div className="flex items-center gap-1.5">
                                <span className="sg-badge sg-num text-[11px] font-extrabold">
                                  {bc.barcode_standard}
                                </span>
                                <span
                                  className="sg-badge text-[10px]"
                                  style={{
                                    backgroundColor: bc.is_internal_generated
                                      ? 'rgba(217,119,6,0.14)'
                                      : 'rgba(22,163,74,0.14)',
                                    color: bc.is_internal_generated
                                      ? 'var(--sg-warning)'
                                      : 'var(--sg-success)',
                                  }}
                                >
                                  {bc.is_internal_generated
                                    ? t('barcodesPage.registry.internalBadge')
                                    : t('barcodesPage.registry.commercialBadge')}
                                </span>
                              </div>

                              {bc.is_primary ? (
                                <span
                                  className="sg-badge text-[10px]"
                                  style={{
                                    backgroundColor: 'var(--sg-brand-soft)',
                                    color: 'var(--sg-brand)',
                                  }}
                                >
                                  <Star className="w-3 h-3" />
                                  <span>{t('barcodesPage.registry.makePrimary')}</span>
                                </span>
                              ) : (
                                canManageBarcodes && (
                                  <button
                                    type="button"
                                    onClick={() => handleSetPrimary(bc)}
                                    className="text-[11px] font-bold underline cursor-pointer"
                                    style={{ color: 'var(--sg-brand)' }}
                                  >
                                    {t('barcodesPage.registry.setPrimary')}
                                  </button>
                                )
                              )}
                            </div>

                            {svgMarkup && (
                              <div
                                className="rounded-lg bg-white p-2 h-16 flex items-center justify-center overflow-hidden"
                                dangerouslySetInnerHTML={{ __html: svgMarkup }}
                              />
                            )}

                            <div className="flex items-center justify-between gap-2 pt-0.5">
                              <button
                                type="button"
                                onClick={() => enqueueItemForPrinting(itm, bc)}
                                className="text-xs font-bold flex items-center gap-1 cursor-pointer"
                                style={{ color: 'var(--sg-brand)' }}
                              >
                                <Printer className="w-3.5 h-3.5" />
                                <span>{t('barcodesPage.registry.queuePrintBtn')}</span>
                              </button>

                              {canManageBarcodes && (
                                <button
                                  id={`bc-delete-${bc.barcode_value}`}
                                  type="button"
                                  onClick={() => handleDeleteBarcode(bc)}
                                  className="p-1 rounded cursor-pointer"
                                  style={{ color: 'var(--sg-danger)' }}
                                >
                                  <Trash2 className="w-3.5 h-3.5" />
                                </button>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}

                  {/* Manual / Commercial Barcode Assignment Row */}
                  {canManageBarcodes && (
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <input
                          id={`bc-manual-input-${itm.sku}`}
                          type="text"
                          value={manual.code}
                          onChange={(e) =>
                            setManualInputs((prev) => ({
                              ...prev,
                              [itm.id]: { ...manual, code: e.target.value },
                            }))
                          }
                          placeholder={t('barcodesPage.registry.manualPlaceholder')}
                          className="sg-input text-xs sg-num flex-1 min-w-[200px] max-w-sm"
                          dir="ltr"
                        />
                        <select
                          id={`bc-manual-std-${itm.sku}`}
                          value={manual.standard}
                          onChange={(e) =>
                            setManualInputs((prev) => ({
                              ...prev,
                              [itm.id]: {
                                ...manual,
                                standard: e.target.value as BarcodeStandard,
                              },
                            }))
                          }
                          className="sg-input text-xs"
                        >
                          <option value="EAN13">EAN-13</option>
                          <option value="CODE128">Code 128</option>
                        </select>
                        <button
                          id={`bc-manual-assign-btn-${itm.sku}`}
                          type="button"
                          disabled={!trimmedManual || busyItemId === itm.id}
                          onClick={() => handleAssignManualBarcode(itm)}
                          className="sg-btn-secondary text-xs disabled:opacity-40"
                        >
                          <Plus className="w-3.5 h-3.5" />
                          <span>{t('barcodesPage.registry.addManualBtn')}</span>
                        </button>
                      </div>
                      {eanHint && (
                        <div
                          className="text-xs font-semibold"
                          style={{ color: 'var(--sg-warning)' }}
                        >
                          {eanHint}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* TAB 2: LABEL PREVIEW, PRINT & VECTOR PDF STUDIO */}
      {activeTab === 'labels' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left: Queue & Copies */}
          <div className="lg:col-span-7 sg-card p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-extrabold">
                {t('barcodesPage.labels.queueTitle')}
              </h2>
              {printQueue.length > 0 && (
                <button
                  id="labels-clear-queue-btn"
                  type="button"
                  onClick={() => setPrintQueue([])}
                  className="text-xs font-bold cursor-pointer"
                  style={{ color: 'var(--sg-danger)' }}
                >
                  {t('barcodesPage.labels.clearQueue')}
                </button>
              )}
            </div>

            {/* Quick Add Product to Queue */}
            <div className="flex flex-wrap items-center gap-2">
              <select
                id="labels-add-item-select"
                value={selectedAddItemId}
                onChange={(e) => setSelectedAddItemId(e.target.value)}
                className="sg-input text-xs flex-1 min-w-[200px]"
              >
                <option value="">{t('barcodesPage.labels.addProductSelect')}</option>
                {barcodedItems.map((bi) => (
                  <option key={bi.id} value={bi.id}>
                    {bi.sku} — {pickLocalized(bi)} ({bi.primary_barcode || bi.barcodes[0]?.barcode_value})
                  </option>
                ))}
              </select>

              <button
                id="labels-add-item-btn"
                type="button"
                disabled={!selectedAddItemId}
                onClick={() => {
                  const found = barcodedItems.find((b) => b.id === selectedAddItemId);
                  if (found) {
                    enqueueItemForPrinting(found, undefined, false);
                    setSelectedAddItemId('');
                  }
                }}
                className="sg-btn-secondary text-xs disabled:opacity-40"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>{t('barcodesPage.labels.addBtn')}</span>
              </button>
            </div>

            {printQueue.length === 0 ? (
              <p
                className="text-sm py-10 text-center"
                style={{ color: 'var(--sg-text-muted)' }}
              >
                {t('barcodesPage.labels.emptyQueue')}
              </p>
            ) : (
              <div className="space-y-2.5">
                {printQueue.map((entry, idx) => (
                  <div
                    key={`${entry.item.id}-${entry.barcode_value}`}
                    className="rounded-xl p-3.5 flex flex-wrap items-center justify-between gap-3"
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      border: '1px solid var(--sg-border)',
                    }}
                  >
                    <div className="min-w-0">
                      <div className="font-bold text-sm truncate">
                        {pickLocalized(entry.item)}
                      </div>
                      <div
                        className="text-xs sg-num mt-0.5"
                        style={{ color: 'var(--sg-text-muted)' }}
                      >
                        {entry.item.sku} • {entry.barcode_standard}: {entry.barcode_value}
                      </div>
                    </div>

                    <div className="flex items-center gap-3">
                      <label className="text-xs font-bold flex items-center gap-1.5">
                        <span>{t('barcodesPage.labels.copies')}:</span>
                        <input
                          id={`label-copies-${idx}`}
                          type="number"
                          min={1}
                          max={200}
                          value={entry.copies}
                          onChange={(e) => {
                            const val = Math.max(
                              1,
                              Math.min(200, Number.parseInt(e.target.value || '1', 10))
                            );
                            setPrintQueue((prev) =>
                              prev.map((q, qIdx) =>
                                qIdx === idx ? { ...q, copies: val } : q
                              )
                            );
                          }}
                          className="sg-input w-20 text-center sg-num py-1"
                          dir="ltr"
                        />
                      </label>

                      <button
                        type="button"
                        onClick={() =>
                          setPrintQueue((prev) => prev.filter((_, qIdx) => qIdx !== idx))
                        }
                        className="p-1.5 rounded cursor-pointer"
                        style={{ color: 'var(--sg-danger)' }}
                        title={t('barcodesPage.labels.remove')}
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </div>
                ))}

                <div
                  className="text-xs font-extrabold pt-2"
                  style={{ color: 'var(--sg-brand)' }}
                >
                  {t('barcodesPage.labels.totalLabels').replace(
                    '{count}',
                    String(totalQueuedLabels)
                  )}
                </div>
              </div>
            )}
          </div>

          {/* Right: Label Configuration, Live Vector Preview & Print/PDF Actions */}
          <div className="lg:col-span-5 sg-card p-5 space-y-4">
            <h2 className="text-base font-extrabold">
              {t('barcodesPage.labels.settingsTitle')}
            </h2>

            <div>
              <label className="block text-xs font-bold mb-1">
                {t('barcodesPage.labels.labelSize')}
              </label>
              <select
                id="labels-size-select"
                value={labelSize}
                onChange={(e) => setLabelSize(e.target.value as LabelSize)}
                className="sg-input w-full text-xs"
              >
                <option value="50x30">{t('barcodesPage.labels.sizes.50x30')}</option>
                <option value="40x25">{t('barcodesPage.labels.sizes.40x25')}</option>
                <option value="38x25">{t('barcodesPage.labels.sizes.38x25')}</option>
                <option value="A4_3x8">{t('barcodesPage.labels.sizes.A4_3x8')}</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold mb-1">
                {t('barcodesPage.labels.printLanguage')}
              </label>
              <select
                id="labels-language-select"
                value={printLanguage}
                onChange={(e) => setPrintLanguage(e.target.value as Language)}
                className="sg-input w-full text-xs"
              >
                <option value="ar">{t('languages.ar')}</option>
                <option value="fr">{t('languages.fr')}</option>
                <option value="en">{t('languages.en')}</option>
              </select>
            </div>

            <div className="space-y-2 pt-1">
              <label className="flex items-center gap-2 text-xs font-bold cursor-pointer">
                <input
                  id="labels-toggle-price"
                  type="checkbox"
                  checked={showPrice}
                  onChange={(e) => setShowPrice(e.target.checked)}
                />
                <span>{t('barcodesPage.labels.showPrice')}</span>
              </label>

              <label className="flex items-center gap-2 text-xs font-bold cursor-pointer">
                <input
                  id="labels-toggle-sku"
                  type="checkbox"
                  checked={showSku}
                  onChange={(e) => setShowSku(e.target.checked)}
                />
                <span>{t('barcodesPage.labels.showSku')}</span>
              </label>

              <label className="flex items-center gap-2 text-xs font-bold cursor-pointer">
                <input
                  id="labels-toggle-org"
                  type="checkbox"
                  checked={showOrgName}
                  onChange={(e) => setShowOrgName(e.target.checked)}
                />
                <span>{t('barcodesPage.labels.showOrgName')}</span>
              </label>
            </div>

            {/* Live Vector Label Preview */}
            {previewEntry && (
              <div className="space-y-2 pt-2">
                <div
                  className="text-xs font-extrabold uppercase tracking-wider"
                  style={{ color: 'var(--sg-text-muted)' }}
                >
                  {t('barcodesPage.labels.previewTitle')} ({labelSize})
                </div>

                <div
                  className="rounded-2xl p-4 flex items-center justify-center"
                  style={{ backgroundColor: 'var(--sg-surface-muted)' }}
                >
                  <div
                    dir={printLanguage === 'ar' ? 'rtl' : 'ltr'}
                    className="bg-white text-slate-900 rounded-xl shadow-md border border-slate-200 p-3 w-full max-w-[270px] flex flex-col items-center justify-between text-center space-y-1.5"
                  >
                    {showOrgName && (
                      <div className="text-[10px] font-semibold text-slate-500 truncate max-w-full">
                        {orgPrintName}
                      </div>
                    )}
                    {(showSku || previewEntry.is_internal_generated) && (
                      <div className="text-[10px] font-bold text-slate-600 sg-num truncate max-w-full">
                        {[
                          showSku ? previewEntry.item.sku : null,
                          previewEntry.is_internal_generated ? 'INT-200' : null,
                        ]
                          .filter(Boolean)
                          .join(' • ')}
                      </div>
                    )}

                    <div className="text-xs font-extrabold truncate max-w-full">
                      {printLanguage === 'ar'
                        ? previewEntry.item.name_ar
                        : printLanguage === 'fr'
                          ? previewEntry.item.name_fr
                          : previewEntry.item.name_en}
                    </div>

                    <div
                      className="w-full h-16 flex items-center justify-center"
                      dangerouslySetInnerHTML={{
                        __html: renderBarcodeSvgMarkup(
                          previewEntry.barcode_value,
                          previewEntry.barcode_standard,
                          { barHeight: 42, showText: true }
                        ),
                      }}
                    />

                    {showPrice && (
                      <div
                        className="text-sm font-extrabold sg-num"
                        style={{ color: '#0f766e' }}
                      >
                        {formatDzd(
                          previewEntry.item.selling_price,
                          printLanguage,
                          numberFormat,
                          currencySymbol
                        )}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2">
              <button
                id="labels-print-now-btn"
                type="button"
                disabled={printQueue.length === 0}
                onClick={handlePrintNow}
                className="sg-btn-secondary w-full justify-center disabled:opacity-40"
              >
                <Printer className="w-4 h-4" />
                <span>{t('barcodesPage.labels.printNowBtn')}</span>
              </button>

              {canManageBarcodes && (
                <button
                  id="labels-export-pdf-btn"
                  type="button"
                  disabled={printQueue.length === 0 || exportingPdf}
                  onClick={handleExportPdf}
                  className="sg-btn-primary w-full justify-center disabled:opacity-40"
                >
                  <FileDown className="w-4 h-4" />
                  <span>{t('barcodesPage.labels.exportPdfBtn')}</span>
                </button>
              )}
            </div>
          </div>
        </div>
      )}

      {/* TAB 3: HARDWARE & CAMERA BARCODE SCANNER TESTER */}
      {activeTab === 'scanner' && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          <div className="lg:col-span-6 sg-card p-6 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-extrabold">
                {t('barcodesPage.scanner.title')}
              </h2>
              <span
                className="sg-badge text-xs"
                style={{
                  backgroundColor: 'rgba(22,163,74,0.13)',
                  color: 'var(--sg-success)',
                }}
              >
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>{t('barcodesPage.scanner.hidReadyBadge')}</span>
              </span>
            </div>

            <p className="text-xs" style={{ color: 'var(--sg-text-secondary)' }}>
              {t('barcodesPage.scanner.subtitle')}
            </p>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                executeBarcodeLookup(scanInput);
              }}
              className="flex flex-wrap items-center gap-2"
            >
              <input
                id="scanner-barcode-input"
                type="text"
                value={scanInput}
                onChange={(e) => setScanInput(e.target.value)}
                placeholder={t('barcodesPage.scanner.inputPlaceholder')}
                className="sg-input flex-1 sg-num"
                dir="ltr"
              />
              <button
                id="scanner-lookup-btn"
                type="submit"
                disabled={scanBusy || !scanInput.trim()}
                className="sg-btn-primary disabled:opacity-40"
              >
                <Search className="w-4 h-4" />
                <span>{t('barcodesPage.scanner.lookupBtn')}</span>
              </button>
            </form>

            <div className="pt-2 space-y-3">
              {!cameraActive ? (
                <button
                  id="scanner-camera-start-btn"
                  type="button"
                  onClick={handleStartCamera}
                  className="sg-btn-secondary text-xs"
                >
                  <Camera className="w-4 h-4" />
                  <span>{t('barcodesPage.scanner.cameraStart')}</span>
                </button>
              ) : (
                <div className="space-y-2">
                  <button
                    id="scanner-camera-stop-btn"
                    type="button"
                    onClick={stopCamera}
                    className="sg-btn-secondary text-xs"
                  >
                    <CameraOff className="w-4 h-4" />
                    <span>{t('barcodesPage.scanner.cameraStop')}</span>
                  </button>
                  <video
                    ref={videoRef}
                    muted
                    playsInline
                    className="w-full max-h-56 rounded-xl bg-black object-cover"
                  />
                </div>
              )}

              {cameraNotice && (
                <p
                  className="text-xs font-semibold rounded-xl p-3"
                  style={{
                    backgroundColor: 'var(--sg-surface-muted)',
                    color: 'var(--sg-text-secondary)',
                  }}
                >
                  {cameraNotice}
                </p>
              )}
            </div>
          </div>

          {/* Scan Match Display */}
          <div className="lg:col-span-6">
            {scanResult && (
              <div className="sg-card p-6 space-y-4">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className="sg-badge text-xs"
                    style={{
                      backgroundColor: 'rgba(22,163,74,0.14)',
                      color: 'var(--sg-success)',
                    }}
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>{t('barcodesPage.scanner.matchTitle')}</span>
                  </span>
                  <span className="sg-badge sg-num text-xs">
                    {scanResult.barcode.barcode_standard}
                  </span>
                </div>

                <div>
                  <h3 className="text-xl font-extrabold">
                    {pickLocalized(scanResult.item)}
                  </h3>
                  <div
                    className="text-xs sg-num mt-1"
                    style={{ color: 'var(--sg-text-muted)' }}
                  >
                    SKU: {scanResult.item.sku} •{' '}
                    {t(`itemsPage.types.${scanResult.item.item_type}`)}
                  </div>
                </div>

                <div
                  className="text-2xl font-extrabold sg-num"
                  style={{ color: 'var(--sg-brand)' }}
                >
                  {formatDzd(
                    scanResult.item.selling_price,
                    language,
                    numberFormat,
                    currencySymbol
                  )}
                </div>

                <div
                  className="rounded-xl bg-white p-3 h-20 flex items-center justify-center overflow-hidden border"
                  style={{ borderColor: 'var(--sg-border)' }}
                  dangerouslySetInnerHTML={{ __html: scanResult.svg }}
                />

                <div className="flex flex-wrap items-center justify-between gap-3 pt-1">
                  <span
                    className="sg-badge text-xs"
                    style={{
                      backgroundColor: scanResult.barcode.is_internal_generated
                        ? 'rgba(217,119,6,0.14)'
                        : 'rgba(22,163,74,0.14)',
                      color: scanResult.barcode.is_internal_generated
                        ? 'var(--sg-warning)'
                        : 'var(--sg-success)',
                    }}
                  >
                    {scanResult.barcode.is_internal_generated
                      ? t('barcodesPage.registry.internalBadge')
                      : t('barcodesPage.registry.commercialBadge')}
                  </span>

                  <button
                    id="scanner-reprint-btn"
                    type="button"
                    onClick={() =>
                      enqueueItemForPrinting(
                        scanResult.item,
                        scanResult.barcode,
                        true
                      )
                    }
                    className="sg-btn-primary text-xs"
                  >
                    <Printer className="w-4 h-4" />
                    <span>{t('barcodesPage.scanner.reprintBtn')}</span>
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
