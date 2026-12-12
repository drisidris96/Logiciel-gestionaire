import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Archive,
  Barcode,
  Boxes,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Edit3,
  FolderTree,
  Image as ImageIcon,
  Layers,
  Package,
  Plus,
  RotateCcw,
  Ruler,
  Save,
  Search,
  Sliders,
  Sparkles,
  Wrench,
  X,
} from 'lucide-react';
import { useI18n } from '../i18n';
import {
  createCategoryApi,
  createItemApi,
  createItemCustomFieldApi,
  createUnitApi,
  fetchBusinessActivities,
  fetchCategories,
  fetchItemCustomFields,
  fetchItems,
  fetchSuppliersLookup,
  fetchUnits,
  toggleItemCustomFieldApi,
  toggleItemStatusApi,
  updateCategoryApi,
  updateItemApi,
  updateUnitApi,
} from '../lib/api';
import { formatDzd } from '../lib/format';
import { useBarcodeScanner } from '../lib/useBarcodeScanner';
import type {
  BarcodeStandard,
  BusinessActivityRecord,
  CatalogSummaryStats,
  CategoryRecord,
  CustomFieldDefinition,
  ItemRecord,
  ItemType,
  OrganizationSettings,
  SupplierLookup,
  UnitRecord,
  UserProfile,
} from '../types';

interface ItemsPageProps {
  user: UserProfile;
  orgSettings: OrganizationSettings | null;
  onOpenBarcodesForItem?: (itemId: string) => void;
}

type CatalogTab = 'catalog' | 'categories' | 'units' | 'customFields';

const ITEM_TYPES: ItemType[] = ['physical', 'service', 'non_stock', 'package', 'custom'];

