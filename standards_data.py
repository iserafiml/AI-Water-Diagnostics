"""
Embedded FAO irrigation water quality guidelines.
Used as fallback context when the knowledge base is empty,
and always included as the base layer in the analysis prompt.

Source: FAO Irrigation and Drainage Paper No. 29, Rev. 1 (1994)
        "Water quality for agriculture" — Ayers & Westcot
"""

FAO_GUIDELINES = """
# FAO Irrigation Water Quality Guidelines (Ayers & Westcot, 1994)

## Electrical Conductivity (EC) — Salinity Hazard
| EC (dS/m)   | Restriction level  | Effect on most crops          |
|-------------|--------------------|-------------------------------|
| < 0.7       | None               | No salinity problems expected |
| 0.7 – 3.0   | Slight to moderate | Yield decrease for salt-sensitive crops |
| > 3.0       | Severe             | Most crops show yield decrease |

## Sodium Adsorption Ratio (SAR) — Soil Permeability Hazard
| SAR         | EC (dS/m) needed   | Risk                          |
|-------------|-------------------|-------------------------------|
| < 3         | Any               | No sodium hazard              |
| 3 – 9       | > 0.2             | Low to medium sodium hazard   |
| 9 – 18      | > 1.3             | High sodium hazard            |
| > 18        | > 2.9             | Very high sodium hazard       |

## pH
- Suitable range for irrigation: 6.5 – 8.4
- < 6.0: Corrosive; check metal pipes and equipment
- > 8.5: High sodium / bicarbonate risk; scaling likely

## Specific Ion Toxicity Thresholds
| Ion          | No problem  | Slight–Moderate | Severe   |
|--------------|-------------|-----------------|----------|
| Sodium (Na)  | < 3 meq/L   | 3 – 9 meq/L     | > 9 meq/L|
| Chloride (Cl)| < 4 meq/L   | 4 – 10 meq/L    | > 10 meq/L|
| Boron (B)    | < 0.7 mg/L  | 0.7 – 3.0 mg/L  | > 3.0 mg/L|

## Bicarbonate / Residual Sodium Carbonate (RSC)
| HCO3 (meq/L) | Risk                          |
|--------------|-------------------------------|
| < 1.25       | No problem                    |
| 1.25 – 2.5   | Slight to moderate            |
| > 2.5        | Severe scaling risk           |

## Langelier Saturation Index (LSI)
| LSI          | Tendency                      |
|--------------|-------------------------------|
| > +0.5       | Strong scale-forming          |
| +0.1 to +0.5 | Slight scale tendency         |
| -0.1 to +0.1 | Balanced (ideal)              |
| -0.1 to -0.5 | Slight corrosive tendency     |
| < -0.5       | Strongly corrosive            |

## Crop Salt Tolerance (ECe threshold — saturation extract)
Sensitive (ECe threshold < 2 dS/m):
  Strawberry 1.0, Carrot 1.0, Onion 1.2, Bean 1.0, Raspberry 1.5

Moderately sensitive (ECe 2–4 dS/m):
  Corn/Maize 1.7, Potato 1.7, Tomato 2.5, Cucumber 2.5, Pepper 1.5,
  Almond 1.5, Citrus 1.7, Avocado 1.5, Blueberry 1.0

Moderately tolerant (ECe 4–8 dS/m):
  Wheat 6.0, Sorghum 6.8, Soybean 5.0, Cotton 7.7, Sunflower 4.8,
  Alfalfa 2.0, Clover 1.5, Grape 1.5

Tolerant (ECe > 8 dS/m):
  Barley 8.0, Sugar beet 7.0, Cotton 7.7, Date palm 4.0

## Total Dissolved Solids (TDS)
| TDS (mg/L)   | Suitability                   |
|--------------|-------------------------------|
| < 450        | Excellent                     |
| 450 – 2000   | Good to fair                  |
| > 2000       | Poor to unacceptable          |

## Nitrogen (NO3-N) in Irrigation Water
- < 5 mg/L: No concern
- 5 – 30 mg/L: Suitable, credit toward fertilizer program
- > 30 mg/L: Excessive; risk of over-fertilisation for nitrogen-sensitive crops
"""

