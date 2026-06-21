"""Adapter: deep-research output -> resume-review UI shape.

The diff-review UI (apps/web/app/page.tsx) consumes a flat list of resume "versions"
({id, label, summary, text}) plus a {versionId: text} drafts map. The deep-research
pipeline produces a ``source_resume`` (the candidate's input) and N tailored
``resume_drafts``. This module maps one onto the other.
"""

from __future__ import annotations

from typing import Any


def _draft_field(draft: Any, name: str) -> str:
    """Read a field from a ResumeDraft pydantic model or a plain dict."""
    if isinstance(draft, dict):
        return str(draft.get(name, "") or "")
    return str(getattr(draft, name, "") or "")


def build_resume_versions(source_resume: str, resume_drafts: list[Any]) -> dict[str, Any]:
    """Map deep-research output onto the resume-review UI shape.

    Args:
        source_resume: the candidate's original resume text (becomes the "original" version)
        resume_drafts: tailored variants (ResumeDraft models or {label, summary, text} dicts)

    Returns:
        ``{"versions": [{id, label, summary, text}, ...], "drafts": {id: text, ...}}``.
        Always includes an "original" version (even when source_resume is empty) so the
        diff UI has a stable base to compare against.
    """
    versions: list[dict[str, str]] = [
        {
            "id": "original",
            "label": "Original",
            "summary": "Your current resume",
            "text": source_resume or "",
        }
    ]
    drafts: dict[str, str] = {"original": source_resume or ""}

    for index, draft in enumerate(resume_drafts, start=1):
        version_id = f"v{index}"
        text = _draft_field(draft, "text")
        versions.append(
            {
                "id": version_id,
                "label": _draft_field(draft, "label") or f"Variant {index}",
                "summary": _draft_field(draft, "summary"),
                "text": text,
            }
        )
        drafts[version_id] = text

    return {"versions": versions, "drafts": drafts}