export const ItemsPage: React.FC<ItemsPageProps> = ({
  user,
  orgSettings,
  onOpenBarcodesForItem,
}) => {
  const { language, dir, t, pickLocalized } = useI18n();

  const canManageItems =
    user.is_superuser || user.permissions.includes('items.manage');
  const canManageBarcodes =
    user.is_superuser || user.permissions.includes('barcodes.manage');

  const numberFormat = orgSettings?.number_format || '1 234,56';
  const currencySymbol = orgSettings?.default_currency_symbol || 'دج';

  const [activeTab, setActiveTab] = useState<CatalogTab>('catalog');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  // Reference datasets
  const [categories, setCategories] = useState<CategoryRecord[]>([]);
  const [units, setUnits] = useState<UnitRecord[]>([]);
  const [suppliers, setSuppliers] = useState<SupplierLookup[]>([]);
  const [activities, setActivities] = useState<BusinessActivityRecord[]>([]);
  const [customFields, setCustomFields] = useState<CustomFieldDefinition[]>([]);

  // Catalog table & filter state
  const [items, setItems] = useState<ItemRecord[]>([]);
  const [summary, setSummary] = useState<CatalogSummaryStats>({
    total_items: 0,
    active_items: 0,
    physical_count: 0,
    service_count: 0,
    low_stock_count: 0,
    without_barcode_count: 0,
  });
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(false);

  const [search, setSearch] = useState('');
  const [filterType, setFilterType] = useState<ItemType | ''>('');
  const [filterCategoryId, setFilterCategoryId] = useState('');
  const [filterActivityId, setFilterActivityId] = useState('');
  const [filterStatus, setFilterStatus] = useState<'all' | 'active' | 'inactive'>('all');
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [missingBarcodeOnly, setMissingBarcodeOnly] = useState(false);
  const [sortBy, setSortBy] = useState('updated_at');

  // Item Modal state
  const [itemModalOpen, setItemModalOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<ItemRecord | null>(null);
  const [savingItem, setSavingItem] = useState(false);

  const [formType, setFormType] = useState<ItemType>('physical');
  const [formSku, setFormSku] = useState('');
  const [formNameAr, setFormNameAr] = useState('');
  const [formNameFr, setFormNameFr] = useState('');
  const [formNameEn, setFormNameEn] = useState('');
  const [formDescription, setFormDescription] = useState('');
  const [formCategoryId, setFormCategoryId] = useState('');
  const [formUnitId, setFormUnitId] = useState('');
  const [formSupplierId, setFormSupplierId] = useState('');
  const [formActivityId, setFormActivityId] = useState('');
  const [formPurchasePrice, setFormPurchasePrice] = useState('0.00');
  const [formSellingPrice, setFormSellingPrice] = useState('0.00');
  const [formWholesalePrice, setFormWholesalePrice] = useState('0.00');
  const [formTaxRate, setFormTaxRate] = useState('19.00');
  const [formTrackInventory, setFormTrackInventory] = useState(true);
  const [formMinStock, setFormMinStock] = useState('0');
  const [formImageUrl, setFormImageUrl] = useState<string | null>(null);
  const [formIsActive, setFormIsActive] = useState(true);
  const [formAutoBarcode, setFormAutoBarcode] = useState(true);
  const [formInitialBarcode, setFormInitialBarcode] = useState('');
  const [formBarcodeStd, setFormBarcodeStd] = useState<BarcodeStandard>('EAN13');
  const [formCustomAttrs, setFormCustomAttrs] = useState<Record<string, unknown>>({});

  // Category Modal state
  const [catModalOpen, setCatModalOpen] = useState(false);
  const [editingCat, setEditingCat] = useState<CategoryRecord | null>(null);
  const [catParentId, setCatParentId] = useState('');
  const [catNameAr, setCatNameAr] = useState('');
  const [catNameFr, setCatNameFr] = useState('');
  const [catNameEn, setCatNameEn] = useState('');
  const [catIsActive, setCatIsActive] = useState(true);

  // Unit Modal state
  const [unitModalOpen, setUnitModalOpen] = useState(false);
  const [editingUnit, setEditingUnit] = useState<UnitRecord | null>(null);
  const [unitCode, setUnitCode] = useState('');
  const [unitNameAr, setUnitNameAr] = useState('');
  const [unitNameFr, setUnitNameFr] = useState('');
  const [unitNameEn, setUnitNameEn] = useState('');
  const [unitAllowDecimals, setUnitAllowDecimals] = useState(false);

  // Custom Field creation form state
  const [cfKey, setCfKey] = useState('');
  const [cfLabelAr, setCfLabelAr] = useState('');
  const [cfLabelFr, setCfLabelFr] = useState('');
  const [cfLabelEn, setCfLabelEn] = useState('');
  const [cfType, setCfType] = useState<'text' | 'number' | 'select' | 'date' | 'boolean'>('text');
  const [cfOptions, setCfOptions] = useState('');
  const [cfActivityId, setCfActivityId] = useState('');
  const [cfRequired, setCfRequired] = useState(false);

  const loadMetadata = useCallback(async () => {
    try {
      const [catList, unitList, supList, actList, cfList] = await Promise.all([
        fetchCategories(),
        fetchUnits(),
        fetchSuppliersLookup(),
        fetchBusinessActivities(),
        fetchItemCustomFields(),
      ]);
      setCategories(catList);
      setUnits(unitList);
      setSuppliers(supList);
      setActivities(actList);
      setCustomFields(cfList);
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  }, []);

  const loadItems = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetchItems({
        search: search.trim() || undefined,
        category_id: filterCategoryId || undefined,
        item_type: filterType || undefined,
        business_activity_id: filterActivityId || undefined,
        is_active:
          filterStatus === 'all' ? null : filterStatus === 'active',
        low_stock_only: lowStockOnly,
        missing_barcode_only: missingBarcodeOnly,
        sort_by: sortBy,
        sort_dir: sortBy === 'name' || sortBy === 'sku' ? 'asc' : 'desc',
        page,
        page_size: 20,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
      setSummary(res.summary);
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    } finally {
      setLoading(false);
    }
  }, [
    search,
    filterCategoryId,
    filterType,
    filterActivityId,
    filterStatus,
    lowStockOnly,
    missingBarcodeOnly,
    sortBy,
    page,
  ]);

  useEffect(() => {
    loadMetadata();
  }, [loadMetadata]);

  useEffect(() => {
    loadItems();
  }, [loadItems]);

  // USB / Bluetooth HID scanner shortcut when browsing catalog
  useBarcodeScanner({
    enabled: activeTab === 'catalog' && !itemModalOpen && !catModalOpen && !unitModalOpen,
    onScan: (scannedCode) => {
      setSearch(scannedCode);
      setPage(1);
    },
  });

  const isNonStockType = formType === 'service' || formType === 'non_stock';

  const applicableCustomFields = useMemo(
    () =>
      customFields.filter(
        (cf) =>
          cf.is_active &&
          (!cf.business_activity_id ||
            !formActivityId ||
            cf.business_activity_id === formActivityId)
      ),
    [customFields, formActivityId]
  );

  const estimatedMargin = useMemo(() => {
    const buy = Number.parseFloat(formPurchasePrice || '0');
    const sell = Number.parseFloat(formSellingPrice || '0');
    if (Number.isNaN(buy) || Number.isNaN(sell)) return '0.00';
    return (sell - buy).toFixed(2);
  }, [formPurchasePrice, formSellingPrice]);

  const openCreateItemModal = () => {
    setEditingItem(null);
    setFormType('physical');
    setFormSku('');
    setFormNameAr('');
    setFormNameFr('');
    setFormNameEn('');
    setFormDescription('');
    setFormCategoryId(categories[0]?.id || '');
    setFormUnitId(units[0]?.id || '');
    setFormSupplierId('');
    setFormActivityId(activities[0]?.id || '');
    setFormPurchasePrice('0.00');
    setFormSellingPrice('0.00');
    setFormWholesalePrice('0.00');
    setFormTaxRate('19.00');
    setFormTrackInventory(true);
    setFormMinStock('5');
    setFormImageUrl(null);
    setFormIsActive(true);
    setFormAutoBarcode(true);
    setFormInitialBarcode('');
    setFormBarcodeStd('EAN13');
    setFormCustomAttrs({});
    setItemModalOpen(true);
  };

  const openEditItemModal = (itm: ItemRecord) => {
    setEditingItem(itm);
    setFormType(itm.item_type);
    setFormSku(itm.sku);
    setFormNameAr(itm.name_ar);
    setFormNameFr(itm.name_fr);
    setFormNameEn(itm.name_en);
    setFormDescription(itm.description || '');
    setFormCategoryId(itm.category_id || '');
    setFormUnitId(itm.unit_id || '');
    setFormSupplierId(itm.default_supplier_id || '');
    setFormActivityId(itm.business_activity_id || '');
    setFormPurchasePrice(itm.purchase_price);
    setFormSellingPrice(itm.selling_price);
    setFormWholesalePrice(itm.wholesale_price);
    setFormTaxRate(itm.tax_rate);
    setFormTrackInventory(itm.track_inventory);
    setFormMinStock(String(Number.parseFloat(itm.min_stock_level || '0')));
    setFormImageUrl(itm.image_url);
    setFormIsActive(itm.is_active);
    setFormCustomAttrs(itm.custom_attributes_json ? { ...itm.custom_attributes_json } : {});
    setItemModalOpen(true);
  };

  const handleImageUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setFormImageUrl(reader.result);
      }
    };
    reader.readAsDataURL(file);
  };

  const handleSaveItem = async (e: React.FormEvent) => {
    e.preventDefault();
    setBanner(null);
    setSavingItem(true);
    try {
      const cleanedAttrs =
        Object.keys(formCustomAttrs).length > 0 ? formCustomAttrs : null;
      const trackStock = isNonStockType ? false : formTrackInventory;

      if (editingItem) {
        await updateItemApi(editingItem.id, {
          item_type: formType,
          sku: formSku.trim(),
          name_ar: formNameAr.trim(),
          name_fr: formNameFr.trim(),
          name_en: formNameEn.trim(),
          description: formDescription.trim() || null,
          category_id: formCategoryId || null,
          unit_id: formUnitId || null,
          default_supplier_id: formSupplierId || null,
          business_activity_id: formActivityId || null,
          purchase_price: formPurchasePrice || '0.00',
          selling_price: formSellingPrice || '0.00',
          wholesale_price: formWholesalePrice || '0.00',
          tax_rate: formTaxRate || '0.00',
          track_inventory: trackStock,
          min_stock_level: trackStock ? formMinStock || '0' : '0',
          image_url: formImageUrl,
          custom_attributes_json: cleanedAttrs,
          is_active: formIsActive,
        });
      } else {
        await createItemApi({
          item_type: formType,
          sku: formSku.trim(),
          name_ar: formNameAr.trim(),
          name_fr: formNameFr.trim(),
          name_en: formNameEn.trim(),
          description: formDescription.trim() || null,
          category_id: formCategoryId || null,
          unit_id: formUnitId || null,
          default_supplier_id: formSupplierId || null,
          business_activity_id: formActivityId || null,
          purchase_price: formPurchasePrice || '0.00',
          selling_price: formSellingPrice || '0.00',
          wholesale_price: formWholesalePrice || '0.00',
          tax_rate: formTaxRate || '0.00',
          track_inventory: trackStock,
          min_stock_level: trackStock ? formMinStock || '0' : '0',
          image_url: formImageUrl,
          custom_attributes_json: cleanedAttrs,
          is_active: formIsActive,
          initial_barcode: formInitialBarcode.trim() || null,
          initial_barcode_standard: formBarcodeStd,
          auto_generate_barcode: !formInitialBarcode.trim() && formAutoBarcode,
        });
      }
      setItemModalOpen(false);
      setBanner({ type: 'ok', text: t('itemsPage.messages.saved') });
      await Promise.all([loadItems(), loadMetadata()]);
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    } finally {
      setSavingItem(false);
    }
  };

  const handleToggleItemStatus = async (itm: ItemRecord) => {
    setBanner(null);
    try {
      await toggleItemStatusApi(itm.id);
      setBanner({ type: 'ok', text: t('itemsPage.messages.statusChanged') });
      await loadItems();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  };

  const openCreateCategoryModal = () => {
    setEditingCat(null);
    setCatParentId('');
    setCatNameAr('');
    setCatNameFr('');
    setCatNameEn('');
    setCatIsActive(true);
    setCatModalOpen(true);
  };

  const openEditCategoryModal = (cat: CategoryRecord) => {
    setEditingCat(cat);
    setCatParentId(cat.parent_id || '');
    setCatNameAr(cat.name_ar);
    setCatNameFr(cat.name_fr);
    setCatNameEn(cat.name_en);
    setCatIsActive(cat.is_active);
    setCatModalOpen(true);
  };

  const handleSaveCategory = async (e: React.FormEvent) => {
    e.preventDefault();
    setBanner(null);
    try {
      if (editingCat) {
        await updateCategoryApi(editingCat.id, {
          parent_id: catParentId || null,
          name_ar: catNameAr.trim(),
          name_fr: catNameFr.trim(),
          name_en: catNameEn.trim(),
          is_active: catIsActive,
        });
      } else {
        await createCategoryApi({
          parent_id: catParentId || null,
          name_ar: catNameAr.trim(),
          name_fr: catNameFr.trim(),
          name_en: catNameEn.trim(),
          is_active: catIsActive,
        });
      }
      setCatModalOpen(false);
      setBanner({ type: 'ok', text: t('itemsPage.messages.categorySaved') });
      await loadMetadata();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  };

  const openCreateUnitModal = () => {
    setEditingUnit(null);
    setUnitCode('');
    setUnitNameAr('');
    setUnitNameFr('');
    setUnitNameEn('');
    setUnitAllowDecimals(false);
    setUnitModalOpen(true);
  };

  const openEditUnitModal = (u: UnitRecord) => {
    setEditingUnit(u);
    setUnitCode(u.code);
    setUnitNameAr(u.name_ar);
    setUnitNameFr(u.name_fr);
    setUnitNameEn(u.name_en);
    setUnitAllowDecimals(u.allow_decimals);
    setUnitModalOpen(true);
  };

  const handleSaveUnit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBanner(null);
    try {
      if (editingUnit) {
        await updateUnitApi(editingUnit.id, {
          code: unitCode.trim().toUpperCase(),
          name_ar: unitNameAr.trim(),
          name_fr: unitNameFr.trim(),
          name_en: unitNameEn.trim(),
          allow_decimals: unitAllowDecimals,
        });
      } else {
        await createUnitApi({
          code: unitCode.trim().toUpperCase(),
          name_ar: unitNameAr.trim(),
          name_fr: unitNameFr.trim(),
          name_en: unitNameEn.trim(),
          allow_decimals: unitAllowDecimals,
        });
      }
      setUnitModalOpen(false);
      setBanner({ type: 'ok', text: t('itemsPage.messages.unitSaved') });
      await loadMetadata();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  };

  const handleCreateCustomField = async (e: React.FormEvent) => {
    e.preventDefault();
    setBanner(null);
    try {
      const optionsList =
        cfType === 'select' && cfOptions.trim()
          ? cfOptions
              .split(',')
              .map((s) => s.trim())
              .filter(Boolean)
          : null;
      await createItemCustomFieldApi({
        business_activity_id: cfActivityId || null,
        field_key: cfKey.trim().toLowerCase(),
        label_ar: cfLabelAr.trim(),
        label_fr: cfLabelFr.trim(),
        label_en: cfLabelEn.trim(),
        field_type: cfType,
        options_json: optionsList,
        is_required: cfRequired,
      });
      setCfKey('');
      setCfLabelAr('');
      setCfLabelFr('');
      setCfLabelEn('');
      setCfOptions('');
      setCfRequired(false);
      setBanner({ type: 'ok', text: t('itemsPage.messages.customFieldSaved') });
      await loadMetadata();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  };

  const handleToggleCustomField = async (id: string) => {
    try {
      await toggleItemCustomFieldApi(id);
      await loadMetadata();
    } catch (err) {
      setBanner({
        type: 'err',
        text: err instanceof Error ? err.message : 'Error',
      });
    }
  };

  const resetFilters = () => {
    setSearch('');
    setFilterType('');
    setFilterCategoryId('');
    setFilterActivityId('');
    setFilterStatus('all');
    setLowStockOnly(false);
    setMissingBarcodeOnly(false);
    setSortBy('updated_at');
    setPage(1);
  };

  const pickCustomFieldLabel = (cf: CustomFieldDefinition) =>
    language === 'ar' ? cf.label_ar : language === 'fr' ? cf.label_fr : cf.label_en;

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight">
            {t('itemsPage.title')}
          </h1>
          <p className="text-sm mt-1" style={{ color: 'var(--sg-text-secondary)' }}>
            {t('itemsPage.subtitle')}
          </p>
        </div>

        {canManageItems && activeTab === 'catalog' && (
          <button
            id="items-create-btn"
            type="button"
            onClick={openCreateItemModal}
            className="sg-btn-primary shrink-0"
          >
            <Plus className="w-4 h-4" />
            <span>{t('itemsPage.actions.addItem')}</span>
          </button>
        )}
      </div>

      {!canManageItems && (
        <div
          className="rounded-xl px-4 py-3 text-sm font-semibold"
          style={{
            backgroundColor: 'var(--sg-surface-muted)',
            color: 'var(--sg-text-secondary)',
          }}
        >
          {t('itemsPage.readOnlyNotice')}
        </div>
      )}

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
            className="cursor-pointer opacity-75 hover:opacity-100"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Sub-Tabs */}
      <div className="flex flex-wrap gap-2">
        {(
          [
            { key: 'catalog', icon: Package, label: t('itemsPage.tabs.catalog') },
            { key: 'categories', icon: FolderTree, label: t('itemsPage.tabs.categories') },
            { key: 'units', icon: Ruler, label: t('itemsPage.tabs.units') },
            { key: 'customFields', icon: Sliders, label: t('itemsPage.tabs.customFields') },
          ] as const
        ).map((tab) => {
          const Icon = tab.icon;
          const active = activeTab === tab.key;
          return (
            <button
              key={tab.key}
              id={`items-tab-${tab.key}`}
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

      {/* TAB 1: PRODUCTS & SERVICES CATALOG */}
      {activeTab === 'catalog' && (
        <div className="space-y-5">
          {/* Summary KPI Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 gap-3">
            <div className="sg-card p-3.5">
              <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('itemsPage.stats.total')}
              </div>
              <div className="text-xl font-extrabold sg-num mt-1">{summary.total_items}</div>
            </div>

            <div className="sg-card p-3.5">
              <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('itemsPage.stats.active')}
              </div>
              <div
                className="text-xl font-extrabold sg-num mt-1"
                style={{ color: 'var(--sg-success)' }}
              >
                {summary.active_items}
              </div>
            </div>

            <div className="sg-card p-3.5">
              <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('itemsPage.stats.physical')}
              </div>
              <div className="text-xl font-extrabold sg-num mt-1">{summary.physical_count}</div>
            </div>

            <div className="sg-card p-3.5">
              <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('itemsPage.stats.services')}
              </div>
              <div className="text-xl font-extrabold sg-num mt-1">{summary.service_count}</div>
            </div>

            <button
              id="items-kpi-low-stock"
              type="button"
              onClick={() => {
                setLowStockOnly((v) => !v);
                setPage(1);
              }}
              className="sg-card p-3.5 text-start cursor-pointer transition-all"
              style={{
                borderColor: lowStockOnly ? 'var(--sg-danger)' : undefined,
              }}
            >
              <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('itemsPage.stats.lowStock')}
              </div>
              <div
                className="text-xl font-extrabold sg-num mt-1"
                style={{ color: 'var(--sg-danger)' }}
              >
                {summary.low_stock_count}
              </div>
            </button>

            <button
              id="items-kpi-missing-barcode"
              type="button"
              onClick={() => {
                setMissingBarcodeOnly((v) => !v);
                setPage(1);
              }}
              className="sg-card p-3.5 text-start cursor-pointer transition-all"
              style={{
                borderColor: missingBarcodeOnly ? 'var(--sg-warning)' : undefined,
              }}
            >
              <div className="text-xs font-semibold" style={{ color: 'var(--sg-text-muted)' }}>
                {t('itemsPage.stats.missingBarcode')}
              </div>
              <div
                className="text-xl font-extrabold sg-num mt-1"
                style={{ color: 'var(--sg-warning)' }}
              >
                {summary.without_barcode_count}
              </div>
            </button>
          </div>

          {/* Search & Multi-Facet Filter Bar */}
          <div className="sg-card p-4 space-y-3">
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-6 gap-3">
              <div className="sm:col-span-2 relative">
                <Search
                  className="w-4 h-4 absolute top-1/2 -translate-y-1/2 pointer-events-none"
                  style={{
                    color: 'var(--sg-text-muted)',
                    insetInlineStart: '0.85rem',
                  }}
                />
                <input
                  id="items-search-input"
                  type="text"
                  value={search}
                  onChange={(e) => {
                    setSearch(e.target.value);
                    setPage(1);
                  }}
                  placeholder={t('itemsPage.filters.searchPlaceholder')}
                  className="sg-input w-full"
                  style={{ paddingInlineStart: '2.4rem' }}
                />
              </div>

              <select
                id="items-type-filter"
                value={filterType}
                onChange={(e) => {
                  setFilterType(e.target.value as ItemType | '');
                  setPage(1);
                }}
                className="sg-input"
              >
                <option value="">{t('itemsPage.filters.allTypes')}</option>
                {ITEM_TYPES.map((tp) => (
                  <option key={tp} value={tp}>
                    {t(`itemsPage.types.${tp}`)}
                  </option>
                ))}
              </select>

              <select
                id="items-category-filter"
                value={filterCategoryId}
                onChange={(e) => {
                  setFilterCategoryId(e.target.value);
                  setPage(1);
                }}
                className="sg-input"
              >
                <option value="">{t('itemsPage.filters.allCategories')}</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {pickLocalized(c)}
                  </option>
                ))}
              </select>

              <select
                id="items-status-filter"
                value={filterStatus}
                onChange={(e) => {
                  setFilterStatus(e.target.value as 'all' | 'active' | 'inactive');
                  setPage(1);
                }}
                className="sg-input"
              >
                <option value="all">{t('itemsPage.filters.statusAll')}</option>
                <option value="active">{t('itemsPage.filters.statusActive')}</option>
                <option value="inactive">{t('itemsPage.filters.statusInactive')}</option>
              </select>

              <select
                id="items-sort-select"
                value={sortBy}
                onChange={(e) => {
                  setSortBy(e.target.value);
                  setPage(1);
                }}
                className="sg-input"
              >
                <option value="updated_at">{t('itemsPage.filters.sortUpdated')}</option>
                <option value="name">{t('itemsPage.filters.sortName')}</option>
                <option value="sku">{t('itemsPage.filters.sortSku')}</option>
                <option value="selling_price">{t('itemsPage.filters.sortSelling')}</option>
                <option value="purchase_price">{t('itemsPage.filters.sortPurchase')}</option>
              </select>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <div className="flex flex-wrap items-center gap-2">
                <select
                  id="items-activity-filter"
                  value={filterActivityId}
                  onChange={(e) => {
                    setFilterActivityId(e.target.value);
                    setPage(1);
                  }}
                  className="sg-input !w-auto text-xs py-1.5"
                >
                  <option value="">{t('itemsPage.filters.allActivities')}</option>
                  {activities.map((a) => (
                    <option key={a.id} value={a.id}>
                      {pickLocalized(a)}
                    </option>
                  ))}
                </select>

                <button
                  id="items-chip-lowstock"
                  type="button"
                  onClick={() => {
                    setLowStockOnly((v) => !v);
                    setPage(1);
                  }}
                  className="px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer"
                  style={{
                    backgroundColor: lowStockOnly
                      ? 'rgba(220,38,38,0.14)'
                      : 'var(--sg-surface-muted)',
                    color: lowStockOnly ? 'var(--sg-danger)' : 'var(--sg-text-secondary)',
                  }}
                >
                  {t('itemsPage.filters.lowStockOnly')}
                </button>

                <button
                  id="items-chip-nobarcode"
                  type="button"
                  onClick={() => {
                    setMissingBarcodeOnly((v) => !v);
                    setPage(1);
                  }}
                  className="px-3 py-1.5 rounded-lg text-xs font-bold cursor-pointer"
                  style={{
                    backgroundColor: missingBarcodeOnly
                      ? 'rgba(217,119,6,0.16)'
                      : 'var(--sg-surface-muted)',
                    color: missingBarcodeOnly
                      ? 'var(--sg-warning)'
                      : 'var(--sg-text-secondary)',
                  }}
                >
                  {t('itemsPage.filters.missingBarcodeOnly')}
                </button>
              </div>

              <button
                id="items-reset-filters-btn"
                type="button"
                onClick={resetFilters}
                className="text-xs font-bold flex items-center gap-1.5 cursor-pointer"
                style={{ color: 'var(--sg-brand)' }}
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>{t('itemsPage.filters.clearFilters')}</span>
              </button>
            </div>
          </div>

          {/* Items Table */}
          <div className="sg-card overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr
                    className="text-xs font-bold uppercase"
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      color: 'var(--sg-text-muted)',
                      borderBottom: '1px solid var(--sg-border)',
                    }}
                  >
                    <th className="px-3 py-3 text-start">{t('itemsPage.table.item')}</th>
                    <th className="px-3 py-3 text-start">{t('itemsPage.table.skuBarcode')}</th>
                    <th className="px-3 py-3 text-start">{t('itemsPage.table.categoryType')}</th>
                    <th className="px-3 py-3 text-start">{t('itemsPage.table.prices')}</th>
                    <th className="px-3 py-3 text-start">{t('itemsPage.table.stock')}</th>
                    <th className="px-3 py-3 text-end">{t('itemsPage.table.actions')}</th>
                  </tr>
                </thead>
                <tbody>
                  {items.length === 0 && !loading ? (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-4 py-10 text-center text-sm font-semibold"
                        style={{ color: 'var(--sg-text-muted)' }}
                      >
                        {t('itemsPage.table.empty')}
                      </td>
                    </tr>
                  ) : (
                    items.map((itm) => {
                      const catLabel = itm.category_name_ar
                        ? pickLocalized({
                            name_ar: itm.category_name_ar,
                            name_fr: itm.category_name_fr || undefined,
                            name_en: itm.category_name_en || undefined,
                          })
                        : '—';

                      return (
                        <tr
                          key={itm.id}
                          style={{ borderBottom: '1px solid var(--sg-border)' }}
                          className="hover:opacity-95"
                        >
                          <td className="px-2.5 py-2.5 max-w-[195px]">
                            <div className="flex items-center gap-2">
                              {itm.image_url ? (
                                <img
                                  src={itm.image_url}
                                  alt={pickLocalized(itm)}
                                  className="w-9 h-9 rounded-lg object-cover shrink-0 border"
                                  style={{ borderColor: 'var(--sg-border)' }}
                                />
                              ) : (
                                <div
                                  className="w-9 h-9 rounded-lg flex items-center justify-center shrink-0"
                                  style={{
                                    backgroundColor: 'var(--sg-brand-soft)',
                                    color: 'var(--sg-brand)',
                                  }}
                                >
                                  {itm.item_type === 'service' ? (
                                    <Wrench className="w-4 h-4" />
                                  ) : (
                                    <Boxes className="w-4 h-4" />
                                  )}
                                </div>
                              )}
                              <div className="min-w-0 max-w-[140px] xl:max-w-[200px]">
                                <div className="font-bold truncate text-xs sm:text-sm" title={pickLocalized(itm)}>
                                  {pickLocalized(itm)}
                                </div>
                                <div
                                  className="text-[11px] truncate"
                                  style={{ color: 'var(--sg-text-muted)' }}
                                  title={`${itm.name_ar} • ${itm.name_fr}`}
                                >
                                  {language === 'ar' ? itm.name_fr : itm.name_ar}
                                </div>
                              </div>
                            </div>
                          </td>

                          <td className="px-2.5 py-2.5">
                            <div className="flex items-center gap-1.5">
                              <span className="font-bold sg-num text-xs">{itm.sku}</span>
                              {!itm.is_active && (
                                <span
                                  className="sg-badge text-[10px]"
                                  style={{
                                    backgroundColor: 'var(--sg-surface-muted)',
                                    color: 'var(--sg-text-muted)',
                                  }}
                                >
                                  {t('itemsPage.table.inactive')}
                                </span>
                              )}
                            </div>
                            {itm.primary_barcode ? (
                              <div className="flex items-center gap-1 mt-1">
                                <span
                                  className="sg-badge sg-num text-[11px]"
                                  style={{
                                    backgroundColor: 'var(--sg-surface-muted)',
                                    color: 'var(--sg-text)',
                                  }}
                                >
                                  <Barcode className="w-3 h-3" />
                                  <span>{itm.primary_barcode}</span>
                                </span>
                                {itm.barcodes.length > 1 && (
                                  <span
                                    className="text-[10px] font-bold sg-num px-1.5 py-0.5 rounded"
                                    style={{
                                      backgroundColor: 'var(--sg-brand-soft)',
                                      color: 'var(--sg-brand)',
                                    }}
                                  >
                                    +{itm.barcodes.length - 1}
                                  </span>
                                )}
                              </div>
                            ) : (
                              <div className="mt-1 flex items-center gap-1.5">
                                <span
                                  className="text-xs font-semibold"
                                  style={{ color: 'var(--sg-warning)' }}
                                >
                                  {t('itemsPage.table.noBarcode')}
                                </span>
                                {canManageBarcodes && onOpenBarcodesForItem && (
                                  <button
                                    id={`item-gen-bc-${itm.sku}`}
                                    type="button"
                                    onClick={() => onOpenBarcodesForItem(itm.id)}
                                    className="text-[11px] font-bold underline cursor-pointer"
                                    style={{ color: 'var(--sg-brand)' }}
                                  >
                                    {t('itemsPage.table.generateNow')}
                                  </button>
                                )}
                              </div>
                            )}
                          </td>

                          <td className="px-2.5 py-2.5 max-w-[120px]">
                            <div className="font-semibold text-xs truncate" title={catLabel}>{catLabel}</div>
                            <span
                              className="sg-badge text-[10px] mt-1"
                              style={{
                                backgroundColor:
                                  itm.item_type === 'service'
                                    ? 'rgba(14,116,144,0.13)'
                                    : 'var(--sg-surface-muted)',
                                color:
                                  itm.item_type === 'service'
                                    ? '#0e7490'
                                    : 'var(--sg-text-secondary)',
                              }}
                            >
                              {t(`itemsPage.types.${itm.item_type}`)}
                            </span>
                          </td>

                          <td className="px-2.5 py-2.5 whitespace-nowrap">
                            <div
                              className="font-extrabold sg-num text-xs sm:text-sm"
                              style={{ color: 'var(--sg-brand)' }}
                            >
                              {formatDzd(
                                itm.selling_price,
                                language,
                                numberFormat,
                                currencySymbol
                              )}
                            </div>
                            <div
                              className="text-[11px] flex items-center gap-1.5"
                              style={{ color: 'var(--sg-text-muted)' }}
                            >
                              <span className="sg-num">
                                {formatDzd(
                                  itm.purchase_price,
                                  language,
                                  numberFormat,
                                  currencySymbol
                                )}
                              </span>
                              <span>•</span>
                              <span className="sg-num">{itm.tax_rate}%</span>
                            </div>
                          </td>

                          <td className="px-2.5 py-2.5 whitespace-nowrap">
                            {!itm.track_inventory ? (
                              <span
                                className="sg-badge text-[10px]"
                                style={{
                                  backgroundColor: 'var(--sg-surface-muted)',
                                  color: 'var(--sg-text-muted)',
                                }}
                              >
                                {t('itemsPage.table.nonStockBadge')}
                              </span>
                            ) : (
                              <div>
                                <div className="font-extrabold sg-num text-xs sm:text-sm flex items-center gap-1">
                                  <span>
                                    {Number.parseFloat(itm.stock_on_hand)}
                                  </span>
                                  {itm.unit_code && (
                                    <span
                                      className="text-[11px] font-semibold"
                                      style={{ color: 'var(--sg-text-muted)' }}
                                    >
                                      {itm.unit_code}
                                    </span>
                                  )}
                                </div>
                                {itm.is_low_stock && (
                                  <span
                                    className="sg-badge text-[10px] mt-0.5"
                                    style={{
                                      backgroundColor: 'rgba(220,38,38,0.12)',
                                      color: 'var(--sg-danger)',
                                    }}
                                    title={`${t('itemsPage.table.minLabel')}: ${Number.parseFloat(itm.min_stock_level)}`}
                                  >
                                    <AlertTriangle className="w-3 h-3" />
                                    <span>{t('itemsPage.table.lowStockBadge')}</span>
                                  </span>
                                )}
                              </div>
                            )}
                          </td>

                          <td className="px-2.5 py-2.5">
                            <div className="flex items-center justify-end gap-1">
                              {canManageBarcodes && onOpenBarcodesForItem && (
                                <button
                                  id={`item-barcodes-btn-${itm.sku}`}
                                  type="button"
                                  onClick={() => onOpenBarcodesForItem(itm.id)}
                                  title={t('itemsPage.actions.manageBarcodes')}
                                  className="sg-btn-secondary !px-2 !py-1 !min-h-8 text-xs"
                                >
                                  <Barcode className="w-3.5 h-3.5" />
                                </button>
                              )}
                              {canManageItems && (
                                <>
                                  <button
                                    id={`item-edit-btn-${itm.sku}`}
                                    type="button"
                                    onClick={() => openEditItemModal(itm)}
                                    title={t('itemsPage.actions.edit')}
                                    className="sg-btn-secondary !px-2 !py-1 !min-h-8 text-xs"
                                  >
                                    <Edit3 className="w-3.5 h-3.5" />
                                  </button>
                                  <button
                                    id={`item-toggle-btn-${itm.sku}`}
                                    type="button"
                                    onClick={() => handleToggleItemStatus(itm)}
                                    title={
                                      itm.is_active
                                        ? t('itemsPage.actions.archive')
                                        : t('itemsPage.actions.activate')
                                    }
                                    className="sg-btn-secondary !px-2 !py-1 !min-h-8 text-xs"
                                  >
                                    {itm.is_active ? (
                                      <Archive className="w-3.5 h-3.5" />
                                    ) : (
                                      <CheckCircle2 className="w-3.5 h-3.5" />
                                    )}
                                  </button>
                                </>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {/* Pagination Footer */}
            <div
              className="px-4 py-3 flex flex-wrap items-center justify-between gap-3 text-xs font-semibold"
              style={{
                borderTop: '1px solid var(--sg-border)',
                color: 'var(--sg-text-secondary)',
              }}
            >
              <span>
                {t('itemsPage.table.pageInfo')
                  .replace('{page}', String(page))
                  .replace('{totalPages}', String(totalPages))
                  .replace('{total}', String(total))}
              </span>
              <div className="flex items-center gap-2">
                <button
                  id="items-prev-page"
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="sg-btn-secondary px-3 py-1.5 text-xs disabled:opacity-40"
                >
                  {dir === 'rtl' ? (
                    <ChevronRight className="w-3.5 h-3.5" />
                  ) : (
                    <ChevronLeft className="w-3.5 h-3.5" />
                  )}
                  <span>{t('itemsPage.table.prev')}</span>
                </button>
                <button
                  id="items-next-page"
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  className="sg-btn-secondary px-3 py-1.5 text-xs disabled:opacity-40"
                >
                  <span>{t('itemsPage.table.next')}</span>
                  {dir === 'rtl' ? (
                    <ChevronLeft className="w-3.5 h-3.5" />
                  ) : (
                    <ChevronRight className="w-3.5 h-3.5" />
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: CATEGORIES */}
      {activeTab === 'categories' && (
        <div className="sg-card p-5 space-y-4">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold">{t('itemsPage.categories.title')}</h2>
            {canManageItems && (
              <button
                id="categories-create-btn"
                type="button"
                onClick={openCreateCategoryModal}
                className="sg-btn-primary"
              >
                <Plus className="w-4 h-4" />
                <span>{t('itemsPage.categories.addBtn')}</span>
              </button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr
                  className="text-xs font-bold uppercase"
                  style={{
                    backgroundColor: 'var(--sg-surface-muted)',
                    color: 'var(--sg-text-muted)',
                    borderBottom: '1px solid var(--sg-border)',
                  }}
                >
                  <th className="px-4 py-3 text-start">{t('itemsPage.categories.nameAr')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.categories.nameFr')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.categories.nameEn')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.categories.parent')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.categories.itemsCount')}</th>
                  <th className="px-4 py-3 text-end">{t('itemsPage.table.actions')}</th>
                </tr>
              </thead>
              <tbody>
                {categories.map((cat) => (
                  <tr
                    key={cat.id}
                    style={{ borderBottom: '1px solid var(--sg-border)' }}
                  >
                    <td className="px-4 py-3 font-bold">{cat.name_ar}</td>
                    <td className="px-4 py-3">{cat.name_fr}</td>
                    <td className="px-4 py-3">{cat.name_en}</td>
                    <td className="px-4 py-3 text-xs" style={{ color: 'var(--sg-text-muted)' }}>
                      {cat.parent_name_ar
                        ? pickLocalized({
                            name_ar: cat.parent_name_ar,
                            name_fr: cat.parent_name_fr || undefined,
                            name_en: cat.parent_name_en || undefined,
                          })
                        : t('itemsPage.categories.noParent')}
                    </td>
                    <td className="px-4 py-3 sg-num font-bold">{cat.item_count}</td>
                    <td className="px-4 py-3 text-end">
                      {canManageItems && (
                        <button
                          id={`cat-edit-${cat.id}`}
                          type="button"
                          onClick={() => openEditCategoryModal(cat)}
                          className="sg-btn-secondary px-3 py-1.5 text-xs"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                          <span>{t('itemsPage.actions.edit')}</span>
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 3: UNITS OF MEASUREMENT */}
      {activeTab === 'units' && (
        <div className="sg-card p-5 space-y-4">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-lg font-extrabold">{t('itemsPage.units.title')}</h2>
            {canManageItems && (
              <button
                id="units-create-btn"
                type="button"
                onClick={openCreateUnitModal}
                className="sg-btn-primary"
              >
                <Plus className="w-4 h-4" />
                <span>{t('itemsPage.units.addBtn')}</span>
              </button>
            )}
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr
                  className="text-xs font-bold uppercase"
                  style={{
                    backgroundColor: 'var(--sg-surface-muted)',
                    color: 'var(--sg-text-muted)',
                    borderBottom: '1px solid var(--sg-border)',
                  }}
                >
                  <th className="px-4 py-3 text-start">{t('itemsPage.units.code')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.units.nameAr')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.units.nameFr')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.units.nameEn')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.units.allowDecimals')}</th>
                  <th className="px-4 py-3 text-start">{t('itemsPage.categories.itemsCount')}</th>
                  <th className="px-4 py-3 text-end">{t('itemsPage.table.actions')}</th>
                </tr>
              </thead>
              <tbody>
                {units.map((u) => (
                  <tr
                    key={u.id}
                    style={{ borderBottom: '1px solid var(--sg-border)' }}
                  >
                    <td className="px-4 py-3 font-extrabold sg-num">{u.code}</td>
                    <td className="px-4 py-3 font-bold">{u.name_ar}</td>
                    <td className="px-4 py-3">{u.name_fr}</td>
                    <td className="px-4 py-3">{u.name_en}</td>
                    <td className="px-4 py-3">
                      <span
                        className="sg-badge text-[11px]"
                        style={{
                          backgroundColor: u.allow_decimals
                            ? 'var(--sg-brand-soft)'
                            : 'var(--sg-surface-muted)',
                          color: u.allow_decimals
                            ? 'var(--sg-brand)'
                            : 'var(--sg-text-secondary)',
                        }}
                      >
                        {u.allow_decimals
                          ? t('itemsPage.units.decimalsYes')
                          : t('itemsPage.units.decimalsNo')}
                      </span>
                    </td>
                    <td className="px-4 py-3 sg-num font-bold">{u.item_count}</td>
                    <td className="px-4 py-3 text-end">
                      {canManageItems && (
                        <button
                          id={`unit-edit-${u.code}`}
                          type="button"
                          onClick={() => openEditUnitModal(u)}
                          className="sg-btn-secondary px-3 py-1.5 text-xs"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                          <span>{t('itemsPage.actions.edit')}</span>
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* TAB 4: ACTIVITY-SCOPED CUSTOM FIELDS */}
      {activeTab === 'customFields' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {canManageItems && (
            <form
              onSubmit={handleCreateCustomField}
              className="sg-card p-5 space-y-4"
            >
              <div>
                <h2 className="text-base font-extrabold">
                  {t('itemsPage.customFields.title')}
                </h2>
                <p className="text-xs mt-1" style={{ color: 'var(--sg-text-muted)' }}>
                  {t('itemsPage.customFields.subtitle')}
                </p>
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.customFields.fieldKey')}
                </label>
                <input
                  id="cf-key-input"
                  type="text"
                  required
                  pattern="^[a-z][a-z0-9_]*$"
                  value={cfKey}
                  onChange={(e) => setCfKey(e.target.value)}
                  placeholder="size_code"
                  className="sg-input w-full sg-num"
                  dir="ltr"
                />
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.customFields.labelAr')}
                </label>
                <input
                  id="cf-label-ar"
                  type="text"
                  required
                  value={cfLabelAr}
                  onChange={(e) => setCfLabelAr(e.target.value)}
                  className="sg-input w-full"
                  dir="rtl"
                />
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.customFields.labelFr')}
                </label>
                <input
                  id="cf-label-fr"
                  type="text"
                  required
                  value={cfLabelFr}
                  onChange={(e) => setCfLabelFr(e.target.value)}
                  className="sg-input w-full"
                  dir="ltr"
                />
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.customFields.labelEn')}
                </label>
                <input
                  id="cf-label-en"
                  type="text"
                  required
                  value={cfLabelEn}
                  onChange={(e) => setCfLabelEn(e.target.value)}
                  className="sg-input w-full"
                  dir="ltr"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('itemsPage.customFields.fieldType')}
                  </label>
                  <select
                    id="cf-type-select"
                    value={cfType}
                    onChange={(e) =>
                      setCfType(
                        e.target.value as 'text' | 'number' | 'select' | 'date' | 'boolean'
                      )
                    }
                    className="sg-input w-full"
                  >
                    <option value="text">Text</option>
                    <option value="number">Number</option>
                    <option value="select">Select</option>
                    <option value="date">Date</option>
                    <option value="boolean">Boolean</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('itemsPage.customFields.activity')}
                  </label>
                  <select
                    id="cf-activity-select"
                    value={cfActivityId}
                    onChange={(e) => setCfActivityId(e.target.value)}
                    className="sg-input w-full"
                  >
                    <option value="">{t('itemsPage.customFields.allActivities')}</option>
                    {activities.map((a) => (
                      <option key={a.id} value={a.id}>
                        {pickLocalized(a)}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              {cfType === 'select' && (
                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('itemsPage.customFields.options')}
                  </label>
                  <input
                    id="cf-options-input"
                    type="text"
                    value={cfOptions}
                    onChange={(e) => setCfOptions(e.target.value)}
                    placeholder="S, M, L, XL"
                    className="sg-input w-full"
                  />
                </div>
              )}

              <label className="flex items-center gap-2 text-xs font-bold cursor-pointer">
                <input
                  id="cf-required-checkbox"
                  type="checkbox"
                  checked={cfRequired}
                  onChange={(e) => setCfRequired(e.target.checked)}
                />
                <span>{t('itemsPage.customFields.required')}</span>
              </label>

              <button id="cf-submit-btn" type="submit" className="sg-btn-primary w-full">
                <Plus className="w-4 h-4" />
                <span>{t('itemsPage.customFields.addBtn')}</span>
              </button>
            </form>
          )}

          <div className="sg-card p-5 lg:col-span-2 space-y-3">
            <h3 className="text-base font-extrabold">
              {t('itemsPage.tabs.customFields')} ({customFields.length})
            </h3>
            {customFields.length === 0 ? (
              <p className="text-sm py-8 text-center" style={{ color: 'var(--sg-text-muted)' }}>
                {t('itemsPage.customFields.empty')}
              </p>
            ) : (
              <div className="space-y-2.5">
                {customFields.map((cf) => (
                  <div
                    key={cf.id}
                    className="rounded-xl p-3.5 flex flex-wrap items-center justify-between gap-3"
                    style={{
                      backgroundColor: 'var(--sg-surface-muted)',
                      border: '1px solid var(--sg-border)',
                    }}
                  >
                    <div>
                      <div className="font-bold text-sm flex items-center gap-2">
                        <span>{pickCustomFieldLabel(cf)}</span>
                        <span className="sg-badge sg-num text-[11px]">{cf.field_key}</span>
                        <span className="sg-badge text-[11px]">{cf.field_type}</span>
                      </div>
                      <div className="text-xs mt-1" style={{ color: 'var(--sg-text-muted)' }}>
                        {cf.label_ar} • {cf.label_fr} • {cf.label_en}
                        {cf.activity_name_ar && (
                          <>
                            {' '}
                            —{' '}
                            {pickLocalized({
                              name_ar: cf.activity_name_ar,
                              name_fr: cf.activity_name_fr || undefined,
                              name_en: cf.activity_name_en || undefined,
                            })}
                          </>
                        )}
                      </div>
                    </div>

                    {canManageItems && (
                      <button
                        id={`cf-toggle-${cf.field_key}`}
                        type="button"
                        onClick={() => handleToggleCustomField(cf.id)}
                        className="sg-btn-secondary px-3 py-1.5 text-xs"
                      >
                        {cf.is_active
                          ? t('itemsPage.table.active')
                          : t('itemsPage.table.inactive')}
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* CREATE / EDIT ITEM MODAL */}
      {itemModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 overflow-y-auto"
          style={{ backgroundColor: 'rgba(15, 23, 42, 0.58)' }}
        >
          <div className="sg-card w-full max-w-3xl max-h-[90vh] overflow-y-auto p-6 space-y-5">
            <div className="flex items-center justify-between gap-3">
              <h2 className="text-xl font-extrabold">
                {editingItem
                  ? t('itemsPage.modal.editTitle')
                  : t('itemsPage.modal.createTitle')}
              </h2>
              <button
                id="item-modal-close"
                type="button"
                onClick={() => setItemModalOpen(false)}
                className="p-2 rounded-lg cursor-pointer"
                style={{ color: 'var(--sg-text-muted)' }}
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveItem} className="space-y-5">
              {/* Section 1: Classification & Trilingual Names */}
              <div className="space-y-3">
                <div
                  className="text-xs font-extrabold uppercase tracking-wider flex items-center gap-2"
                  style={{ color: 'var(--sg-brand)' }}
                >
                  <Layers className="w-4 h-4" />
                  <span>{t('itemsPage.modal.identitySection')}</span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.itemType')}
                    </label>
                    <select
                      id="item-form-type"
                      value={formType}
                      onChange={(e) => {
                        const next = e.target.value as ItemType;
                        setFormType(next);
                        if (next === 'service' || next === 'non_stock') {
                          setFormTrackInventory(false);
                        } else {
                          setFormTrackInventory(true);
                        }
                      }}
                      className="sg-input w-full"
                    >
                      {ITEM_TYPES.map((tp) => (
                        <option key={tp} value={tp}>
                          {t(`itemsPage.types.${tp}`)}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.sku')}
                    </label>
                    <input
                      id="item-form-sku"
                      type="text"
                      required
                      value={formSku}
                      onChange={(e) => setFormSku(e.target.value)}
                      placeholder="PRD-001"
                      className="sg-input w-full sg-num"
                      dir="ltr"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.nameAr')}
                    </label>
                    <input
                      id="item-form-name-ar"
                      type="text"
                      required
                      value={formNameAr}
                      onChange={(e) => setFormNameAr(e.target.value)}
                      className="sg-input w-full"
                      dir="rtl"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.nameFr')}
                    </label>
                    <input
                      id="item-form-name-fr"
                      type="text"
                      required
                      value={formNameFr}
                      onChange={(e) => setFormNameFr(e.target.value)}
                      className="sg-input w-full"
                      dir="ltr"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.nameEn')}
                    </label>
                    <input
                      id="item-form-name-en"
                      type="text"
                      required
                      value={formNameEn}
                      onChange={(e) => setFormNameEn(e.target.value)}
                      className="sg-input w-full"
                      dir="ltr"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.category')}
                    </label>
                    <select
                      id="item-form-category"
                      value={formCategoryId}
                      onChange={(e) => setFormCategoryId(e.target.value)}
                      className="sg-input w-full"
                    >
                      <option value="">{t('itemsPage.modal.noCategory')}</option>
                      {categories.map((c) => (
                        <option key={c.id} value={c.id}>
                          {pickLocalized(c)}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.unit')}
                    </label>
                    <select
                      id="item-form-unit"
                      value={formUnitId}
                      onChange={(e) => setFormUnitId(e.target.value)}
                      className="sg-input w-full"
                    >
                      <option value="">{t('itemsPage.modal.noUnit')}</option>
                      {units.map((u) => (
                        <option key={u.id} value={u.id}>
                          {u.code} — {pickLocalized(u)}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.supplier')}
                    </label>
                    <select
                      id="item-form-supplier"
                      value={formSupplierId}
                      onChange={(e) => setFormSupplierId(e.target.value)}
                      className="sg-input w-full"
                    >
                      <option value="">{t('itemsPage.modal.noSupplier')}</option>
                      {suppliers.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.company_name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.activity')}
                    </label>
                    <select
                      id="item-form-activity"
                      value={formActivityId}
                      onChange={(e) => setFormActivityId(e.target.value)}
                      className="sg-input w-full"
                    >
                      <option value="">{t('itemsPage.modal.noActivity')}</option>
                      {activities.map((a) => (
                        <option key={a.id} value={a.id}>
                          {pickLocalized(a)}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                <div>
                  <label className="block text-xs font-bold mb-1">
                    {t('itemsPage.modal.description')}
                  </label>
                  <textarea
                    id="item-form-description"
                    rows={2}
                    value={formDescription}
                    onChange={(e) => setFormDescription(e.target.value)}
                    className="sg-input w-full"
                  />
                </div>
              </div>

              {/* Section 2: DZD Pricing & Tax */}
              <div
                className="rounded-xl p-4 space-y-3"
                style={{ backgroundColor: 'var(--sg-surface-muted)' }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className="text-xs font-extrabold uppercase tracking-wider"
                    style={{ color: 'var(--sg-brand)' }}
                  >
                    {t('itemsPage.modal.pricingSection')}
                  </span>
                  <span className="text-xs font-bold sg-num">
                    {t('itemsPage.modal.marginPreview')}:{' '}
                    <strong>
                      {formatDzd(estimatedMargin, language, numberFormat, currencySymbol)}
                    </strong>
                  </span>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.purchasePrice')}
                    </label>
                    <input
                      id="item-form-purchase-price"
                      type="number"
                      step="0.01"
                      min="0"
                      required
                      value={formPurchasePrice}
                      onChange={(e) => setFormPurchasePrice(e.target.value)}
                      className="sg-input w-full sg-num"
                      dir="ltr"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.sellingPrice')}
                    </label>
                    <input
                      id="item-form-selling-price"
                      type="number"
                      step="0.01"
                      min="0"
                      required
                      value={formSellingPrice}
                      onChange={(e) => setFormSellingPrice(e.target.value)}
                      className="sg-input w-full sg-num"
                      dir="ltr"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.wholesalePrice')}
                    </label>
                    <input
                      id="item-form-wholesale-price"
                      type="number"
                      step="0.01"
                      min="0"
                      required
                      value={formWholesalePrice}
                      onChange={(e) => setFormWholesalePrice(e.target.value)}
                      className="sg-input w-full sg-num"
                      dir="ltr"
                    />
                  </div>

                  <div>
                    <label className="block text-xs font-bold mb-1">
                      {t('itemsPage.modal.taxRate')}
                    </label>
                    <input
                      id="item-form-tax-rate"
                      type="number"
                      step="0.01"
                      min="0"
                      max="100"
                      required
                      value={formTaxRate}
                      onChange={(e) => setFormTaxRate(e.target.value)}
                      className="sg-input w-full sg-num"
                      dir="ltr"
                    />
                  </div>
                </div>
              </div>

              {/* Section 3: Stock Tracking & Minimum Alert */}
              <div
                className="rounded-xl p-4 space-y-3"
                style={{ backgroundColor: 'var(--sg-surface-muted)' }}
              >
                <div
                  className="text-xs font-extrabold uppercase tracking-wider"
                  style={{ color: 'var(--sg-brand)' }}
                >
                  {t('itemsPage.modal.inventorySection')}
                </div>

                {isNonStockType ? (
                  <p className="text-xs font-semibold" style={{ color: 'var(--sg-text-secondary)' }}>
                    {t('itemsPage.modal.serviceNoStockHint')}
                  </p>
                ) : (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 items-center">
                    <label className="flex items-center gap-2.5 text-sm font-semibold cursor-pointer">
                      <input
                        id="item-form-track-inventory"
                        type="checkbox"
                        checked={formTrackInventory}
                        onChange={(e) => setFormTrackInventory(e.target.checked)}
                      />
                      <span>{t('itemsPage.modal.trackInventory')}</span>
                    </label>

                    {formTrackInventory && (
                      <div>
                        <label className="block text-xs font-bold mb-1">
                          {t('itemsPage.modal.minStockLevel')}
                        </label>
                        <input
                          id="item-form-min-stock"
                          type="number"
                          step="0.0001"
                          min="0"
                          value={formMinStock}
                          onChange={(e) => setFormMinStock(e.target.value)}
                          className="sg-input w-full sg-num"
                          dir="ltr"
                        />
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Section 4: Initial Barcode (Create Only) */}
              {!editingItem && (
                <div
                  className="rounded-xl p-4 space-y-3"
                  style={{ backgroundColor: 'var(--sg-surface-muted)' }}
                >
                  <div
                    className="text-xs font-extrabold uppercase tracking-wider flex items-center gap-2"
                    style={{ color: 'var(--sg-brand)' }}
                  >
                    <Sparkles className="w-4 h-4" />
                    <span>{t('itemsPage.modal.barcodeSection')}</span>
                  </div>

                  <label className="flex items-center gap-2.5 text-sm font-semibold cursor-pointer">
                    <input
                      id="item-form-auto-barcode"
                      type="checkbox"
                      checked={formAutoBarcode}
                      onChange={(e) => setFormAutoBarcode(e.target.checked)}
                    />
                    <span>{t('itemsPage.modal.autoGenerateBarcode')}</span>
                  </label>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="sm:col-span-2">
                      <label className="block text-xs font-bold mb-1">
                        {t('itemsPage.modal.initialBarcode')}
                      </label>
                      <input
                        id="item-form-initial-barcode"
                        type="text"
                        value={formInitialBarcode}
                        onChange={(e) => setFormInitialBarcode(e.target.value)}
                        className="sg-input w-full sg-num"
                        dir="ltr"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-bold mb-1">
                        {t('itemsPage.modal.barcodeStandard')}
                      </label>
                      <select
                        id="item-form-barcode-standard"
                        value={formBarcodeStd}
                        onChange={(e) => setFormBarcodeStd(e.target.value as BarcodeStandard)}
                        className="sg-input w-full"
                      >
                        <option value="EAN13">EAN-13</option>
                        <option value="CODE128">Code 128</option>
                      </select>
                    </div>
                  </div>
                </div>
              )}

              {/* Section 5: Dynamic Activity Custom Fields */}
              {applicableCustomFields.length > 0 && (
                <div
                  className="rounded-xl p-4 space-y-3"
                  style={{ backgroundColor: 'var(--sg-surface-muted)' }}
                >
                  <div
                    className="text-xs font-extrabold uppercase tracking-wider"
                    style={{ color: 'var(--sg-brand)' }}
                  >
                    {t('itemsPage.modal.customFieldsSection')}
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                    {applicableCustomFields.map((cf) => {
                      const val = formCustomAttrs[cf.field_key];
                      return (
                        <div key={cf.id}>
                          <label className="block text-xs font-bold mb-1">
                            {pickCustomFieldLabel(cf)} {cf.is_required ? '*' : ''}
                          </label>
                          {cf.field_type === 'select' && cf.options_json ? (
                            <select
                              value={String(val ?? '')}
                              required={cf.is_required}
                              onChange={(e) =>
                                setFormCustomAttrs((prev) => ({
                                  ...prev,
                                  [cf.field_key]: e.target.value,
                                }))
                              }
                              className="sg-input w-full"
                            >
                              <option value="">—</option>
                              {cf.options_json.map((opt) => (
                                <option key={opt} value={opt}>
                                  {opt}
                                </option>
                              ))}
                            </select>
                          ) : cf.field_type === 'boolean' ? (
                            <input
                              type="checkbox"
                              checked={Boolean(val)}
                              onChange={(e) =>
                                setFormCustomAttrs((prev) => ({
                                  ...prev,
                                  [cf.field_key]: e.target.checked,
                                }))
                              }
                            />
                          ) : (
                            <input
                              type={
                                cf.field_type === 'number'
                                  ? 'number'
                                  : cf.field_type === 'date'
                                    ? 'date'
                                    : 'text'
                              }
                              required={cf.is_required}
                              value={String(val ?? '')}
                              onChange={(e) =>
                                setFormCustomAttrs((prev) => ({
                                  ...prev,
                                  [cf.field_key]: e.target.value,
                                }))
                              }
                              className="sg-input w-full"
                            />
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Section 6: Offline Product Image & Active Toggle */}
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div className="flex items-center gap-3">
                  {formImageUrl ? (
                    <img
                      src={formImageUrl}
                      alt="Preview"
                      className="w-12 h-12 rounded-xl object-cover border"
                      style={{ borderColor: 'var(--sg-border)' }}
                    />
                  ) : (
                    <div
                      className="w-12 h-12 rounded-xl flex items-center justify-center"
                      style={{ backgroundColor: 'var(--sg-surface-muted)' }}
                    >
                      <ImageIcon className="w-5 h-5" style={{ color: 'var(--sg-text-muted)' }} />
                    </div>
                  )}
                  <div className="space-x-2">
                    <label className="sg-btn-secondary text-xs cursor-pointer inline-flex items-center gap-1.5">
                      <span>{t('itemsPage.modal.uploadImage')}</span>
                      <input
                        id="item-form-image-input"
                        type="file"
                        accept="image/*"
                        onChange={handleImageUpload}
                        className="hidden"
                      />
                    </label>
                    {formImageUrl && (
                      <button
                        type="button"
                        onClick={() => setFormImageUrl(null)}
                        className="text-xs font-bold cursor-pointer"
                        style={{ color: 'var(--sg-danger)' }}
                      >
                        {t('itemsPage.modal.removeImage')}
                      </button>
                    )}
                  </div>
                </div>

                <label className="flex items-center gap-2 text-sm font-bold cursor-pointer">
                  <input
                    id="item-form-is-active"
                    type="checkbox"
                    checked={formIsActive}
                    onChange={(e) => setFormIsActive(e.target.checked)}
                  />
                  <span>{t('itemsPage.modal.isActive')}</span>
                </label>
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  id="item-form-cancel"
                  type="button"
                  onClick={() => setItemModalOpen(false)}
                  className="sg-btn-secondary"
                >
                  {t('itemsPage.actions.cancel')}
                </button>
                <button
                  id="item-form-submit"
                  type="submit"
                  disabled={savingItem}
                  className="sg-btn-primary"
                >
                  <Save className="w-4 h-4" />
                  <span>
                    {savingItem ? t('itemsPage.actions.saving') : t('itemsPage.actions.save')}
                  </span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* CATEGORY MODAL */}
      {catModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ backgroundColor: 'rgba(15, 23, 42, 0.58)' }}
        >
          <div className="sg-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-extrabold">
                {editingCat
                  ? t('itemsPage.categories.editBtn')
                  : t('itemsPage.categories.addBtn')}
              </h3>
              <button
                type="button"
                onClick={() => setCatModalOpen(false)}
                className="cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveCategory} className="space-y-3">
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.categories.parent')}
                </label>
                <select
                  id="cat-form-parent"
                  value={catParentId}
                  onChange={(e) => setCatParentId(e.target.value)}
                  className="sg-input w-full"
                >
                  <option value="">{t('itemsPage.categories.noParent')}</option>
                  {categories
                    .filter((c) => !editingCat || c.id !== editingCat.id)
                    .map((c) => (
                      <option key={c.id} value={c.id}>
                        {pickLocalized(c)}
                      </option>
                    ))}
                </select>
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.categories.nameAr')}
                </label>
                <input
                  id="cat-form-name-ar"
                  type="text"
                  required
                  value={catNameAr}
                  onChange={(e) => setCatNameAr(e.target.value)}
                  className="sg-input w-full"
                  dir="rtl"
                />
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.categories.nameFr')}
                </label>
                <input
                  id="cat-form-name-fr"
                  type="text"
                  required
                  value={catNameFr}
                  onChange={(e) => setCatNameFr(e.target.value)}
                  className="sg-input w-full"
                  dir="ltr"
                />
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.categories.nameEn')}
                </label>
                <input
                  id="cat-form-name-en"
                  type="text"
                  required
                  value={catNameEn}
                  onChange={(e) => setCatNameEn(e.target.value)}
                  className="sg-input w-full"
                  dir="ltr"
                />
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setCatModalOpen(false)}
                  className="sg-btn-secondary"
                >
                  {t('itemsPage.actions.cancel')}
                </button>
                <button id="cat-form-submit" type="submit" className="sg-btn-primary">
                  <Save className="w-4 h-4" />
                  <span>{t('itemsPage.categories.saveBtn')}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* UNIT MODAL */}
      {unitModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ backgroundColor: 'rgba(15, 23, 42, 0.58)' }}
        >
          <div className="sg-card w-full max-w-md p-6 space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-lg font-extrabold">
                {editingUnit ? t('itemsPage.units.editBtn') : t('itemsPage.units.addBtn')}
              </h3>
              <button
                type="button"
                onClick={() => setUnitModalOpen(false)}
                className="cursor-pointer"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <form onSubmit={handleSaveUnit} className="space-y-3">
              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.units.code')}
                </label>
                <input
                  id="unit-form-code"
                  type="text"
                  required
                  value={unitCode}
                  onChange={(e) => setUnitCode(e.target.value)}
                  placeholder="KG"
                  className="sg-input w-full sg-num"
                  dir="ltr"
                />
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.units.nameAr')}
                </label>
                <input
                  id="unit-form-name-ar"
                  type="text"
                  required
                  value={unitNameAr}
                  onChange={(e) => setUnitNameAr(e.target.value)}
                  className="sg-input w-full"
                  dir="rtl"
                />
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.units.nameFr')}
                </label>
                <input
                  id="unit-form-name-fr"
                  type="text"
                  required
                  value={unitNameFr}
                  onChange={(e) => setUnitNameFr(e.target.value)}
                  className="sg-input w-full"
                  dir="ltr"
                />
              </div>

              <div>
                <label className="block text-xs font-bold mb-1">
                  {t('itemsPage.units.nameEn')}
                </label>
                <input
                  id="unit-form-name-en"
                  type="text"
                  required
                  value={unitNameEn}
                  onChange={(e) => setUnitNameEn(e.target.value)}
                  className="sg-input w-full"
                  dir="ltr"
                />
              </div>

              <label className="flex items-center gap-2 text-xs font-bold cursor-pointer pt-1">
                <input
                  id="unit-form-allow-decimals"
                  type="checkbox"
                  checked={unitAllowDecimals}
                  onChange={(e) => setUnitAllowDecimals(e.target.checked)}
                />
                <span>{t('itemsPage.units.allowDecimals')}</span>
              </label>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  onClick={() => setUnitModalOpen(false)}
                  className="sg-btn-secondary"
                >
                  {t('itemsPage.actions.cancel')}
                </button>
                <button id="unit-form-submit" type="submit" className="sg-btn-primary">
                  <Save className="w-4 h-4" />
                  <span>{t('itemsPage.units.saveBtn')}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
