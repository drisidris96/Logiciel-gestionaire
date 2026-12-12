import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { CheckCircle2, FileDown, Plus, RotateCcw, ShoppingBag, Trash2, Wallet, X } from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchItems } from '../lib/api';
import { formatAlgiersDate, formatDzd } from '../lib/format';
import { fromCents } from '../lib/pos';
import {
  addPurchasePaymentApi,
  createPurchaseApi,
  downloadPurchasePdf,
  fetchPurchases,
  fetchPurchasesBootstrap,
  receivePurchaseOrderApi,
  returnPurchaseApi,
} from '../lib/supplyChainApi';
import {
  computePurchaseLineCents,
  computePurchaseTotals,
  type PurchaseDraftLine,
} from '../lib/supplyChainMath';
import type { ItemRecord, OrganizationSettings, UserProfile } from '../types';
import type { PaymentMethod } from '../types/pos';
import type {
  PurchaseMode,
  PurchaseRecord,
  PurchasesBootstrap,
  PurchasesSummary,
} from '../types/supplyChain';

interface PurchasesPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
}

const METHODS: PaymentMethod[] = ['cash', 'bank_transfer', 'ccp', 'card', 'check'];
const STATUSES = ['ordered', 'received', 'partially_paid', 'paid', 'returned'];

