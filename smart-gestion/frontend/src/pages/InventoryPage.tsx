import React, { useCallback, useEffect, useState } from 'react';
import { ArrowLeftRight, ClipboardCheck, FileDown, Plus, Search, Warehouse, X } from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchBranches, fetchItems } from '../lib/api';
import { formatAlgiersDate, formatDzd } from '../lib/format';
import {
  commitPhysicalCountApi,
  createWarehouseApi,
  downloadInventoryValuationPdf,
  executeStockOperationApi,
  fetchInventoryOverview,
  fetchStockMovements,
  fetchWarehouses,
  transferStockApi,
} from '../lib/supplyChainApi';
import type { BranchDetail, ItemRecord, OrganizationSettings, UserProfile } from '../types';
import type {
  InventoryLevelRecord,
  InventorySummary,
  StockMovementRecord,
  StockOperationType,
  WarehouseRecord,
} from '../types/supplyChain';

interface InventoryPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

type InvTab = 'stock' | 'warehouses' | 'count' | 'ledger';

const OP_TYPES: StockOperationType[] = ['entry', 'exit', 'adjustment', 'damaged', 'expired'];
const MV_TYPES = [
  'entry',
  'purchase',
  'sale',
  'return',
  'transfer_in',
  'transfer_out',
  'adjustment',
  'damaged',
  'expired',
];

function fmtQty(v: string | number): string {
  const n = Number(v);
  return Number.isFinite(n) ? String(Math.round(n * 10000) / 10000) : String(v);
}

