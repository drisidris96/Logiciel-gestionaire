import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  CheckCircle2,
  FileDown,
  LogOut,
  Minus,
  Package,
  Percent,
  Plus,
  PlusCircle,
  Printer,
  RefreshCw,
  RotateCcw,
  ScanLine,
  Search,
  ShoppingCart,
  Trash2,
  WifiOff,
  XCircle,
} from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchItems, lookupBarcodeApi } from '../lib/api';
import { formatDzd } from '../lib/format';
import { computeCartTotals, fromCents, newIdempotencyKey, toCents, type CartLine } from '../lib/pos';
import {
  cancelSaleApi,
  createSaleApi,
  downloadSalePdf,
  fetchPosBootstrap,
  fetchSales,
  flushOfflineSales,
  pendingSalesCount,
  printSale,
  returnSaleApi,
} from '../lib/posApi';
import { useBarcodeScanner } from '../lib/useBarcodeScanner';
import type { ItemRecord, NavKey, OrganizationSettings, UserProfile } from '../types';
import type { PaymentMethod, PosBootstrap, ReceiptFormat, SalePaymentPayload, SaleRecord } from '../types/pos';

interface PosPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
  onNavigate: (k: NavKey) => void;
  onLogout?: () => void;
}

const METHODS: PaymentMethod[] = ['cash', 'card', 'ccp', 'bank_transfer', 'check'];
const FORMATS: ReceiptFormat[] = ['80mm', '58mm', 'a4'];

