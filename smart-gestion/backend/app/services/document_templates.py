"""Read-only access to per-organization custom document template settings."""


from __future__ import annotations
from reportlab.lib import colors
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Setting
from app.schemas.operations import DocumentTemplateConfig

TEMPLATES_SETTING_KEY = "document_templates_config"


def load_template(db: Session, org_id: str, key: str) -> DocumentTemplateConfig | None:
    """Return the saved template for `key`, or None when the org never customised it."""
    st = db.scalar(
        select(Setting).where(
            Setting.organization_id == org_id,
            Setting.branch_id.is_(None),
            Setting.setting_key == TEMPLATES_SETTING_KEY,
        )
    )
    if not st:
        return None
    for raw in (st.setting_value_json or {}).get("templates", []):
        if raw.get("template_key") == key:
            try:
                return DocumentTemplateConfig(**raw)
            except ValueError:
                return None
    return None


def template_header(t: DocumentTemplateConfig | None, language: str) -> str:
    if not t:
        return ""
    return {"ar": t.header_ar, "fr": t.header_fr}.get(language, t.header_en) or ""


def template_footer(t: DocumentTemplateConfig | None, language: str) -> str:
    if not t:
        return ""
    return {"ar": t.footer_ar, "fr": t.footer_fr}.get(language, t.footer_en) or ""


def template_accent(t: DocumentTemplateConfig | None, default: str = "#2563eb") -> colors.Color:
    """Parse the template accent colour, falling back to the brand default."""
    try:
        return colors.HexColor((t.accent_color if t else default) or default)
    except Exception:
        return colors.HexColor(default)
