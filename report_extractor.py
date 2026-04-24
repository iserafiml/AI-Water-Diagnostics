"""
Extract structured water quality parameters from any report image or PDF
using Claude's vision capability.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

_EXTRACTION_SYSTEM = """You are an expert water quality analyst.
Your task is to read a water quality laboratory report image and extract all numeric parameters into a structured JSON object.

Return ONLY a valid JSON object with no additional text. Use these exact key names when the parameter is present:
{
  "pH": number,
  "EC": number (dS/m or mS/cm — use dS/m),
  "TDS": number (mg/L),
  "Temperature_F": number (convert °C to °F if needed),
  "Ca_ppm": number,
  "Mg_ppm": number,
  "K_ppm": number,
  "Na_ppm": number,
  "HCO3_CO3_ppm": number (bicarbonate + carbonate as ppm),
  "SO4_ppm": number,
  "Cl_ppm": number,
  "NO3_ppm": number,
  "PO4_ppm": number,
  "Boron_ppm": number,
  "Iron_ppm": number,
  "Manganese_ppm": number,
  "Ca_meqL": number,
  "Mg_meqL": number,
  "Na_meqL": number,
  "K_meqL": number,
  "HCO3_CO3_meqL": number,
  "Cl_meqL": number,
  "SAR": number,
  "Alkalinity_ppm": number,
  "Sample_ID": string,
  "Grower": string,
  "Lab_Name": string,
  "Date_Sampled": string,
  "Date_Analyzed": string
}

Include only keys where values are clearly visible in the report.
If a value is "nd" (not detected) use null.
Do not guess or infer values not shown in the report."""


def extract(file_path: str | Path, api_key: str) -> dict:
    """
    Extract water quality parameters from a PDF or image file.
    Returns a dict of parameter keys to values, or {"error": "..."} on failure.
    """
    import anthropic

    fp = Path(file_path)
    if not fp.exists():
        return {"error": f"File not found: {fp}"}

    client = anthropic.Anthropic(api_key=api_key)

    try:
        img_b64, media_type = _to_base64_image(fp)
    except Exception as exc:
        return {"error": f"Could not read file: {exc}"}

    try:
        response = client.messages.create(
            model="claude-opus-4-7",
            max_tokens=1024,
            system=[
                {
                    "type": "text",
                    "text": _EXTRACTION_SYSTEM,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": media_type,
                                "data": img_b64,
                            },
                        },
                        {
                            "type": "text",
                            "text": "Extract all water quality parameters from this report as JSON.",
                        },
                    ],
                }
            ],
        )
        raw = response.content[0].text.strip()
        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())

    except json.JSONDecodeError as exc:
        return {"error": f"JSON parse failed: {exc}"}
    except Exception as exc:
        return {"error": str(exc)}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _to_base64_image(fp: Path) -> tuple[str, str]:
    """Return (base64_string, media_type). Converts PDF page 0 to PNG if needed."""
    suffix = fp.suffix.lower()

    if suffix == ".pdf":
        try:
            import fitz
            doc = fitz.open(str(fp))
            page = doc[0]
            mat = fitz.Matrix(2.0, 2.0)   # 2× scale for clarity
            pix = page.get_pixmap(matrix=mat)
            img_bytes = pix.tobytes("png")
            doc.close()
            return base64.standard_b64encode(img_bytes).decode(), "image/png"
        except ImportError:
            raise RuntimeError("pymupdf not installed — cannot convert PDF to image")

    media_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                 ".png": "image/png", ".gif": "image/gif",
                 ".webp": "image/webp"}
    media_type = media_map.get(suffix, "image/png")
    data = fp.read_bytes()
    return base64.standard_b64encode(data).decode(), media_type