export const PosPage: React.FC<PosPageProps> = ({ user, orgSettings, onNavigate, onLogout }) => {
  const { t, language, pickLocalized } = useI18n();
  const nf = orgSettings?.number_format || '1 234,56';
  const sym = orgSettings?.default_currency_symbol || 'دج';
  const money = useCallback((v: string) => formatDzd(v, language, nf, sym), [language, nf, sym]);
  const canCancel = user.is_superuser || user.permissions.includes('pos.cancel_sale');

  const [tab, setTab] = useState<'sell' | 'history'>('sell');
  const [boot, setBoot] = useState<PosBootstrap | null>(null);
  const [search, setSearch] = useState('');
  const [results, setResults] = useState<ItemRecord[]>([]);
  const [cart, setCart] = useState<CartLine[]>([]);
  const [orderDiscount, setOrderDiscount] = useState('0');
  const [customerId, setCustomerId] = useState('');
  const [payments, setPayments] = useState<SalePaymentPayload[]>([]);
  const [allowCredit, setAllowCredit] = useState(false);
  const [busy, setBusy] = useState(false);
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [lastSale, setLastSale] = useState<SaleRecord | null>(null);
  const [idemKey, setIdemKey] = useState(newIdempotencyKey());
  const [pending, setPending] = useState(0);
  const [history, setHistory] = useState<SaleRecord[]>([]);
  const [reasonFor, setReasonFor] = useState<{ sale: SaleRecord; kind: 'return' | 'cancel' } | null>(null);
  const [reason, setReason] = useState('');

  const refreshPending = useCallback(() => {
    void pendingSalesCount().then(setPending);
  }, []);

  useEffect(() => {
    void fetchPosBootstrap()
      .then(setBoot)
      .catch((e: Error) => setBanner({ type: 'err', text: e.message }));
    refreshPending();
  }, [refreshPending]);

  // Auto-sync queued sales when connection returns
  useEffect(() => {
    const onOnline = () => {
      void flushOfflineSales().then((r) => {
        refreshPending();
        if (r.synced) setBanner({ type: 'ok', text: `${t('pos.synced')}: ${r.synced}` });
      });
    };
    window.addEventListener('online', onOnline);
    return () => window.removeEventListener('online', onOnline);
  }, [refreshPending, t]);

  // Product search (debounced)
  useEffect(() => {
    const h = window.setTimeout(() => {
      fetchItems({ search: search.trim() || undefined, page_size: 18, is_active: true })
        .then((r) => setResults(r.items))
        .catch(() => setResults([]));
    }, 220);
    return () => window.clearTimeout(h);
  }, [search]);

  const addItem = useCallback((item: ItemRecord) => {
    setCart((c) => {
      const i = c.findIndex((l) => l.item.id === item.id);
      if (i >= 0) return c.map((l, k) => (k === i ? { ...l, quantity: l.quantity + 1 } : l));
      return [...c, { item, quantity: 1, unitPrice: item.selling_price, discount: '0' }];
    });
    setLastSale(null);
  }, []);

  const handleBarcode = useCallback(
    async (code: string) => {
      try {
        const res = await lookupBarcodeApi(code);
        addItem(res.item);
        setBanner({ type: 'ok', text: `${t('pos.added')}: ${pickLocalized(res.item)}` });
      } catch {
        setBanner({ type: 'err', text: `${t('pos.notFound')}: ${code}` });
      }
    },
    [addItem, pickLocalized, t]
  );

  useBarcodeScanner({ enabled: tab === 'sell', onScan: (c) => void handleBarcode(c) });

  const totals = useMemo(() => computeCartTotals(cart, orderDiscount), [cart, orderDiscount]);
  const paidCents = payments.reduce((s, p) => s + toCents(p.amount || '0'), 0);
  const totalCents = toCents(totals.total);
  const dueCents = Math.max(0, totalCents - paidCents);
  const changeCents = Math.max(0, paidCents - totalCents);

  const register = boot?.registers.find((r) => r.open_session_id === boot.active_session_id) || boot?.registers[0];
  const sessionId = boot?.active_session_id || null;
  const customer = boot?.customers.find((c) => c.id === customerId);

  const setQty = (id: string, q: number) =>
    setCart((c) => c.map((l) => (l.item.id === id ? { ...l, quantity: Math.max(1, q) } : l)));
  const patchLine = (id: string, p: Partial<CartLine>) =>
    setCart((c) => c.map((l) => (l.item.id === id ? { ...l, ...p } : l)));

  const resetSale = () => {
    setCart([]);
    setPayments([]);
    setOrderDiscount('0');
    setCustomerId('');
    setAllowCredit(false);
    setIdemKey(newIdempotencyKey());
  };

  const checkout = async () => {
    if (!register || cart.length === 0) return;
    setBusy(true);
    setBanner(null);
    try {
      const pay = payments.filter((p) => toCents(p.amount || '0') > 0);
      const out = await createSaleApi({
        branch_id: register.branch_id,
        cash_session_id: sessionId,
        customer_id: customerId || null,
        items: cart.map((l) => ({
          item_id: l.item.id,
          quantity: String(l.quantity),
          unit_price: l.unitPrice,
          discount_amount: l.discount || '0',
        })),
        order_discount_amount: orderDiscount || '0',
        payments: pay,
        allow_credit: allowCredit,
        idempotency_key: idemKey,
      });
      if (out.queued) {
        setBanner({ type: 'ok', text: t('pos.queuedOffline') });
        refreshPending();
        resetSale();
      } else {
        setLastSale(out.sale);
        setBanner({ type: 'ok', text: `${t('pos.saleDone')}: ${out.sale.invoice_number}` });
        resetSale();
        void fetchPosBootstrap().then(setBoot);
      }
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  };

  const loadHistory = useCallback(() => {
    fetchSales({ page_size: 30 })
      .then((r) => setHistory(r.sales))
      .catch((e: Error) => setBanner({ type: 'err', text: e.message }));
  }, []);
  useEffect(() => {
    if (tab === 'history') loadHistory();
  }, [tab, loadHistory]);

  const submitReason = async () => {
    if (!reasonFor) return;
    try {
      if (reasonFor.kind === 'return') await returnSaleApi(reasonFor.sale.id, reason);
      else await cancelSaleApi(reasonFor.sale.id, reason);
      setReasonFor(null);
      setReason('');
      loadHistory();
    } catch (e) {
      setBanner({ type: 'err', text: (e as Error).message });
    }
  };

  const receiptButtons = (sale: SaleRecord) => (
    <div className="flex flex-wrap gap-1">
      {FORMATS.map((f) => (
        <React.Fragment key={f}>
          <button
            id={`pos-print-${sale.invoice_number}-${f}`}
            className="sg-btn-secondary text-xs px-2 py-1 flex items-center gap-1"
            onClick={() => void printSale(sale, f, language).catch((e: Error) => setBanner({ type: 'err', text: e.message }))}
          >
            <Printer size={12} /> {t(`pos.fmt_${f}`)}
          </button>
          <button
            id={`pos-pdf-${sale.invoice_number}-${f}`}
            className="sg-btn-secondary text-xs px-2 py-1 flex items-center gap-1"
            onClick={() => void downloadSalePdf(sale, f, language).catch((e: Error) => setBanner({ type: 'err', text: e.message }))}
          >
            <FileDown size={12} /> {t('pos.pdf')} {f.toUpperCase()}
          </button>
        </React.Fragment>
      ))}
    </div>
  );

  return (
    <div className="space-y-4" id="pos-page">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-xl font-bold">{t('pos.title')}</h1>
          <p className="text-sm opacity-70">{t('pos.subtitle')}</p>
        </div>
        <div className="flex items-center gap-2">
          {pending > 0 && (
            <button
              id="pos-sync-btn"
              className="sg-badge flex items-center gap-1"
              onClick={() => void flushOfflineSales().then((r) => { refreshPending(); setBanner({ type: 'ok', text: `${t('pos.synced')}: ${r.synced}` }); })}
            >
              <WifiOff size={12} /> {t('pos.pendingSync')}: <span className="sg-num">{pending}</span> · {t('pos.syncNow')}
            </button>
          )}
          <span className="sg-badge flex items-center gap-1"><ScanLine size={12} /> {t('pos.scanHint')}</span>
          <button id="pos-tab-sell" className={tab === 'sell' ? 'sg-btn-primary' : 'sg-btn-secondary'} onClick={() => setTab('sell')}>{t('pos.tabSell')}</button>
          <button id="pos-tab-history" className={tab === 'history' ? 'sg-btn-primary' : 'sg-btn-secondary'} onClick={() => setTab('history')}>{t('pos.tabHistory')}</button>
        </div>
      </div>

      {/* Modern Colorful 7-Button POS Action Toolbar */}
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-7 gap-2.5" id="pos-action-toolbar">
        <button
          id="pos-toolbar-discount"
          type="button"
          onClick={() => {
            setTab('sell');
            window.setTimeout(() => document.getElementById('pos-order-discount')?.focus(), 50);
          }}
          className="flex flex-col items-center justify-center gap-1.5 py-3 px-2 rounded-2xl text-white font-bold text-xs shadow-md hover:brightness-110 active:scale-[0.98] transition cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #f59e0b 0%, #d97706 100%)' }}
        >
          <Percent className="w-5 h-5" />
          <span>{t('pos.btnDiscount')}</span>
        </button>

        <button
          id="pos-toolbar-return"
          type="button"
          onClick={() => setTab('history')}
          className="flex flex-col items-center justify-center gap-1.5 py-3 px-2 rounded-2xl text-white font-bold text-xs shadow-md hover:brightness-110 active:scale-[0.98] transition cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #7c3aed 0%, #5b21b6 100%)' }}
        >
          <RotateCcw className="w-5 h-5" />
          <span>{t('pos.btnReturn')}</span>
        </button>

        <button
          id="pos-toolbar-add-product"
          type="button"
          onClick={() => onNavigate('items')}
          className="flex flex-col items-center justify-center gap-1.5 py-3 px-2 rounded-2xl text-white font-bold text-xs shadow-md hover:brightness-110 active:scale-[0.98] transition cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #16a34a 0%, #059669 100%)' }}
        >
          <PlusCircle className="w-5 h-5" />
          <span>{t('pos.btnAddProduct')}</span>
        </button>

        <button
          id="pos-toolbar-remove-item"
          type="button"
          disabled={cart.length === 0}
          onClick={() => setCart((c) => c.slice(0, -1))}
          className="flex flex-col items-center justify-center gap-1.5 py-3 px-2 rounded-2xl text-white font-bold text-xs shadow-md hover:brightness-110 active:scale-[0.98] disabled:opacity-45 transition cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #f43f5e 0%, #be123c 100%)' }}
        >
          <Trash2 className="w-5 h-5" />
          <span>{t('pos.btnRemoveItem')}</span>
        </button>

        <button
          id="pos-toolbar-clear-all"
          type="button"
          disabled={cart.length === 0}
          onClick={resetSale}
          className="flex flex-col items-center justify-center gap-1.5 py-3 px-2 rounded-2xl text-white font-bold text-xs shadow-md hover:brightness-110 active:scale-[0.98] disabled:opacity-45 transition cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #dc2626 0%, #991b1b 100%)' }}
        >
          <XCircle className="w-5 h-5" />
          <span>{t('pos.btnClearAll')}</span>
        </button>

        <button
          id="pos-toolbar-print"
          type="button"
          onClick={() => {
            if (lastSale) {
              void printSale(lastSale, '80mm', language).catch((e: Error) => setBanner({ type: 'err', text: e.message }));
            } else {
              window.print();
            }
          }}
          className="flex flex-col items-center justify-center gap-1.5 py-3 px-2 rounded-2xl text-white font-bold text-xs shadow-md hover:brightness-110 active:scale-[0.98] transition cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #2563eb 0%, #1e40af 100%)' }}
        >
          <Printer className="w-5 h-5" />
          <span>{t('pos.btnPrintInvoice')}</span>
        </button>

        <button
          id="pos-toolbar-exit"
          type="button"
          onClick={() => onLogout?.()}
          className="flex flex-col items-center justify-center gap-1.5 py-3 px-2 rounded-2xl text-white font-bold text-xs shadow-md hover:brightness-110 active:scale-[0.98] transition cursor-pointer"
          style={{ background: 'linear-gradient(135deg, #334155 0%, #0f172a 100%)' }}
        >
          <LogOut className="w-5 h-5" />
          <span>{t('pos.btnExit')}</span>
        </button>
      </div>

      {banner && (
        <div id="pos-banner" className={`sg-card p-3 text-sm font-semibold ${banner.type === 'ok' ? 'text-emerald-700' : 'text-red-600'}`}>{banner.text}</div>
      )}

      {boot && !sessionId && tab === 'sell' && (
        <div id="pos-no-session" className="sg-card p-3 text-sm flex items-center justify-between gap-2">
          <span>{t('pos.noSession')}</span>
          <button id="pos-goto-cash" className="sg-btn-primary" onClick={() => onNavigate('cash_register')}>{t('pos.goToCash')}</button>
        </div>
      )}

      {lastSale && tab === 'sell' && (
        <div id="pos-last-sale" className="sg-card p-3 space-y-2">
          <div className="flex items-center gap-2 font-semibold text-emerald-700">
            <CheckCircle2 size={16} /> {t('pos.saleDone')} — <span className="sg-num">{lastSale.invoice_number}</span> — {money(lastSale.total_amount)}
          </div>
          {Number(lastSale.change_due) > 0 && <div className="text-sm">{t('pos.change')}: {money(lastSale.change_due)}</div>}
          {receiptButtons(lastSale)}
          <button id="pos-new-sale" className="sg-btn-primary" onClick={() => setLastSale(null)}>{t('pos.newSale')}</button>
        </div>
      )}

      {tab === 'sell' && (
        <div className="grid gap-4 lg:grid-cols-[1fr_430px]">
          <div className="sg-card p-4 space-y-3.5">
            <div className="relative">
              <Search size={16} className="pointer-events-none absolute top-1/2 -translate-y-1/2 start-3 opacity-50" />
              <input
                id="pos-search"
                className="sg-input w-full !ps-10"
                placeholder={t('pos.searchPlaceholder')}
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && search.trim()) {
                    e.preventDefault();
                    void handleBarcode(search.trim()).then(() => setSearch(''));
                  }
                }}
              />
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 2xl:grid-cols-3 gap-3">
              {results.map((it) => (
                <button
                  key={it.id}
                  id={`pos-item-${it.sku}`}
                  onClick={() => addItem(it)}
                  className="sg-card sg-card-interactive p-3.5 text-start hover:ring-2 hover:ring-blue-600 transition flex flex-col justify-between gap-2 cursor-pointer"
                >
                  <div className="flex items-start gap-2.5">
                    <div
                      className="w-9 h-9 rounded-xl flex items-center justify-center text-white shrink-0 shadow-sm"
                      style={{ background: 'linear-gradient(135deg, #2563eb 0%, #1e40af 100%)' }}
                    >
                      <Package className="w-4.5 h-4.5" />
                    </div>
                    <div className="min-w-0">
                      <div className="text-sm font-bold line-clamp-2 leading-snug">{pickLocalized(it)}</div>
                      <div className="text-[11px] opacity-60 sg-num mt-0.5" dir="ltr">{it.sku}</div>
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-1.5 text-sm pt-1.5 border-t" style={{ borderColor: 'var(--sg-border)' }}>
                    <span className="sg-num font-extrabold whitespace-nowrap" style={{ color: '#2563eb' }}>{money(it.selling_price)}</span>
                    <span
                      className="sg-badge text-[11px] whitespace-nowrap"
                      style={{ backgroundColor: 'var(--sg-brand-soft)', color: '#1e40af' }}
                    >
                      {it.track_inventory && it.item_type === 'physical' ? `${t('pos.stockPrefix')}: ${Number(it.stock_on_hand)}` : t('pos.service')}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>

          <div className="sg-card overflow-hidden flex flex-col" id="pos-cart">
            <div
              className="px-4 py-3 flex items-center justify-between text-white"
              style={{ background: 'linear-gradient(135deg, #2563eb 0%, #1e40af 100%)' }}
            >
              <h2 className="font-extrabold flex items-center gap-2 text-sm">
                <ShoppingCart className="w-4.5 h-4.5" />
                <span>{t('pos.cart')}</span>
                <span className="px-2 py-0.5 rounded-full text-xs bg-white/20 sg-num">{cart.length}</span>
              </h2>
              {cart.length > 0 && (
                <button id="pos-clear" className="text-xs font-bold underline text-blue-100 hover:text-white cursor-pointer" onClick={resetSale}>{t('pos.clear')}</button>
              )}
            </div>

            <div className="p-3.5 space-y-3">
            {cart.length === 0 ? (
              <p className="text-sm opacity-60 py-6 text-center">{t('pos.emptyCart')}</p>
            ) : (
              <div className="space-y-2 max-h-[340px] overflow-y-auto pe-1">
                {cart.map((l) => (
                  <div key={l.item.id} className="border rounded-xl p-2.5 text-sm space-y-1.5" style={{ borderColor: 'var(--sg-border)', backgroundColor: 'var(--sg-surface-muted)' }}>
                    <div className="flex justify-between gap-2">
                      <span className="font-bold">{pickLocalized(l.item)}</span>
                      <button id={`pos-remove-${l.item.sku}`} aria-label={t('pos.remove')} className="text-red-500 hover:text-red-700 cursor-pointer" onClick={() => setCart((c) => c.filter((x) => x.item.id !== l.item.id))}><Trash2 size={15} /></button>
                    </div>
                    <div className="flex items-center gap-2 flex-wrap">
                      <button id={`pos-dec-${l.item.sku}`} className="sg-btn-secondary !min-h-8 !px-2 !py-0.5" onClick={() => setQty(l.item.id, l.quantity - 1)}><Minus size={12} /></button>
                      <input id={`pos-qty-${l.item.sku}`} type="number" min={1} className="sg-input !min-h-8 !w-16 text-center font-bold" value={l.quantity} onChange={(e) => setQty(l.item.id, Number(e.target.value) || 1)} />
                      <button id={`pos-inc-${l.item.sku}`} className="sg-btn-secondary !min-h-8 !px-2 !py-0.5" onClick={() => setQty(l.item.id, l.quantity + 1)}><Plus size={12} /></button>
                      <label className="inline-flex items-center gap-1 text-xs opacity-80 whitespace-nowrap">{t('pos.price')}
                        <input id={`pos-price-${l.item.sku}`} className="sg-input !min-h-8 !w-24 text-end" inputMode="decimal" value={l.unitPrice} onChange={(e) => patchLine(l.item.id, { unitPrice: e.target.value })} />
                      </label>
                      <label className="inline-flex items-center gap-1 text-xs opacity-80 whitespace-nowrap">{t('pos.lineDiscount')}
                        <input id={`pos-disc-${l.item.sku}`} className="sg-input !min-h-8 !w-20 text-end" inputMode="decimal" value={l.discount} onChange={(e) => patchLine(l.item.id, { discount: e.target.value })} />
                      </label>
                    </div>
                    <div className="text-end sg-num font-extrabold" style={{ color: '#1e40af' }}>{money(fromCents(Math.round(l.quantity * toCents(l.unitPrice)) - toCents(l.discount || '0')))}</div>
                  </div>
                ))}
              </div>
            )}

            <div className="space-y-1.5 text-sm border-t pt-2.5" style={{ borderColor: 'var(--sg-border)' }}>
              <Row label={t('pos.subtotal')} value={money(totals.subtotal)} />
              <label className="flex items-center justify-between gap-2">
                <span className="whitespace-nowrap">{t('pos.orderDiscount')}</span>
                <input id="pos-order-discount" className="sg-input !w-28 text-end" inputMode="decimal" value={orderDiscount} onChange={(e) => setOrderDiscount(e.target.value)} />
              </label>
              <Row label={t('pos.discount')} value={money(totals.discount)} />
              <Row label={t('pos.tax')} value={money(totals.tax)} />
              <div
                className="flex justify-between items-center text-lg font-black px-4 py-3 rounded-xl text-white shadow-md mt-2"
                style={{ background: 'linear-gradient(135deg, #2563eb 0%, #1e40af 100%)' }}
                id="pos-total"
              >
                <span>{t('pos.total')}</span>
                <span className="sg-num whitespace-nowrap">{money(totals.total)}</span>
              </div>
            </div>

            <label className="block text-sm">{t('pos.customer')}
              <select id="pos-customer" className="sg-input w-full mt-1" value={customerId} onChange={(e) => setCustomerId(e.target.value)}>
                <option value="">{t('pos.walkIn')}</option>
                {boot?.customers.map((c) => (
                  <option key={c.id} value={c.id}>{c.full_name} — {t('pos.balance')}: {c.current_balance}</option>
                ))}
              </select>
              {customer && <span className="text-xs opacity-70">{t('pos.balance')}: {money(customer.current_balance)}</span>}
            </label>

            <div className="space-y-2">
              <div className="flex items-center justify-between gap-1">
                <span className="text-sm font-semibold">{t('pos.payments')}</span>
                <div className="flex gap-1">
                  <button id="pos-pay-full" className="sg-btn-secondary text-xs px-2 py-1" disabled={cart.length === 0} onClick={() => setPayments([{ payment_method: 'cash', amount: totals.total }])}>{t('pos.payExact')}</button>
                  <button id="pos-add-payment" className="sg-btn-secondary text-xs px-2 py-1" onClick={() => setPayments((p) => [...p, { payment_method: p.length ? 'ccp' : 'cash', amount: p.length ? fromCents(dueCents) : totals.total }])}>{t('pos.addPayment')}</button>
                </div>
              </div>
              {payments.map((p, i) => (
                <div key={i} className="flex items-center gap-1.5">
                  <select id={`pos-pay-method-${i}`} className="sg-input !w-auto flex-1" value={p.payment_method} onChange={(e) => setPayments((ps) => ps.map((x, k) => (k === i ? { ...x, payment_method: e.target.value as PaymentMethod } : x)))}>
                    {(boot?.payment_methods || METHODS).map((m) => <option key={m} value={m}>{t(`pos.method_${m}`)}</option>)}
                  </select>
                  <input id={`pos-pay-amount-${i}`} className="sg-input !w-28 text-end" inputMode="decimal" value={p.amount} onChange={(e) => setPayments((ps) => ps.map((x, k) => (k === i ? { ...x, amount: e.target.value } : x)))} />
                  <button aria-label={t('pos.remove')} onClick={() => setPayments((ps) => ps.filter((_, k) => k !== i))}><Trash2 size={14} /></button>
                </div>
              ))}
              <Row label={t('pos.paid')} value={money(fromCents(paidCents))} />
              <div id="pos-due"><Row label={t('pos.due')} value={money(fromCents(dueCents))} /></div>
              {changeCents > 0 && <div id="pos-change"><Row label={t('pos.change')} value={money(fromCents(changeCents))} /></div>}
              <label className="flex items-center gap-2 text-xs">
                <input id="pos-allow-credit" type="checkbox" checked={allowCredit} onChange={(e) => setAllowCredit(e.target.checked)} />
                {t('pos.allowCredit')}
              </label>
            </div>

            <button id="pos-checkout" className="sg-btn-primary w-full py-3 text-base" disabled={busy || cart.length === 0 || !register} onClick={() => void checkout()}>
              {busy ? t('pos.loading') : `${t('pos.checkout')} — ${money(totals.total)}`}
            </button>
            </div>
          </div>
        </div>
      )}

      {tab === 'history' && (
        <div className="sg-card p-3 space-y-2" id="pos-history">
          <button id="pos-history-refresh" className="sg-btn-secondary text-xs flex items-center gap-1" onClick={loadHistory}><RefreshCw size={12} /> {t('cashPage.reload')}</button>
          {history.length === 0 && <p className="text-sm opacity-60">{t('pos.noSales')}</p>}
          {history.map((s) => (
            <div key={s.id} className="border rounded-lg p-2 text-sm space-y-1" style={{ borderColor: 'var(--sg-border, #e5e7eb)' }}>
              <div className="flex flex-wrap justify-between gap-2">
                <span className="sg-num font-semibold" dir="ltr">{s.invoice_number}</span>
                <span className="sg-badge">{t(`pos.status_${s.status}`)}</span>
                <span className="sg-num">{money(s.total_amount)}</span>
                <span className="opacity-70">{s.cashier_name}</span>
              </div>
              <div className="flex flex-wrap gap-2 items-center">
                {receiptButtons(s)}
                {s.status !== 'returned' && s.status !== 'cancelled' && (
                  <button id={`pos-return-${s.invoice_number}`} className="sg-btn-secondary text-xs px-2 py-1" onClick={() => setReasonFor({ sale: s, kind: 'return' })}>{t('pos.return')}</button>
                )}
                {canCancel && s.status !== 'cancelled' && s.status !== 'returned' && (
                  <button id={`pos-cancel-${s.invoice_number}`} className="sg-btn-secondary text-xs px-2 py-1 text-red-600" onClick={() => setReasonFor({ sale: s, kind: 'cancel' })}>{t('pos.cancel')}</button>
                )}
              </div>
            </div>
          ))}
          {reasonFor && (
            <div id="pos-reason-box" className="border rounded-lg p-3 space-y-2">
              <div className="font-semibold">{t(`pos.${reasonFor.kind}`)} — <span className="sg-num">{reasonFor.sale.invoice_number}</span></div>
              <input id="pos-reason-input" className="sg-input w-full" placeholder={t('pos.reason')} value={reason} onChange={(e) => setReason(e.target.value)} />
              <div className="flex gap-2">
                <button id="pos-reason-confirm" className="sg-btn-primary" disabled={reason.trim().length < 3} onClick={() => void submitReason()}>{t('pos.confirm')}</button>
                <button id="pos-reason-close" className="sg-btn-secondary" onClick={() => setReasonFor(null)}>{t('pos.close')}</button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};

const Row: React.FC<{ label: string; value: string }> = ({ label, value }) => (
  <div className="flex justify-between"><span>{label}</span><span className="sg-num">{value}</span></div>
);