SCENARIO_STANDARDS: dict[str, str] = {
    "Irrigation Water": FAO_GUIDELINES,

    "Spray Tank Mixing": """
## Spray Tank Water Quality Standards
pH optimal 5.5–6.5; >7.0 triggers alkaline hydrolysis of many pesticides.
Bicarbonate (HCO3): <1.5 meq/L (91 ppm); higher levels neutralise glyphosate, 2,4-D, pyrethroids.
Total Hardness: <150 ppm CaCO3 preferred; >300 ppm reduces efficacy of chelated micronutrients and some herbicides.
EC / TDS: <500 mg/L for uniform spray droplet formation; high salt may cause phytotoxicity.
Iron: <0.3 ppm (reacts with chelated pesticides, causes staining on foliage).
Free Chlorine: <1 ppm (oxidises and degrades biological pesticides, e.g. Bt, spinosad).
Temperature: 15–25 °C optimal for dissolution and stability.
""",

    "Post-Harvest Wash": """
## Post-Harvest Wash Water Standards (FDA FSMA / GAP)
Free Chlorine: 1–5 ppm effective sanitising range; >10 ppm risks produce surface damage.
pH: 6.5–7.5 — hypochlorous acid (the active form of chlorine) is most effective in this range.
ORP (Oxidation-Reduction Potential): >650 mV confirms adequate sanitising capacity.
TDS: <500 mg/L preferred; high dissolved solids increase chlorine demand and reduce efficacy.
Iron: <0.3 ppm (increases chlorine demand; may impart off-flavours).
Temperature: wash water should be ≥ produce pulp temperature to prevent pathogen infiltration into tissues.
Turbidity: <5 NTU; high turbidity shields pathogens from chlorine contact.
""",

    "CIP / Industrial": """
## CIP (Cleaning-In-Place) / Industrial Process Water Standards
LSI (Langelier Saturation Index): target −0.5 to 0.0; positive LSI = scale deposition inside equipment.
Total Hardness: <100 ppm CaCO3 ideal for CIP; >300 ppm requires upstream softening.
Silica (SiO2): <10 ppm to prevent amorphous silica scale (extremely difficult to remove chemically).
Iron: <0.3 ppm; iron fouling clogs membranes, heat exchangers, and nozzles.
Manganese: <0.05 ppm; oxidised Mn forms tenacious black deposits.
TDS: <500 mg/L for effective rinsing; residual salts left after drying affect product purity.
pH: 7–9 for alkaline CIP cycles; 2–4 for acid descaling cycles (check compatibility with materials).
""",

    "Livestock": """
## Livestock Drinking Water Standards (USDA / AAFCO / NRC)
TDS:   Cattle & horses <3000 mg/L | Poultry <2860 mg/L | Swine <4290 mg/L | Sheep <5000 mg/L.
EC:    Cattle <5 dS/m | Poultry/Swine <3 dS/m.
pH:    6.5–8.5 for all species.
Nitrate (as NO3): <100 mg/L cattle; <10 mg/L poultry. Nitrate-N: <22 mg/L.
Sulfate (SO4): <1000 mg/L cattle; <500 mg/L poultry (diarrhoea/reduced intake above limits).
Fluoride: <2.0 mg/L (dental and skeletal fluorosis risk above 2 ppm in cattle).
Iron: <0.3 mg/L (palatability; >1.0 mg/L animals may refuse water).
Manganese: <0.05 mg/L.
Chloride: <250 mg/L preferred for poultry; cattle tolerate up to 1000 mg/L.
""",
}


# Compact version used as a retrieval fallback when KB has no relevant content
FAO_SUMMARY_COMPACT = """
FAO thresholds quick reference:
EC: <0.7 none, 0.7-3 moderate, >3 severe restriction.
SAR: <3 safe, 3-9 moderate, 9-18 high, >18 very high sodium hazard.
pH: 6.5-8.4 ideal. Cl: <4 meq/L safe, >10 severe toxicity.
Na: <3 meq/L safe. Boron: <0.7 ppm safe.
LSI: >0.5 scale-forming, <-0.5 corrosive.
Crop ECe thresholds (dS/m): Strawberry 1.0, Tomato 2.5, Corn 1.7,
  Wheat 6.0, Cotton 7.7, Barley 8.0, Citrus 1.7, Avocado 1.5.
"""