export const InventoryPage: React.FC<InventoryPageProps> = ({ user, orgSettings }) => {
  const { t, language, pickLocalized } = useI18n();
  const canAdjust = user.is_superuser || user.permissions.includes('inventory.adjust');
  const nf = orgSettings?.number_format || '1 234,56';
  const df = orgSettings?.date_format || 'DD/MM/YYYY';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = useCallback((v: string) => formatDzd(v, language, nf, sym), [language, nf, sym]);

  const [tab, setTab] = useState<InvTab>('stock');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  const [warehouses, setWarehouses] = useState<WarehouseRecord[]>([]);
  const [branches, setBranches] = useState<BranchDetail[]>([]);
  const [physicalItems, setPhysicalItems] = useState<ItemRecord[]>([]);

  // Stock & valuation state
  const [whFilter, setWhFilter] = useState('');
  const [search, setSearch] = useState('');
  const [lowOnly, setLowOnly] = useState(false);
  const [levels, setLevels] = useState<InventoryLevelRecord[]>([]);
  const [summary, setSummary] = useState<InventorySummary | null>(null);

  // Stock operation modal
  const [showOpModal, setShowOpModal] = useState(false);
  const [opWhId, setOpWhId] = useState('');
  const [opItemId, setOpItemId] = useState('');
  const [opType, setOpType] = useState<StockOperationType>('entry');
  const [opQty, setOpQty] = useState('1');
  const [opCost, setOpCost] = useState('');
  const [opExpiry, setOpExpiry] = useState('');
  const [opNotes, setOpNotes] = useState('');
  const [busy, setBusy] = useState(false);

  // New warehouse & transfer state
  const [newWhBranchId, setNewWhBranchId] = useState('');
  const [newWhCode, setNewWhCode] = useState('');
  const [newWhAr, setNewWhAr] = useState('');
  const [newWhFr, setNewWhFr] = useState('');
  const [newWhEn, setNewWhEn] = useState('');
  const [newWhDefault, setNewWhDefault] = useState(false);

  const [srcWhId, setSrcWhId] = useState('');
  const [dstWhId, setDstWhId] = useState('');
  const [trItemId, setTrItemId] = useState('');
  const [trQty, setTrQty] = useState('1');
  const [trNotes, setTrNotes] = useState('');

  // Physical count state
  const [countWhId, setCountWhId] = useState('');
  const [countRows, setCountRows] = useState<InventoryLevelRecord[]>([]);
  const [countedMap, setCountedMap] = useState<Record<string, string>>({});
  const [countNotes, setCountNotes] = useState('');

  // Ledger state
  const [ledgerWhId, setLedgerWhId] = useState('');
  const [ledgerType, setLedgerType] = useState('');
  const [ledgerSearch, setLedgerSearch] = useState('');
  const [movements, setMovements] = useState<StockMovementRecord[]>([]);

  const loadRefs = useCallback(async () => {
    try {
      const [whs, itms] = await Promise.all([
        fetchWarehouses(true),
        fetchItems({ page_size: 100, is_active: true }),
      ]);
      setWarehouses(whs);
      const tracked = itms.items.filter((i) => i.track_inventory && i.item_type === 'physical');
      setPhysicalItems(tracked);
      if (whs[0]) {
        setOpWhId((prev) => prev || whs[0].id);
        setSrcWhId((prev) => prev || whs[0].id);
        setCountWhId((prev) => prev || whs[0].id);
      }
      if (whs[1]) {
        setDstWhId((prev) => prev || whs[1].id);
      }
      if (tracked[0]) {
        setOpItemId((prev) => prev || tracked[0].id);
        setTrItemId((prev) => prev || tracked[0].id);
      }
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
    void fetchBranches()
      .then((brs) => {
        setBranches(brs);
        if (brs[0]) setNewWhBranchId((prev) => prev || brs[0].id);
      })
      .catch(() => {});
  }, []);

  const loadStock = useCallback(async () => {
    try {
      const res = await fetchInventoryOverview({
        warehouse_id: whFilter || undefined,
        search: search.trim() || undefined,
        low_stock_only: lowOnly,
      });
      setLevels(res.levels);
      setSummary(res.summary);
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  }, [lowOnly, search, whFilter]);

  const loadCountSheet = useCallback(async (wid: string) => {
    if (!wid) return;
    try {
      const res = await fetchInventoryOverview({ warehouse_id: wid });
      setCountRows(res.levels);
      const init: Record<string, string> = {};
      for (const lv of res.levels) {
        init[lv.item_id] = fmtQty(lv.quantity_on_hand);
      }
      setCountedMap(init);
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  }, []);

  const loadLedger = useCallback(async () => {
    try {
      const res = await fetchStockMovements({
        warehouse_id: ledgerWhId || undefined,
        movement_type: ledgerType || undefined,
        search: ledgerSearch.trim() || undefined,
        page_size: 40,
      });
      setMovements(res.movements);
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  }, [ledgerSearch, ledgerType, ledgerWhId]);

  useEffect(() => {
    void loadRefs();
  }, [loadRefs]);

  useEffect(() => {
    void loadStock();
  }, [loadStock]);

  useEffect(() => {
    if (tab === 'count' && countWhId) {
      void loadCountSheet(countWhId);
    }
  }, [countWhId, loadCountSheet, tab]);

  useEffect(() => {
    if (tab === 'ledger') {
      void loadLedger();
    }
  }, [loadLedger, tab]);

  const submitOperation = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!opWhId || !opItemId) return;
    setBusy(true);
    setBanner(null);
    try {
      await executeStockOperationApi({
        warehouse_id: opWhId,
        item_id: opItemId,
        operation_type: opType,
        quantity: opQty,
        unit_cost: opCost ? opCost : null,
        expiry_date: opExpiry || null,
        notes: opNotes,
      });
      setShowOpModal(false);
      setOpNotes('');
      setOpExpiry('');
      setBanner({ type: 'ok', text: t('inventoryPage.opSuccess') });
      await Promise.all([loadStock(), loadRefs()]);
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const submitWarehouse = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newWhBranchId) return;
    setBusy(true);
    setBanner(null);
    try {
      const created = await createWarehouseApi({
        branch_id: newWhBranchId,
        code: newWhCode || null,
        name_ar: newWhAr,
        name_fr: newWhFr || newWhAr,
        name_en: newWhEn || newWhAr,
        is_default: newWhDefault,
        is_active: true,
      });
      setNewWhCode('');
      setNewWhAr('');
      setNewWhFr('');
      setNewWhEn('');
      setNewWhDefault(false);
      setDstWhId(created.id);
      setBanner({ type: 'ok', text: t('inventoryPage.whCreated') });
      await loadRefs();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const submitTransfer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!srcWhId || !dstWhId || !trItemId) return;
    setBusy(true);
    setBanner(null);
    try {
      await transferStockApi({
        source_warehouse_id: srcWhId,
        target_warehouse_id: dstWhId,
        item_id: trItemId,
        quantity: trQty,
        notes: trNotes || null,
      });
      setTrNotes('');
      setBanner({ type: 'ok', text: t('inventoryPage.transferOk') });
      await Promise.all([loadRefs(), loadStock()]);
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const submitPhysicalCount = async () => {
    if (!countWhId || countRows.length === 0) return;
    setBusy(true);
    setBanner(null);
    try {
      const res = await commitPhysicalCountApi({
        warehouse_id: countWhId,
        notes: countNotes || null,
        lines: countRows.map((r) => ({
          item_id: r.item_id,
          counted_quantity: countedMap[r.item_id] ?? fmtQty(r.quantity_on_hand),
        })),
      });
      setBanner({
        type: 'ok',
        text: `${t('inventoryPage.countDone')} (${res.adjusted_items_count})`,
      });
      setCountNotes('');
      await Promise.all([loadCountSheet(countWhId), loadStock(), loadRefs()]);
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const whDisplay = (w: { warehouse_name_ar?: string; warehouse_name_fr?: string; warehouse_name_en?: string }) =>
    language === 'ar'
      ? w.warehouse_name_ar
      : language === 'fr'
        ? w.warehouse_name_fr
        : w.warehouse_name_en;

  return (
    <div className="space-y-4" id="inventory-page">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <Warehouse size={20} /> {t('inventoryPage.title')}
          </h1>
          <p className="text-sm opacity-70">{t('inventoryPage.subtitle')}</p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button
            id="inv-tab-stock"
            className={tab === 'stock' ? 'sg-btn-primary text-xs' : 'sg-btn-secondary text-xs'}
            onClick={() => setTab('stock')}
          >
            {t('inventoryPage.tabStock')}
          </button>
          <button
            id="inv-tab-warehouses"
            className={tab === 'warehouses' ? 'sg-btn-primary text-xs' : 'sg-btn-secondary text-xs'}
            onClick={() => setTab('warehouses')}
          >
            {t('inventoryPage.tabWarehouses')}
          </button>
          <button
            id="inv-tab-count"
            className={tab === 'count' ? 'sg-btn-primary text-xs' : 'sg-btn-secondary text-xs'}
            onClick={() => setTab('count')}
          >
            {t('inventoryPage.tabCount')}
          </button>
          <button
            id="inv-tab-ledger"
            className={tab === 'ledger' ? 'sg-btn-primary text-xs' : 'sg-btn-secondary text-xs'}
            onClick={() => setTab('ledger')}
          >
            {t('inventoryPage.tabLedger')}
          </button>
        </div>
      </div>

      {banner && (
        <div
          id="inventory-banner"
          className={`sg-card p-3 text-sm ${banner.type === 'ok' ? 'text-emerald-700' : 'text-red-600'}`}
        >
          {banner.text}
        </div>
      )}

      {summary && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Kpi label={t('inventoryPage.warehousesCount')} value={String(summary.warehouse_count)} />
          <Kpi label={t('inventoryPage.lowStockAlerts')} value={String(summary.low_stock_count)} />
          <Kpi label={t('inventoryPage.costValuation')} value={money(summary.total_cost_valuation)} highlight />
          <Kpi label={t('inventoryPage.retailValuation')} value={money(summary.total_retail_valuation)} />
        </div>
      )}

      {tab === 'stock' && (
        <div className="sg-card p-3 space-y-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <select
              id="inv-wh-filter"
              className="sg-input !w-auto min-w-[180px]"
              value={whFilter}
              onChange={(e) => setWhFilter(e.target.value)}
            >
              <option value="">{t('inventoryPage.allWarehouses')}</option>
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>{pickLocalized(w)} ({w.code})</option>
              ))}
            </select>
            <div className="relative flex-1 min-w-[200px]">
              <Search size={16} className="pointer-events-none absolute top-1/2 -translate-y-1/2 start-3 opacity-50" />
              <input
                id="inv-search"
                className="sg-input w-full !ps-10"
                placeholder={t('inventoryPage.searchPlaceholder')}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
            </div>
            <label className="inline-flex items-center gap-1.5 text-xs whitespace-nowrap">
              <input
                id="inv-low-only"
                type="checkbox"
                checked={lowOnly}
                onChange={(e) => setLowOnly(e.target.checked)}
              />
              {t('inventoryPage.lowStockOnly')}
            </label>
            {canAdjust && (
              <button
                id="inv-new-op-btn"
                className="sg-btn-primary text-xs"
                onClick={() => setShowOpModal(true)}
              >
                <Plus size={14} /> {t('inventoryPage.newOperation')}
              </button>
            )}
            <button
              id="inv-pdf-btn"
              className="sg-btn-secondary text-xs"
              onClick={() =>
                void downloadInventoryValuationPdf({
                  warehouse_id: whFilter || undefined,
                  low_stock_only: lowOnly,
                  language,
                }).catch((e: Error) => setBanner({ type: 'err', text: e.message }))
              }
            >
              <FileDown size={14} /> {t('inventoryPage.exportPdf')}
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b text-xs opacity-70" style={{ borderColor: 'var(--sg-border)' }}>
                  <th className="text-start py-2 px-2">{t('inventoryPage.item')}</th>
                  <th className="text-start py-2 px-2">{t('inventoryPage.warehouse')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.onHand')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.avgCost')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.costVal')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.minLevel')}</th>
                </tr>
              </thead>
              <tbody>
                {levels.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-6 text-center opacity-60">{t('inventoryPage.noRows')}</td>
                  </tr>
                ) : (
                  levels.map((lv) => (
                    <tr
                      key={`${lv.warehouse_id}-${lv.item_id}`}
                      className="border-b hover:bg-black/[0.02]"
                      style={{ borderColor: 'var(--sg-border)' }}
                    >
                      <td className="py-2 px-2">
                        <div className="font-semibold">{pickLocalized(lv)}</div>
                        <div className="text-xs opacity-60 sg-num" dir="ltr">{lv.sku}</div>
                      </td>
                      <td className="py-2 px-2 text-xs">
                        <div>{whDisplay(lv)}</div>
                        <div className="opacity-60 sg-num" dir="ltr">{lv.warehouse_code}</div>
                      </td>
                      <td className="py-2 px-2 text-end sg-num font-bold whitespace-nowrap">
                        {fmtQty(lv.quantity_on_hand)} {lv.unit_code || ''}
                      </td>
                      <td className="py-2 px-2 text-end sg-num whitespace-nowrap">{money(lv.average_cost)}</td>
                      <td className="py-2 px-2 text-end sg-num font-semibold whitespace-nowrap">{money(lv.cost_valuation)}</td>
                      <td className="py-2 px-2 text-end whitespace-nowrap">
                        <span className={`sg-badge text-[11px] ${lv.is_low_stock ? 'text-amber-700' : ''}`}>
                          {lv.is_low_stock ? t('inventoryPage.lowBadge') : t('inventoryPage.okBadge')} · {fmtQty(lv.min_stock_level)}
                        </span>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'warehouses' && (
        <div className="grid gap-4 lg:grid-cols-2">
          <div className="sg-card p-3 space-y-3">
            <h2 className="font-semibold">{t('inventoryPage.warehousesCount')}</h2>
            <div className="space-y-2">
              {warehouses.map((w) => (
                <div
                  key={w.id}
                  className="border rounded-lg p-2.5 text-sm flex flex-wrap items-center justify-between gap-2"
                  style={{ borderColor: 'var(--sg-border)' }}
                >
                  <div>
                    <div className="font-semibold">{pickLocalized(w)}</div>
                    <div className="text-xs opacity-65">
                      <span className="sg-num" dir="ltr">{w.code}</span> ·{' '}
                      {language === 'ar' ? w.branch_name_ar : language === 'fr' ? w.branch_name_fr : w.branch_name_en}
                    </div>
                  </div>
                  <div className="text-end">
                    <div className="sg-num font-bold whitespace-nowrap">{money(w.total_cost_value)}</div>
                    <div className="text-xs opacity-70">{w.distinct_items_count} SKUs</div>
                  </div>
                </div>
              ))}
            </div>

            {canAdjust && (
              <form id="inv-wh-create-form" onSubmit={(e) => void submitWarehouse(e)} className="border-t pt-3 space-y-2" style={{ borderColor: 'var(--sg-border)' }}>
                <h3 className="font-semibold text-sm">{t('inventoryPage.addWarehouse')}</h3>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <select
                    id="inv-new-wh-branch"
                    className="sg-input"
                    value={newWhBranchId}
                    onChange={(e) => setNewWhBranchId(e.target.value)}
                  >
                    {branches.map((b) => (
                      <option key={b.id} value={b.id}>{pickLocalized(b)}</option>
                    ))}
                  </select>
                  <input
                    id="inv-new-wh-code"
                    className="sg-input"
                    placeholder={t('inventoryPage.code')}
                    value={newWhCode}
                    onChange={(e) => setNewWhCode(e.target.value)}
                  />
                  <input
                    id="inv-new-wh-ar"
                    required
                    className="sg-input"
                    placeholder={`${t('inventoryPage.nameAr')} *`}
                    value={newWhAr}
                    onChange={(e) => setNewWhAr(e.target.value)}
                  />
                  <input
                    id="inv-new-wh-fr"
                    className="sg-input"
                    placeholder={t('inventoryPage.nameFr')}
                    value={newWhFr}
                    onChange={(e) => setNewWhFr(e.target.value)}
                  />
                </div>
                <input
                  id="inv-new-wh-en"
                  className="sg-input"
                  placeholder={t('inventoryPage.nameEn')}
                  value={newWhEn}
                  onChange={(e) => setNewWhEn(e.target.value)}
                />
                <div className="flex items-center justify-between">
                  <label className="inline-flex items-center gap-1.5 text-xs">
                    <input
                      type="checkbox"
                      checked={newWhDefault}
                      onChange={(e) => setNewWhDefault(e.target.checked)}
                    />
                    {t('inventoryPage.isDefault')}
                  </label>
                  <button id="inv-new-wh-submit" type="submit" disabled={busy} className="sg-btn-primary text-xs">
                    <Plus size={14} /> {t('inventoryPage.addWarehouse')}
                  </button>
                </div>
              </form>
            )}
          </div>

          {canAdjust && (
            <form id="inv-transfer-form" onSubmit={(e) => void submitTransfer(e)} className="sg-card p-3 space-y-3">
              <h2 className="font-semibold flex items-center gap-1.5">
                <ArrowLeftRight size={16} /> {t('inventoryPage.transferTitle')}
              </h2>
              <label className="block text-sm">
                {t('inventoryPage.sourceWh')}
                <select id="inv-tr-source" className="sg-input mt-1" value={srcWhId} onChange={(e) => setSrcWhId(e.target.value)}>
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>{pickLocalized(w)} ({w.code})</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm">
                {t('inventoryPage.targetWh')}
                <select id="inv-tr-target" className="sg-input mt-1" value={dstWhId} onChange={(e) => setDstWhId(e.target.value)}>
                  {warehouses.map((w) => (
                    <option key={w.id} value={w.id}>{pickLocalized(w)} ({w.code})</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm">
                {t('inventoryPage.item')}
                <select id="inv-tr-item" className="sg-input mt-1" value={trItemId} onChange={(e) => setTrItemId(e.target.value)}>
                  {physicalItems.map((it) => (
                    <option key={it.id} value={it.id}>{pickLocalized(it)} [{it.sku}]</option>
                  ))}
                </select>
              </label>
              <label className="block text-sm">
                {t('inventoryPage.qty')}
                <input
                  id="inv-tr-qty"
                  required
                  inputMode="decimal"
                  className="sg-input mt-1 text-end"
                  value={trQty}
                  onChange={(e) => setTrQty(e.target.value)}
                />
              </label>
              <label className="block text-sm">
                {t('inventoryPage.notes')}
                <input
                  id="inv-tr-notes"
                  className="sg-input mt-1"
                  value={trNotes}
                  onChange={(e) => setTrNotes(e.target.value)}
                />
              </label>
              <button
                id="inv-transfer-submit"
                type="submit"
                disabled={busy || !srcWhId || !dstWhId || srcWhId === dstWhId}
                className="sg-btn-primary w-full"
              >
                <ArrowLeftRight size={15} /> {t('inventoryPage.transferBtn')}
              </button>
            </form>
          )}
        </div>
      )}

      {tab === 'count' && (
        <div className="sg-card p-3 space-y-3" id="inv-physical-count">
          <div className="flex flex-wrap items-end justify-between gap-2.5">
            <label className="text-sm">
              {t('inventoryPage.countSelectWh')}
              <select
                id="inv-count-wh"
                className="sg-input !w-auto min-w-[220px] block mt-1"
                value={countWhId}
                onChange={(e) => setCountWhId(e.target.value)}
              >
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>{pickLocalized(w)} ({w.code})</option>
                ))}
              </select>
            </label>
            <input
              id="inv-count-notes"
              className="sg-input flex-1 min-w-[200px]"
              placeholder={t('inventoryPage.notes')}
              value={countNotes}
              onChange={(e) => setCountNotes(e.target.value)}
            />
            {canAdjust && (
              <button
                id="inv-count-commit"
                disabled={busy || countRows.length === 0}
                className="sg-btn-primary whitespace-nowrap"
                onClick={() => void submitPhysicalCount()}
              >
                <ClipboardCheck size={16} /> {t('inventoryPage.commitCount')}
              </button>
            )}
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-sm border-collapse">
              <thead>
                <tr className="border-b text-xs opacity-70" style={{ borderColor: 'var(--sg-border)' }}>
                  <th className="text-start py-2 px-2">{t('inventoryPage.item')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.systemQty')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.countedQty')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.variance')}</th>
                </tr>
              </thead>
              <tbody>
                {countRows.map((r) => {
                  const sys = Number(r.quantity_on_hand);
                  const cnt = Number(countedMap[r.item_id] ?? sys);
                  const diff = Math.round((cnt - sys) * 10000) / 10000;
                  return (
                    <tr key={r.item_id} className="border-b" style={{ borderColor: 'var(--sg-border)' }}>
                      <td className="py-2 px-2">
                        <div className="font-semibold">{pickLocalized(r)}</div>
                        <div className="text-xs opacity-60 sg-num" dir="ltr">{r.sku}</div>
                      </td>
                      <td className="py-2 px-2 text-end sg-num">{fmtQty(sys)}</td>
                      <td className="py-2 px-2 text-end">
                        <input
                          id={`inv-count-qty-${r.sku}`}
                          inputMode="decimal"
                          disabled={!canAdjust}
                          className="sg-input !w-24 text-end inline-block"
                          value={countedMap[r.item_id] ?? fmtQty(sys)}
                          onChange={(e) =>
                            setCountedMap((m) => ({ ...m, [r.item_id]: e.target.value }))
                          }
                        />
                      </td>
                      <td
                        className={`py-2 px-2 text-end sg-num font-bold ${
                          diff > 0 ? 'text-emerald-700' : diff < 0 ? 'text-red-600' : 'opacity-60'
                        }`}
                      >
                        {diff > 0 ? `+${diff}` : String(diff)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {tab === 'ledger' && (
        <div className="sg-card p-3 space-y-3" id="inv-ledger">
          <div className="flex flex-wrap items-center gap-2.5">
            <select
              id="inv-ledger-wh"
              className="sg-input !w-auto min-w-[180px]"
              value={ledgerWhId}
              onChange={(e) => setLedgerWhId(e.target.value)}
            >
              <option value="">{t('inventoryPage.allWarehouses')}</option>
              {warehouses.map((w) => (
                <option key={w.id} value={w.id}>{pickLocalized(w)} ({w.code})</option>
              ))}
            </select>
            <select
              id="inv-ledger-type"
              className="sg-input !w-auto min-w-[160px]"
              value={ledgerType}
              onChange={(e) => setLedgerType(e.target.value)}
            >
              <option value="">{t('inventoryPage.allMovements')}</option>
              {MV_TYPES.map((mt) => (
                <option key={mt} value={mt}>{t(`inventoryPage.mv_${mt}`)}</option>
              ))}
            </select>
            <input
              id="inv-ledger-search"
              className="sg-input flex-1 min-w-[180px]"
              placeholder={t('inventoryPage.searchPlaceholder')}
              value={ledgerSearch}
              onChange={(e) => setLedgerSearch(e.target.value)}
            />
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr className="border-b opacity-70" style={{ borderColor: 'var(--sg-border)' }}>
                  <th className="text-start py-2 px-2">{t('inventoryPage.time')}</th>
                  <th className="text-start py-2 px-2">{t('inventoryPage.item')}</th>
                  <th className="text-start py-2 px-2">{t('inventoryPage.warehouse')}</th>
                  <th className="text-start py-2 px-2">{t('inventoryPage.mvType')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.delta')}</th>
                  <th className="text-end py-2 px-2">{t('inventoryPage.balanceAfter')}</th>
                </tr>
              </thead>
              <tbody>
                {movements.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-6 text-center opacity-60">{t('inventoryPage.noRows')}</td>
                  </tr>
                ) : (
                  movements.map((mv) => {
                    const d = Number(mv.quantity_delta);
                    return (
                      <tr key={mv.id} className="border-b" style={{ borderColor: 'var(--sg-border)' }}>
                        <td className="py-1.5 px-2 sg-num whitespace-nowrap">{formatAlgiersDate(mv.created_at, df)}</td>
                        <td className="py-1.5 px-2">
                          <div className="font-semibold">
                            {language === 'ar' ? mv.item_name_ar : language === 'fr' ? mv.item_name_fr : mv.item_name_en}
                          </div>
                          <div className="opacity-65">{mv.notes || mv.sku}</div>
                        </td>
                        <td className="py-1.5 px-2 sg-num" dir="ltr">{mv.warehouse_code}</td>
                        <td className="py-1.5 px-2 whitespace-nowrap">
                          <span className="sg-badge">{t(`inventoryPage.mv_${mv.movement_type}`)}</span>
                        </td>
                        <td className={`py-1.5 px-2 text-end sg-num font-bold ${d >= 0 ? 'text-emerald-700' : 'text-red-600'}`}>
                          {d > 0 ? `+${fmtQty(d)}` : fmtQty(d)}
                        </td>
                        <td className="py-1.5 px-2 text-end sg-num font-semibold">{fmtQty(mv.balance_after)}</td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showOpModal && (
        <div className="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4">
          <form
            id="inv-op-modal"
            onSubmit={(e) => void submitOperation(e)}
            className="sg-card w-full max-w-md p-4 space-y-3"
          >
            <div className="flex items-center justify-between">
              <h2 className="font-bold">{t('inventoryPage.newOperation')}</h2>
              <button type="button" onClick={() => setShowOpModal(false)}><X size={18} /></button>
            </div>
            <label className="block text-sm">
              {t('inventoryPage.opType')}
              <select
                id="inv-op-type"
                className="sg-input mt-1"
                value={opType}
                onChange={(e) => setOpType(e.target.value as StockOperationType)}
              >
                {OP_TYPES.map((ot) => (
                  <option key={ot} value={ot}>{t(`inventoryPage.op_${ot}`)}</option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              {t('inventoryPage.warehouse')}
              <select id="inv-op-wh" className="sg-input mt-1" value={opWhId} onChange={(e) => setOpWhId(e.target.value)}>
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>{pickLocalized(w)} ({w.code})</option>
                ))}
              </select>
            </label>
            <label className="block text-sm">
              {t('inventoryPage.item')}
              <select id="inv-op-item" className="sg-input mt-1" value={opItemId} onChange={(e) => setOpItemId(e.target.value)}>
                {physicalItems.map((it) => (
                  <option key={it.id} value={it.id}>{pickLocalized(it)} [{it.sku}]</option>
                ))}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="block text-sm">
                {t('inventoryPage.qty')} *
                <input
                  id="inv-op-qty"
                  required
                  inputMode="decimal"
                  className="sg-input mt-1 text-end"
                  value={opQty}
                  onChange={(e) => setOpQty(e.target.value)}
                />
              </label>
              <label className="block text-sm">
                {t('inventoryPage.unitCost')}
                <input
                  id="inv-op-cost"
                  inputMode="decimal"
                  className="sg-input mt-1 text-end"
                  value={opCost}
                  onChange={(e) => setOpCost(e.target.value)}
                />
              </label>
            </div>
            <label className="block text-sm">
              {t('inventoryPage.expiryDate')}
              <input
                id="inv-op-expiry"
                type="date"
                className="sg-input mt-1"
                value={opExpiry}
                onChange={(e) => setOpExpiry(e.target.value)}
              />
            </label>
            <label className="block text-sm">
              {t('inventoryPage.notes')} *
              <input
                id="inv-op-notes"
                required
                minLength={2}
                className="sg-input mt-1"
                value={opNotes}
                onChange={(e) => setOpNotes(e.target.value)}
              />
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" className="sg-btn-secondary" onClick={() => setShowOpModal(false)}>
                {t('suppliersPage.cancel')}
              </button>
              <button id="inv-op-submit" type="submit" disabled={busy} className="sg-btn-primary">
                {t('inventoryPage.submitOp')}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
};

const Kpi: React.FC<{ label: string; value: string; highlight?: boolean }> = ({ label, value, highlight }) => (
  <div className="sg-card p-3">
    <div className="text-xs opacity-65">{label}</div>
    <div className={`sg-num text-base font-bold mt-0.5 whitespace-nowrap ${highlight ? 'text-teal-700' : ''}`}>
      {value}
    </div>
  </div>
);
