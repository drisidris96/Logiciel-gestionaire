import React, { useEffect, useState } from 'react';
import { FileText, Save } from 'lucide-react';
import { useI18n } from '../i18n';
import { fetchDocumentTemplates, updateDocumentTemplatesApi } from '../lib/operationsApi';
import type { DocumentTemplateConfig, DocumentTemplateKind } from '../types/operations';

export const TEMPLATE_KINDS: DocumentTemplateKind[] = [
  'invoice',
  'receipt',
  'travel_voucher',
  'expense_voucher',
  'statement',
];

interface Props {
  canEdit: boolean;
}

/** Custom Document Templates editor (header/footer text, accent colour, paper size per document kind). */
export const DocumentTemplatesEditor: React.FC<Props> = ({ canEdit }) => {
  const { t } = useI18n();
  const [templates, setTemplates] = useState<DocumentTemplateConfig[]>([]);
  const [active, setActive] = useState<DocumentTemplateKind>('invoice');
  const [saving, setSaving] = useState(false);
  const [feedback, setFeedback] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);

  useEffect(() => {
    void fetchDocumentTemplates()
      .then(setTemplates)
      .catch((e: unknown) =>
        setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('templates.loadError') })
      );
  }, [t]);

  const current = templates.find((x) => x.template_key === active);

  const patch = (changes: Partial<DocumentTemplateConfig>) =>
    setTemplates((prev) =>
      prev.map((x) => (x.template_key === active ? { ...x, ...changes } : x))
    );

  const save = async () => {
    setSaving(true);
    setFeedback(null);
    try {
      setTemplates(await updateDocumentTemplatesApi(templates));
      setFeedback({ type: 'ok', text: t('templates.saved') });
    } catch (e) {
      setFeedback({ type: 'err', text: e instanceof Error ? e.message : t('templates.saveError') });
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="sg-card p-6 space-y-4" id="document-templates-editor">
      <div>
        <h2 className="text-base font-extrabold flex items-center gap-2">
          <FileText className="w-5 h-5" style={{ color: 'var(--sg-brand)' }} />
          <span>{t('templates.title')}</span>
        </h2>
        <p className="text-xs mt-1" style={{ color: 'var(--sg-text-muted)' }}>
          {t('templates.hint')}
        </p>
      </div>

      <div className="flex flex-wrap gap-2">
        {TEMPLATE_KINDS.map((k) => (
          <button
            key={k}
            type="button"
            id={`template-tab-${k}`}
            onClick={() => setActive(k)}
            className={active === k ? 'sg-btn-primary cursor-pointer' : 'sg-btn-secondary cursor-pointer'}
          >
            {t(`templates.kind_${k}`)}
          </button>
        ))}
      </div>

      {current && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <label className="text-sm font-semibold">
            {t('templates.paperSize')}
            <select
              className="sg-input"
              disabled={!canEdit}
              value={current.paper_size}
              onChange={(e) => patch({ paper_size: e.target.value as DocumentTemplateConfig['paper_size'] })}
            >
              <option value="a4">A4</option>
              <option value="80mm">80mm</option>
              <option value="58mm">58mm</option>
            </select>
          </label>
          <label className="text-sm font-semibold">
            {t('templates.accentColor')}
            <input
              type="color"
              className="sg-input !p-1 h-10"
              disabled={!canEdit}
              value={current.accent_color}
              onChange={(e) => patch({ accent_color: e.target.value })}
            />
          </label>
          {(['ar', 'fr', 'en'] as const).map((lng) => (
            <React.Fragment key={lng}>
              <label className="text-sm font-semibold">
                {t('templates.header')} ({lng.toUpperCase()})
                <input
                  className="sg-input"
                  disabled={!canEdit}
                  dir={lng === 'ar' ? 'rtl' : 'ltr'}
                  maxLength={200}
                  value={current[`header_${lng}`]}
                  onChange={(e) => patch({ [`header_${lng}`]: e.target.value } as Partial<DocumentTemplateConfig>)}
                />
              </label>
              <label className="text-sm font-semibold">
                {t('templates.footer')} ({lng.toUpperCase()})
                <input
                  className="sg-input"
                  disabled={!canEdit}
                  dir={lng === 'ar' ? 'rtl' : 'ltr'}
                  maxLength={300}
                  value={current[`footer_${lng}`]}
                  onChange={(e) => patch({ [`footer_${lng}`]: e.target.value } as Partial<DocumentTemplateConfig>)}
                />
              </label>
            </React.Fragment>
          ))}
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input
              type="checkbox"
              disabled={!canEdit}
              checked={current.show_logo}
              onChange={(e) => patch({ show_logo: e.target.checked })}
            />
            {t('templates.showLogo')}
          </label>
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input
              type="checkbox"
              disabled={!canEdit}
              checked={current.show_tax_id}
              onChange={(e) => patch({ show_tax_id: e.target.checked })}
            />
            {t('templates.showTaxId')}
          </label>
        </div>
      )}

      {feedback && (
        <div
          className="text-sm font-semibold"
          style={{ color: feedback.type === 'ok' ? '#059669' : '#dc2626' }}
        >
          {feedback.text}
        </div>
      )}
      {canEdit && (
        <button
          id="templates-save-btn"
          type="button"
          disabled={saving || templates.length === 0}
          onClick={() => void save()}
          className="sg-btn-primary inline-flex items-center gap-2 cursor-pointer"
        >
          <Save className="w-4 h-4" />
          {t('templates.save')}
        </button>
      )}
    </section>
  );
};
