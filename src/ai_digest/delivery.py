from __future__ import annotations

import json
from pathlib import Path

from ai_digest.models import Digest


def write_delivery_artifacts(
    output_path: Path, html: str, digest: Digest, *, delivered: bool
) -> None:
    """Atomically write HTML and the Knowledge Delivery metadata sidecar."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    metadata = {
        "schemaVersion": 1,
        "date": digest.generated_at.strftime("%Y-%m-%d"),
        "title": f"AI 开发者日报 · {digest.date_label}",
        "generatedAt": digest.generated_at.isoformat(),
        "itemCount": len(digest.items),
        "delivered": delivered,
        "summary": digest.intro,
    }
    metadata_path = output_path.with_suffix(".meta.json")
    html_temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    metadata_temporary = metadata_path.with_suffix(metadata_path.suffix + ".tmp")
    html_temporary.write_text(html, encoding="utf-8")
    metadata_temporary.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    html_temporary.replace(output_path)
    metadata_temporary.replace(metadata_path)