export const PurchasesPage: React.FC<PurchasesPageProps> = ({ orgSettings }) => {
  const { t, language, pickLocalized } = useI18n();
  const nf = orgSettings?.number_format || '1 234,56';
  const df = orgSettings?.date_format || 'DD/MM/YYYY';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = useCallback((v: string) => formatDzd(v, language, nf, sym), [language, nf, sym]);

  const [tab, setTab] = useState<'new' | 'history'>('new');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [boot, setBoot] = useState<PurchasesBootstrap | null>(null);
  const [catalog, setCatalog] = useState<ItemRecord[]>([]);
  const [purchases, setPurchases] = useState<PurchaseRecord[]>([]);
  const [summary, setSummary] = useState<PurchasesSummary | null>(null);

  // Builder state
  const [mode, setMode] = useState<PurchaseMode>('receipt');
  const [supplierId, setSupplierId] = useState('');
  const [warehouseId, setWarehouseId] = useState('');
  const [selectedItemId, setSelectedItemId] = useState('');
  const [lines, setLines] = useState<PurchaseDraftLine[]>([]);
  const [paidNow, setPaidNow] = useState('0');
  const [payMethod, setPayMethod] = useState<PaymentMethod>('bank_transfer');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  // History filters & modals
  const [histSearch, setHistSearch] = useState('');
  const [histStatus, setHistStatus] = useState('');
  const [receiveTarget, setReceiveTarget] = useState<PurchaseRecord | null>(null);
  const [payTarget, setPayTarget] = useState<PurchaseRecord | null>(null);
  const [returnTarget, setReturnTarget] = useState<PurchaseRecord | null>(null);
  const [modalAmount, setModalAmount] = useState('0');
  const [modalMethod, setModalMethod] = useState<PaymentMethod>('bank_transfer');
  const [modalNote, setModalNote] = useState('');

  const loadBootstrapAndHistory = useCallback(async () => {
    try {
      const [b, itms, pRes] = await Promise.all([
        fetchPurchasesBootstrap(),
        fetchItems({ page_size: 100, is_active: true }),
        fetchPurchases({
          search: histSearch.trim() || undefined,
          status: histStatus || undefined,
          page_size: 30,
        }),
      ]);
      setBoot(b);
      setCatalog(itms.items);
      setPurchases(pRes.purchases);
      setSummary(pRes.summary);
      if (b.suppliers[0]) setSupplierId((prev) => prev || b.suppliers[0].id);
      if (b.warehouses[0]) setWarehouseId((prev) => prev || b.warehouses[0].id);
      if (itms.items[0]) setSelectedItemId((prev) => prev || itms.items[0].id);
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  }, [histSearch, histStatus]);

  useEffect(() => {
    void loadBootstrapAndHistory();
  }, [loadBootstrapAndHistory]);

  const addDraftItem = (itm: ItemRecord) => {
    setLines((prev) => {
      const idx = prev.findIndex((x) => x.item_id === itm.id);
      if (idx >= 0) {
        return prev.map((x, k) => (k === idx ? { ...x, quantity: x.quantity + 1 } : x));
      }
      return [
        ...prev,
        {
          item_id: itm.id,
          sku: itm.sku,
          name: pickLocalized(itm),
          track_inventory: itm.track_inventory && itm.item_type === 'physical',
          quantity: 1,
          unitCost: itm.purchase_price || '0.00',
          taxRate: itm.tax_rate || '0',
        },
      ];
    });
  };

  const totals = useMemo(() => computePurchaseTotals(lines, paidNow), [lines, paidNow]);

  const submitPurchase = async () => {
    const wh = boot?.warehouses.find((w) => w.id === warehouseId);
    if (!wh || !supplierId || lines.length === 0) return;
    setBusy(true);
    setBanner(null);
    try {
      const created = await createPurchaseApi({
        branch_id: wh.branch_id,
        warehouse_id: wh.id,
        supplier_id: supplierId,
        mode,
        items: lines.map((ln) => ({
          item_id: ln.item_id,
          quantity: String(ln.quantity),
          unit_cost: ln.unitCost || '0',
          tax_rate: ln.taxRate || '0',
        })),
        paid_amount: mode === 'receipt' ? paidNow || '0' : '0',
        payment_method: payMethod,
        cash_session_id: payMethod === 'cash' ? boot?.active_session_id || null : null,
        reference_note: note || null,
      });
      setLines([]);
      setPaidNow('0');
      setNote('');
      setBanner({ type: 'ok', text: `${t('purchasesPage.createdOk')}: ${created.reference_number}` });
      setTab('history');
      await loadBootstrapAndHistory();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const handleReceivePo = async () => {
    if (!receiveTarget) return;
    setBusy(true);
    try {
      await receivePurchaseOrderApi(receiveTarget.id, {
        warehouse_id: receiveTarget.warehouse_id,
        paid_amount: modalAmount || '0',
        payment_method: modalMethod,
        cash_session_id: modalMethod === 'cash' ? boot?.active_session_id || null : null,
        reference_note: modalNote || null,
      });
      setReceiveTarget(null);
      await loadBootstrapAndHistory();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const handleAddPayment = async () => {
    if (!payTarget) return;
    setBusy(true);
    try {
      await addPurchasePaymentApi(payTarget.id, {
        amount: modalAmount,
        payment_method: modalMethod,
        cash_session_id: modalMethod === 'cash' ? boot?.active_session_id || null : null,
        reference_note: modalNote || null,
      });
      setPayTarget(null);
      await loadBootstrapAndHistory();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const handleReturnPurchase = async () => {
    if (!returnTarget) return;
    setBusy(true);
    try {
      await returnPurchaseApi(returnTarget.id, {
        reason: modalNote,
        refund_method: modalMethod,
        cash_session_id: modalMethod === 'cash' ? boot?.active_session_id || null : null,
      });
      setReturnTarget(null);
      await loadBootstrapAndHistory();
    } catch (err) {
      setBanner({ type: 'err', text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4" id="purchases-page">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold flex items-center gap-2">
            <ShoppingBag size={20} /> {t('purchasesPage.title')}
          </h1>
          <p className="text-sm opacity-70">{t('purchasesPage.subtitle')}</p>
        </div>
        <div className="flex gap-1.5">
          <button
            id="pur-tab-new"
            className={tab === 'new' ? 'sg-btn-primary text-xs' : 'sg-btn-secondary text-xs'}
            onClick={() => setTab('new')}
          >
            {t('purchasesPage.tabNew')}
          </button>
          <button
            id="pur-tab-history"
            className={tab === 'history' ? 'sg-btn-primary text-xs' : 'sg-btn-secondary text-xs'}
            onClick={() => setTab('history')}
          >
            {t('purchasesPage.tabHistory')}
          </button>
        </div>
      </div>

      {banner && (
        <div
          id="purchases-banner"
          className={`sg-card p-3 text-sm ${banner.type === 'ok' ? 'text-emerald-700' : 'text-red-600'}`}
        >
          {banner.text}
        </div>
      )}

      {summary && (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <Kpi label={t('purchasesPage.totalCount')} value={String(summary.total_purchases_count)} />
          <Kpi label={t('purchasesPage.pendingOrders')} value={String(summary.pending_orders_count)} />
          <Kpi label={t('purchasesPage.receivedTotal')} value={money(summary.received_total_amount)} />
          <Kpi label={t('purchasesPage.totalDue')} value={money(summary.total_due_amount)} highlight />
        </div>
      )}

      {tab === 'new' && (
        <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_320px]">
          <div className="sg-card p-3 space-y-3 min-w-0">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-2.5">
              <label className="text-sm min-w-0">
                {t('purchasesPage.mode')}
                <select
                  id="pur-mode"
                  className="sg-input mt-1 max-w-full"
                  value={mode}
                  onChange={(e) => setMode(e.target.value as PurchaseMode)}
                >
                  <option value="receipt">{t('purchasesPage.modeReceipt')}</option>
                  <option value="order">{t('purchasesPage.modeOrder')}</option>
                </select>
              </label>
              <label className="text-sm min-w-0">
                {t('purchasesPage.supplier')}
                <select
                  id="pur-supplier"
                  className="sg-input mt-1 max-w-full"
                  value={supplierId}
                  onChange={(e) => setSupplierId(e.target.value)}
                >
                  {boot?.suppliers.map((s) => (
                    <option key={s.id} value={s.id}>{s.company_name} ({s.code})</option>
                  ))}
                </select>
              </label>
              <label className="text-sm min-w-0">
                {t('purchasesPage.warehouse')}
                <select
                  id="pur-warehouse"
                  className="sg-input mt-1 max-w-full"
                  value={warehouseId}
                  onChange={(e) => setWarehouseId(e.target.value)}
                >
                  {boot?.warehouses.map((w) => (
                    <option key={w.id} value={w.id}>{pickLocalized(w)} ({w.code})</option>
                  ))}
                </select>
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-2 border-t pt-3" style={{ borderColor: 'var(--sg-border)' }}>
              <select
                id="pur-item-select"
                className="sg-input !w-auto flex-1 min-w-0 max-w-full"
                value={selectedItemId}
                onChange={(e) => setSelectedItemId(e.target.value)}
              >
                {catalog.map((it) => (
                  <option key={it.id} value={it.id}>
                    {pickLocalized(it)} [{it.sku}] — {money(it.purchase_price)}
                  </option>
                ))}
              </select>
              <button
                id="pur-add-line-btn"
                type="button"
                className="sg-btn-primary text-xs whitespace-nowrap"
                onClick={() => {
                  const found = catalog.find((x) => x.id === selectedItemId);
                  if (found) addDraftItem(found);
                }}
              >
                <Plus size={14} /> {t('purchasesPage.addItem')}
              </button>
            </div>

            {lines.length === 0 ? (
              <p className="text-sm opacity-60 py-6 text-center">{t('purchasesPage.emptyLines')}</p>
            ) : (
              <div className="space-y-2">
                {lines.map((ln) => {
                  const c = computePurchaseLineCents(ln);
                  return (
                    <div
                      key={ln.item_id}
                      className="border rounded-lg p-2.5 text-sm flex flex-wrap items-center justify-between gap-2"
                      style={{ borderColor: 'var(--sg-border)' }}
                    >
                      <div className="min-w-[160px]">
                        <div className="font-semibold">{ln.name}</div>
                        <div className="text-xs opacity-60 sg-num" dir="ltr">{ln.sku}</div>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <label className="inline-flex items-center gap-1 text-xs">
                          {t('purchasesPage.qty')}
                          <input
                            id={`pur-qty-${ln.sku}`}
                            type="number"
                            min={1}
                            className="sg-input !w-20 text-center"
                            value={ln.quantity}
                            onChange={(e) =>
                              setLines((ls) =>
                                ls.map((x) =>
                                  x.item_id === ln.item_id
                                    ? { ...x, quantity: Math.max(1, Number(e.target.value) || 1) }
                                    : x
                                )
                              )
                            }
                          />
                        </label>
                        <label className="inline-flex items-center gap-1 text-xs">
                          {t('purchasesPage.unitCost')}
                          <input
                            id={`pur-cost-${ln.sku}`}
                            inputMode="decimal"
                            className="sg-input !w-28 text-end"
                            value={ln.unitCost}
                            onChange={(e) =>
                              setLines((ls) =>
                                ls.map((x) =>
                                  x.item_id === ln.item_id ? { ...x, unitCost: e.target.value } : x
                                )
                              )
                            }
                          />
                        </label>
                        <label className="inline-flex items-center gap-1 text-xs">
                          {t('purchasesPage.taxRate')}
                          <input
                            id={`pur-tax-${ln.sku}`}
                            inputMode="decimal"
                            className="sg-input !w-16 text-end"
                            value={ln.taxRate}
                            onChange={(e) =>
                              setLines((ls) =>
                                ls.map((x) =>
                                  x.item_id === ln.item_id ? { ...x, taxRate: e.target.value } : x
                                )
                              )
                            }
                          />
                        </label>
                        <span className="sg-num font-bold whitespace-nowrap">
                          {money(fromCents(c.totalCents))}
                        </span>
                        <button
                          type="button"
                          onClick={() => setLines((ls) => ls.filter((x) => x.item_id !== ln.item_id))}
                        >
                          <Trash2 size={14} />
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          <div className="sg-card p-3 space-y-3">
            <div className="space-y-1.5 text-sm">
              <div className="flex justify-between">
                <span>{t('purchasesPage.subtotal')}</span>
                <span className="sg-num">{money(totals.subtotal)}</span>
              </div>
              <div className="flex justify-between">
                <span>{t('purchasesPage.tax')}</span>
                <span className="sg-num">{money(totals.tax)}</span>
              </div>
              <div className="flex justify-between text-lg font-bold" id="pur-grand-total">
                <span>{t('purchasesPage.total')}</span>
                <span className="sg-num whitespace-nowrap">{money(totals.total)}</span>
              </div>
            </div>

            {mode === 'receipt' && (
              <div className="space-y-2 border-t pt-2.5 text-sm" style={{ borderColor: 'var(--sg-border)' }}>
                <div className="flex items-center justify-between">
                  <span>{t('purchasesPage.paidNow')}</span>
                  <button
                    id="pur-pay-full"
                    type="button"
                    className="sg-btn-secondary text-xs px-2 py-0.5"
                    onClick={() => setPaidNow(totals.total)}
                  >
                    {t('purchasesPage.payFull')}
                  </button>
                </div>
                <input
                  id="pur-paid-now"
                  inputMode="decimal"
                  className="sg-input text-end"
                  value={paidNow}
                  onChange={(e) => setPaidNow(e.target.value)}
                />
                <label className="block">
                  {t('purchasesPage.method')}
                  <select
                    id="pur-method"
                    className="sg-input mt-1"
                    value={payMethod}
                    onChange={(e) => setPayMethod(e.target.value as PaymentMethod)}
                  >
                    {METHODS.map((m) => (
                      <option key={m} value={m}>{t(`pos.method_${m}`)}</option>
                    ))}
                  </select>
                </label>
                <div className="flex justify-between font-semibold" id="pur-due-after">
                  <span>{t('purchasesPage.dueAfter')}</span>
                  <span className="sg-num whitespace-nowrap">{money(totals.due)}</span>
                </div>
              </div>
            )}

            <label className="block text-sm">
              {t('purchasesPage.note')}
              <input
                id="pur-note"
                className="sg-input mt-1"
                value={note}
                onChange={(e) => setNote(e.target.value)}
              />
            </label>

            <button
              id="pur-submit-btn"
              disabled={busy || lines.length === 0 || !supplierId || !warehouseId}
              className="sg-btn-primary w-full py-2.5"
              onClick={() => void submitPurchase()}
            >
              <CheckCircle2 size={16} />{' '}
              {mode === 'receipt' ? t('purchasesPage.submitReceipt') : t('purchasesPage.submitOrder')}
            </button>
          </div>
        </div>
      )}

      {tab === 'history' && (
        <div className="sg-card p-3 space-y-3" id="pur-history">
          <div className="flex flex-wrap items-center gap-2.5">
            <input
              id="pur-history-search"
              className="sg-input flex-1 min-w-[200px]"
              placeholder={t('purchasesPage.searchHistory')}
              value={histSearch}
              onChange={(e) => setHistSearch(e.target.value)}
            />
            <select
              id="pur-status-filter"
              className="sg-input !w-auto min-w-[170px]"
              value={histStatus}
              onChange={(e) => setHistStatus(e.target.value)}
            >
              <option value="">{t('purchasesPage.allStatuses')}</option>
              {STATUSES.map((st) => (
                <option key={st} value={st}>{t(`purchasesPage.status_${st}`)}</option>
              ))}
            </select>
          </div>

          <div className="space-y-2">
            {purchases.length === 0 ? (
              <p className="py-6 text-center text-sm opacity-60">{t('purchasesPage.noPurchases')}</p>
            ) : (
              purchases.map((p) => (
                <div
                  key={p.id}
                  className="border rounded-lg p-3 text-sm space-y-2"
                  style={{ borderColor: 'var(--sg-border)' }}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="sg-num font-bold" dir="ltr">{p.reference_number}</span>
                      <span className="mx-2">·</span>
                      <span className="font-semibold">{p.supplier_name}</span>
                      <span className="text-xs opacity-65 ms-2">
                        ({formatAlgiersDate(p.purchased_at, df)} · {p.warehouse_code || '—'})
                      </span>
                    </div>
                    <span className="sg-badge">{t(`purchasesPage.status_${p.status}`)}</span>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex flex-wrap gap-3">
                      <span>{t('purchasesPage.total')}: <strong className="sg-num">{money(p.total_amount)}</strong></span>
                      <span>{t('suppliersPage.paid')}: <strong className="sg-num">{money(p.paid_amount)}</strong></span>
                      <span>{t('purchasesPage.dueAfter')}: <strong className="sg-num">{money(p.due_amount)}</strong></span>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {(p.status === 'ordered' || p.status === 'draft') && (
                        <button
                          id={`pur-receive-${p.reference_number}`}
                          className="sg-btn-primary text-xs px-2.5 py-1"
                          onClick={() => {
                            setReceiveTarget(p);
                            setModalAmount('0');
                            setModalNote('');
                          }}
                        >
                          <CheckCircle2 size={12} /> {t('purchasesPage.receiveBtn')}
                        </button>
                      )}
                      {(p.status === 'received' || p.status === 'partially_paid') && (
                        <button
                          id={`pur-pay-${p.reference_number}`}
                          className="sg-btn-secondary text-xs px-2.5 py-1"
                          onClick={() => {
                            setPayTarget(p);
                            setModalAmount(p.due_amount);
                            setModalNote('');
                          }}
                        >
                          <Wallet size={12} /> {t('purchasesPage.payBtn')}
                        </button>
                      )}
                      {(p.status === 'received' || p.status === 'partially_paid' || p.status === 'paid') && (
                        <button
                          id={`pur-return-${p.reference_number}`}
                          className="sg-btn-secondary text-xs px-2.5 py-1 text-red-600"
                          onClick={() => {
                            setReturnTarget(p);
                            setModalNote('');
                          }}
                        >
                          <RotateCcw size={12} /> {t('purchasesPage.returnBtn')}
                        </button>
                      )}
                      <button
                        id={`pur-pdf-${p.reference_number}`}
                        className="sg-btn-secondary text-xs px-2.5 py-1"
                        onClick={() =>
                          void downloadPurchasePdf(p.reference_number, p.id, language).catch(
                            (e: Error) => setBanner({ type: 'err', text: e.message })
                          )
                        }
                      >
                        <FileDown size={12} /> {t('purchasesPage.pdfBtn')}
                      </button>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}

      {(receiveTarget || payTarget || returnTarget) && (
        <div className="fixed inset-0 z-50 bg-black/45 flex items-center justify-center p-4">
          <div id="purchase-action-modal" className="sg-card w-full max-w-md p-4 space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-bold">
                {receiveTarget
                  ? `${t('purchasesPage.receiveBtn')} — ${receiveTarget.reference_number}`
                  : payTarget
                    ? `${t('purchasesPage.payBtn')} — ${payTarget.reference_number}`
                    : `${t('purchasesPage.returnBtn')} — ${returnTarget?.reference_number}`}
              </h2>
              <button
                onClick={() => {
                  setReceiveTarget(null);
                  setPayTarget(null);
                  setReturnTarget(null);
                }}
              >
                <X size={18} />
              </button>
            </div>

            {(receiveTarget || payTarget) && (
              <>
                <label className="block text-sm">
                  {t('suppliersPage.amount')}
                  <input
                    id="pur-modal-amount"
                    inputMode="decimal"
                    className="sg-input mt-1 text-end"
                    value={modalAmount}
                    onChange={(e) => setModalAmount(e.target.value)}
                  />
                </label>
                <label className="block text-sm">
                  {t('purchasesPage.method')}
                  <select
                    id="pur-modal-method"
                    className="sg-input mt-1"
                    value={modalMethod}
                    onChange={(e) => setModalMethod(e.target.value as PaymentMethod)}
                  >
                    {METHODS.map((m) => (
                      <option key={m} value={m}>{t(`pos.method_${m}`)}</option>
                    ))}
                  </select>
                </label>
              </>
            )}

            <label className="block text-sm">
              {returnTarget ? `${t('purchasesPage.reason')} *` : t('purchasesPage.note')}
              <input
                id="pur-modal-note"
                className="sg-input mt-1"
                value={modalNote}
                onChange={(e) => setModalNote(e.target.value)}
              />
            </label>

            <div className="flex justify-end gap-2 pt-2">
              <button
                className="sg-btn-secondary"
                onClick={() => {
                  setReceiveTarget(null);
                  setPayTarget(null);
                  setReturnTarget(null);
                }}
              >
                {t('suppliersPage.cancel')}
              </button>
              <button
                id="pur-modal-confirm"
                disabled={busy || (Boolean(returnTarget) && modalNote.trim().length < 2)}
                className="sg-btn-primary"
                onClick={() => {
                  if (receiveTarget) void handleReceivePo();
                  else if (payTarget) void handleAddPayment();
                  else void handleReturnPurchase();
                }}
              >
                {t('purchasesPage.confirm')}
              </button>
            </div>
          </div>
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
