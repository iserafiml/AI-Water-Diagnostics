"""
Analyze water quality data using Claude, augmented with RAG knowledge base.
Supports multiple application scenarios with scenario-specific standards and prompts.
"""

from __future__ import annotations

import knowledge_base
from standards_data import SCENARIO_STANDARDS, FAO_GUIDELINES, FAO_SUMMARY_COMPACT

# ---------------------------------------------------------------------------
# Scenario-specific output sections
# ---------------------------------------------------------------------------

_SCENARIO_SECTIONS: dict[str, str] = {
    "Irrigation Water": """\
## Water Quality Summary
Brief overall assessment (2–3 sentences). State the most critical issues.

## Key Parameters at a Glance
Table: Parameter | Value | Status (OK / Caution / Critical)
Include: pH, EC, SAR, Na, Cl, HCO3, Boron if present.

## Crop Suitability
List suitable crops (✅), marginal crops (⚠️), unsuitable crops (❌).
Group by category: vegetables, fruits, field crops, ornamentals.

## Treatment Recommendations
For each issue: problem → recommended treatment → target level after treatment.

## Product Recommendations
(Only if product info is in knowledge base excerpts.)

## References
List any knowledge base documents cited.""",

    "Spray Tank Mixing": """\
## Water Quality Summary
Overall suitability for pesticide mixing (2–3 sentences).

## Key Parameters at a Glance
Table: Parameter | Value | Status (OK / Caution / Critical)
Include: pH, EC, Bicarbonate (meq/L), Total Hardness, Iron, Free Chlorine.

## Pesticide Compatibility Risks
Specific risks identified (alkaline hydrolysis, antagonism, precipitation).
For each risk: parameter causing it, affected pesticide classes, severity.

## pH & Buffer Capacity Assessment
Current pH risk level. Recommend acidulant dose if needed (e.g. citric acid, phosphoric acid).
Target: pH 5.5–6.5 in tank after buffering.

## Bicarbonate Hazard
Risk to herbicide/insecticide efficacy. Recommend ammonium sulfate or buffering agent if HCO3 > 1.5 meq/L.

## Treatment Recommendations
Prioritised corrective actions before mixing.

## Product Recommendations
(Only if product info is in knowledge base excerpts.)

## References
List any knowledge base documents cited.""",

    "Post-Harvest Wash": """\
## Water Quality Summary
Overall suitability for produce washing and sanitising (2–3 sentences).

## Key Parameters at a Glance
Table: Parameter | Value | Status (OK / Caution / Critical)
Include: pH, Free Chlorine, ORP, TDS, Iron, Turbidity.

## Sanitiser Efficacy Assessment
Evaluate chlorine / ORP effectiveness. State whether FDA FSMA thresholds are met.

## Microbial Risk Indicators
Flag any parameters that increase pathogen survival risk.

## FDA / GAP Compliance Notes
List specific FSMA or Good Agricultural Practices requirements met or not met.

## Treatment Recommendations
Actions to achieve or maintain safe wash water quality.

## Product Recommendations
(Only if product info is in knowledge base excerpts.)

## References
List any knowledge base documents cited.""",

    "CIP / Industrial": """\
## Water Quality Summary
Overall suitability for CIP / industrial process use (2–3 sentences).

## Key Parameters at a Glance
Table: Parameter | Value | Status (OK / Caution / Critical)
Include: pH, LSI, Total Hardness, Silica, Iron, Manganese, TDS.

## Scale & Fouling Risk Analysis
Detailed LSI interpretation. Predict which salts are likely to precipitate (CaCO3, silica, iron oxide).

## Corrosion Risk
Assess corrosive tendency based on LSI and pH. Note material compatibility concerns.

## Pre-Treatment Recommendations
Prioritised treatments: softening, anti-scalant dosing, filtration, pH adjustment.
For each: target parameter after treatment.

## Product Recommendations
(Only if product info is in knowledge base excerpts.)

## References
List any knowledge base documents cited.""",

    "Livestock": """\
## Water Quality Summary
Overall suitability for livestock drinking water (2–3 sentences).

## Key Parameters at a Glance
Table: Parameter | Value | Status (OK / Caution / Critical)
Include: TDS, pH, Nitrate, Sulfate, Fluoride, Iron, Manganese, EC.

## Species Suitability
Assess suitability per species:
- Cattle / Horses
- Poultry
- Swine
- Sheep / Goats
Use ✅ Safe, ⚠️ Marginal, ❌ Unsafe.

## Toxicity & Health Risk Assessment
Flag parameters exceeding safe limits and their known health effects on livestock.

## Palatability Assessment
Parameters affecting voluntary water intake (Iron, Sulfate, TDS).

## Treatment Recommendations
Prioritised actions. For each: issue → treatment → target level.

## Product Recommendations
(Only if product info is in knowledge base excerpts.)

## References
List any knowledge base documents cited.""",
}


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def analyze(water_data: dict, api_key: str,
            scenario: str = "Irrigation Water") -> str:
    """
    Analyse water quality data with scenario-aware standards and RAG context.
    Returns Markdown-formatted analysis string.
    """
    import anthropic

    client = anthropic.Anthropic(api_key=api_key)

    standards_text = SCENARIO_STANDARDS.get(scenario, FAO_GUIDELINES)
    sections_template = _SCENARIO_SECTIONS.get(
        scenario, _SCENARIO_SECTIONS["Irrigation Water"])

    system_text = (
        f"You are an expert water quality consultant specialising in the '{scenario}' application.\n\n"
        "Your analysis must be practical, specific, and directly actionable.\n"
        "Always cite the exact parameter value when flagging an issue.\n"
        "When knowledge base excerpts are provided, use them to support recommendations.\n\n"
        f"Reference standards for {scenario}:\n\n{standards_text}"
    )

    data_str = _format_data(water_data)
    query = f"{scenario} water quality: {data_str[:300]}"
    chunks = knowledge_base.retrieve(query, scenario=scenario, n_results=6)

    if chunks:
        kb_section = "Knowledge base excerpts:\n\n" + "\n\n---\n\n".join(chunks)
    else:
        kb_section = (
            "(No custom knowledge base documents indexed — using embedded standards only.)\n\n"
            + FAO_SUMMARY_COMPACT
        )

    prompt = (
        f"Analyse the following water quality data for the '{scenario}' application.\n"
        f"Produce a professional report using exactly these sections:\n\n"
        f"{sections_template}\n\n"
        f"---\nWater quality data:\n{data_str}\n\n"
        f"---\n{kb_section}"
    )

    response = client.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=2048,
        system=[{"type": "text", "text": system_text,
                 "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": prompt}],
    )
    return response.content[0].text


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _format_data(data: dict) -> str:
    order = [
        "Sample_ID", "Grower", "Lab_Name", "Date_Sampled", "Date_Analyzed",
        "pH", "EC", "TDS", "Temperature_F", "Alkalinity_ppm",
        "Ca_ppm", "Mg_ppm", "K_ppm", "Na_ppm",
        "HCO3_CO3_ppm", "SO4_ppm", "Cl_ppm", "NO3_ppm", "PO4_ppm",
        "Boron_ppm", "Iron_ppm", "Manganese_ppm", "Fluoride_ppm",
        "Free_Cl_ppm", "ORP_mV", "Turbidity_NTU",
        "Hardness_ppm", "Silica_ppm", "Nitrate_N_ppm",
        "Ca_meqL", "Mg_meqL", "K_meqL", "Na_meqL", "HCO3_CO3_meqL",
        "Cl_meqL", "SO4_meqL", "NO3_meqL",
        "SAR", "Adjusted_SAR", "pHc", "LSI", "LSI_status",
    ]
    lines = []
    shown = set()
    for k in order:
        if k in data and data[k] not in (None, "", "nd"):
            lines.append(f"{k}: {data[k]}")
            shown.add(k)
    for k, v in data.items():
        if k not in shown and not k.startswith("_") and v not in (None, "", "nd"):
            lines.append(f"{k}: {v}")
    return "\n".join(lines)
