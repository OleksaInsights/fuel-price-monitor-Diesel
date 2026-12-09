"""
brands.py - turns the many spellings of brand names into one clean brand per company,
and gives each brand a category: major / discount / supermarket / independent.

Examples:  "Total", "TotalEnergies", "Total Access"  ->  TotalEnergies (major)
           "REPSOL ALHAMBRA", "REPSOL VIRGEN LLUC"   ->  Repsol (major)
           "AVANTI - Wien Gaussplatz 1"               ->  Avanti (discount)
           "CARREFOUR"                                ->  Carrefour (supermarket)

The rules are checked from top to bottom; the first rule whose keyword appears
in the (lower-case) name wins. Anything not covered becomes "independent".
To change a category or add a brand, edit the RULES list below.
"""

import re

# (keyword to look for, clean brand name, category)
RULES = [
    # --- supermarkets (checked first: "E.Leclerc", "Intermarché" ...) ---
    ("carrefour", "Carrefour", "supermarket"),
    ("alcampo", "Alcampo", "supermarket"),
    ("leclerc", "E.Leclerc", "supermarket"),
    ("intermarch", "Intermarché", "supermarket"),
    ("auchan", "Auchan", "supermarket"),
    ("supeco", "Supeco", "supermarket"),
    ("costco", "Costco", "supermarket"),
    ("kaufland", "Kaufland", "supermarket"),
    ("supermarkt", "Supermarket station", "supermarket"),
    ("hofer", "Hofer", "supermarket"),
    ("système u", "Système U", "supermarket"),
    ("systeme u", "Système U", "supermarket"),
    # --- major oil brands ---
    ("totalenergies", "TotalEnergies", "major"),
    ("total access", "TotalEnergies", "major"),
    (r"\btotal\b", "TotalEnergies", "major"),
    ("aral", "Aral (BP)", "major"),
    (r"\bbp\b", "BP", "major"),
    ("shell", "Shell", "major"),
    ("esso", "Esso", "major"),
    ("repsol", "Repsol", "major"),
    ("moeve", "Moeve (Cepsa)", "major"),
    ("cepsa", "Moeve (Cepsa)", "major"),
    ("galp", "Galp", "major"),
    ("enilive", "Eni", "major"),
    ("agip", "Eni", "major"),
    (r"\beni\b", "Eni", "major"),
    ("avanti", "Avanti (OMV)", "discount"),     # before "omv"
    ("omv", "OMV", "major"),
    (r"\bq8\b", "Q8", "major"),
    ("orlen", "Orlen", "major"),
    ("socar", "SOCAR", "major"),
    # --- discount brands ---
    (r"\bjet\b", "JET", "discount"),
    ("turmöl", "Turmöl", "discount"),
    ("turmol", "Turmöl", "discount"),
    ("diskont", "Diskont (various)", "discount"),
    (r"^disk$", "Diskont (various)", "discount"),
    ("plenergy", "Plenergy", "discount"),
    ("ballenoil", "Ballenoil", "discount"),
    ("petroprix", "Petroprix", "discount"),
    ("low cost repost", "Low Cost Repost", "discount"),
    ("bdmed", "BDMed", "discount"),
    (r"\bhem\b", "HEM", "discount"),
    (r"\bprio\b", "Prio", "discount"),
]

# Germany: "STAR" stations belong to Orlen. (In Spain "Star Petroleum" is a different company.)
COUNTRY_RULES = {"DE": [(r"^star\b", "Orlen", "major")]}

GENERIC = {"", "independent", "indépendant", "petrol station", "sb", "sb tank"}


def clean_brand(raw, country):
    """Return (brand, category) for a raw brand or station name."""
    text = (raw or "").strip()
    low = text.lower()
    if low in GENERIC:
        return None, None
    for pattern, brand, category in COUNTRY_RULES.get(country, []) + RULES:
        if re.search(pattern, low):
            return brand, category
    # Not in our list: keep the name (tidied) as an independent brand.
    tidy = re.sub(r"\s+", " ", text).strip(" -")
    return tidy.title() if tidy.isupper() else tidy, "independent"
