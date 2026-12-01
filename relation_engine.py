"""Evidence-aware relation maps and scientific alias normalization for Fungal Dye Lab.

This module changes post-NER processing only. It does not modify or retrain spaCy models.
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict

_SENTENCE_PIPELINE = None


def normalize(value: str) -> str:
    value = unicodedata.normalize("NFKC", str(value or ""))
    return " ".join(value.split()).strip().casefold()


def compact_alias(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", normalize(value))


# High-confidence dye abbreviations observed in the user's 298-article export.
# Ambiguous acronyms are mapped only when they are standard in this corpus/domain.
DYE_ALIASES = {
    "rbbr": "Remazol Brilliant Blue R",
    "rbb": "Remazol Brilliant Blue R",
    "remazol brilliant blue": "Remazol Brilliant Blue R",
    "rimazol brilliant blue r": "Remazol Brilliant Blue R",
    "mg": "Malachite Green",
    "rb5": "Reactive Black 5",
    "ao7": "Acid Orange 7",
    "ao-7": "Acid Orange 7",
    "cv": "Crystal Violet",
    "cr": "Congo Red",
    "mb": "Methylene Blue",
    "og": "Orange G",
    "mo": "Methyl Orange",
    "ar1": "Acid Red 1",
    "ebt": "Eriochrome Black T",
    "nr": "Neutral Red",
    "mb9": "Mordant Blue 9",
    "ic": "Indigo Carmine",
    "rb19": "Reactive Blue 19",
    "ro16": "Reactive Orange 16",
    "ro-16": "Reactive Orange 16",
    "rb4": "Reactive Blue 4",
    "o ii": "Orange II",
    "oii": "Orange II",
    "nbb": "Naphthol Blue Black",
    "ab25": "Acid Blue 25",
    "ab113": "Acid Blue 113",
    "rr120": "Reactive Red 120",
    "acg": "Alizarin Cyanin Green",
    "poly r478": "Poly R-478",
    "poly r-478": "Poly R-478",
    "crystal voilet": "Crystal Violet",
    "poly r": "Poly R-478",
    "relative black 5": "Reactive Black 5",
}

DYE_CANONICAL_NAMES = {
    "remazol brilliant blue r": "Remazol Brilliant Blue R",
    "remazol brilliant blue r.": "Remazol Brilliant Blue R",
    "remazol brilliant blue": "Remazol Brilliant Blue R",
    "rimazol brilliant blue r": "Remazol Brilliant Blue R",
    "malachite green": "Malachite Green",
    "reactive black 5": "Reactive Black 5",
    "acid orange 7": "Acid Orange 7",
    "crystal violet": "Crystal Violet",
    "crystal voilet": "Crystal Violet",
    "methylene blue": "Methylene Blue",
    "congo red": "Congo Red",
    "orange g": "Orange G",
    "methyl orange": "Methyl Orange",
    "acid red 1": "Acid Red 1",
    "eriochrome black t": "Eriochrome Black T",
    "neutral red": "Neutral Red",
    "mordant blue 9": "Mordant Blue 9",
    "indigo carmine": "Indigo Carmine",
    "reactive blue 19": "Reactive Blue 19",
    "reactive orange 16": "Reactive Orange 16",
    "reactive blue 4": "Reactive Blue 4",
    "orange ii": "Orange II",
    "naphthol blue black": "Naphthol Blue Black",
    "acid blue 25": "Acid Blue 25",
    "acid blue 113": "Acid Blue 113",
    "reactive red 120": "Reactive Red 120",
    "alizarin cyanin green": "Alizarin Cyanin Green",
    "poly r-478": "Poly R-478",
    "poly r478": "Poly R-478",
    "bromophenol blue": "Bromophenol Blue",
    "coomassie brilliant blue": "Coomassie Brilliant Blue",
    "commassie brilliant blue": "Coomassie Brilliant Blue",
    "azure b": "Azure B",
    "aniline blue": "Aniline Blue",
    "poly-r 478": "Poly R-478",
    "poly r": "Poly R-478",
    "relative black 5": "Reactive Black 5",
    "triphenylmethane crystal violet": "Crystal Violet",
    "crystal violet dye": "Crystal Violet",
    "methylene blue more": "Methylene Blue",
    "bromocresol green dye": "Bromocresol Green",
    "malachite green dye": "Malachite Green",
    "congo red dye": "Congo Red",
    "alizarin red": "Alizarin Red",
    "reactive blue 5": "Reactive Blue 5",
    "anthraquinone-blue": "Anthraquinone Blue",
    "anthraquinone blue": "Anthraquinone Blue",
    "acid blue 45": "Acid Blue 45",
    "acid red 27": "Acid Red 27",
    "methyl red": "Methyl Red",
    "methyl green": "Methyl Green",
    "phenol red": "Phenol Red",
    "cresol red": "Cresol Red",
    "sirius blue": "Sirius Blue",
    "sirius red": "Sirius Red",
    "orange 2": "Orange 2",
    "reactive orange": "Reactive Orange",
    "reactive blue": "Reactive Blue",
    "acid blue 62": "Acid Blue 62",
    "acid blue 129": "Acid Blue 129",
    "acid orange 52": "Acid Orange 52",
    "acid black 175": "Acid Black 175",
    "acid black 194": "Acid Black 194",
    "acid red 114": "Acid Red 114",
    "acid violet 7": "Acid Violet 7",
    "brilliant blue r": "Brilliant Blue R",
    "remazol blue rr": "Remazol Blue RR",
}

TRAILING_CONTEXT_WORDS = {
    "was", "were", "is", "are", "to", "and", "or", "the", "of", "with",
    "in", "by", "for", "from", "which", "that", "this", "as", "at", "using",
    "more", "showed", "shows", "produced", "increased", "compared", "despite",
    "gene", "growth", "genome", "strains", "strain", "isolates", "isolate",
    "synthetized", "synthesized", "expressed", "containing", "including",
}


def clean_entity_text(value):
    text = " ".join(str(value or "").split()).strip().strip(" \t\r\n.,;:()[]{}\"'")
    words = text.split()
    while words and words[-1].casefold().strip(".,;:()[]{}\"'") in TRAILING_CONTEXT_WORDS:
        words.pop()
    return " ".join(words).strip(" \t\r\n.,;:()[]{}\"'")


ENZYME_ALIASES = {
    "lip": "Lignin peroxidase",
    "mnp": "Manganese peroxidase",
    "vp": "Versatile peroxidase",
    "dyp": "Dye-decolorizing peroxidase",
    "dyps": "Dye-decolorizing peroxidase",
    "lac": "Laccase",
    "lacc": "Laccase",
    "lacase": "Laccase",
    "laccases": "Laccase",
    "manganese peroxidase": "Manganese peroxidase",
    "mn-peroxidase": "Manganese peroxidase",
    "manganês peroxidase": "Manganese peroxidase",
    "lignina peroxidase": "Lignin peroxidase",
    "lcc": "Laccase",
    "lcc1": "Laccase",
    "lac1": "Laccase",
    "lac2": "Laccase",
    "laci": "Laccase",
    "lacii": "Laccase",
    "laciiib": "Laccase",
    "lac-b": "Laccase",
    "lac-en3-1": "Laccase",
    "lac-pam": "Laccase",
    "tvlac": "Laccase",
    "mn-tvlac": "Laccase",
    "mnps": "Manganese peroxidase",
    "mn-peroxidases": "Manganese peroxidase",
    "manganese peroxidases": "Manganese peroxidase",
    "manganese-dependent peroxidase": "Manganese peroxidase",
    "manganese-dependent peroxidases": "Manganese peroxidase",
    "dye-decolorizing peroxidases": "Dye-decolorizing peroxidase",
    "dye-decolourising peroxidase": "Dye-decolorizing peroxidase",
    "dye-decolourising peroxidases": "Dye-decolorizing peroxidase",
    "tvlip": "Lignin peroxidase",
    "ppulip": "Lignin peroxidase",
    "lipg": "Lignin peroxidase",
    "aaos": "Aryl-alcohol oxidase",
    "aao": "Aryl-alcohol oxidase",
    "aa2 peroxidases": "Auxiliary activity family 2 peroxidases",
    "dyp-au10": "Dye-decolorizing peroxidase",
    "mnp-pc": "Manganese peroxidase",
    "mnp-tra-48424": "Manganese peroxidase",
    "mn-dependent peroxidase": "Manganese peroxidase",
    "mn-dependent peroxidases": "Manganese peroxidase",
    "mn-independent peroxidase": "Manganese-independent peroxidase",
    "mip": "Manganese-independent peroxidase",
    "mangan peroxidase": "Manganese peroxidase",
    "manganese-peroxidase": "Manganese peroxidase",
    "lignin peroxidase": "Lignin peroxidase",
    "lignin peroxidases": "Lignin peroxidase",
    "ligninolytic peroxidase": "Lignin peroxidase",
    "laccase": "Laccase",
    "laccases": "Laccase",
    "oxidases": "Oxidase",
    "peroxidases": "Peroxidase",
    "dye-decolorizing peroxidase": "Dye-decolorizing peroxidase",
    "dye-decolorizing peroxidases": "Dye-decolorizing peroxidase",
    "manganese-independent peroxidase": "Manganese-independent peroxidase",
    "tpl": "Laccase",
    "tsl": "Laccase",
    "mnppc": "Manganese peroxidase",
    "mnp pc": "Manganese peroxidase",
    "versatile peroxidases": "Versatile peroxidase",
}

ENZYME_CANONICAL_NAMES = {
    "laccase": "Laccase", "laccases": "Laccase",
    "lignin peroxidase": "Lignin peroxidase", "lignin peroxidases": "Lignin peroxidase",
    "manganese peroxidase": "Manganese peroxidase", "manganese peroxidases": "Manganese peroxidase",
    "manganese-independent peroxidase": "Manganese-independent peroxidase",
    "manganese-dependent peroxidase": "Manganese peroxidase",
    "dye-decolorizing peroxidase": "Dye-decolorizing peroxidase",
    "dye-decolorizing peroxidases": "Dye-decolorizing peroxidase",
    "versatile peroxidase": "Versatile peroxidase", "versatile peroxidases": "Versatile peroxidase",
    "oxidase": "Oxidase", "oxidases": "Oxidase",
    "peroxidase": "Peroxidase", "peroxidases": "Peroxidase",
    "alcohol oxidase": "Alcohol oxidase",
    "aryl-alcohol oxidase": "Aryl-alcohol oxidase",
    "horseradish peroxidase": "Horseradish peroxidase",
    "cytochrome p450": "Cytochrome P450",
    "azoreductase": "Azoreductase", "cellulase": "Cellulase",
    "xylanase": "Xylanase", "pectinase": "Pectinase",
}


# Only obvious non-target labels are suppressed from relationship graphs.
# Raw NER output remains unchanged and visible in the article explorer.
ENZYME_FALSE_POSITIVES = {
    "release", "activity", "expression", "production", "degradation",
    "decolorization", "decolourization", "removal", "treatment", "efficiency",
    "fungus", "fungi", "organism", "strain", "dye", "enzyme", "protein",
    "mn", "manganese", "apply", "lagergren", "main peroxidase", "total peroxidase",
    "related peroxidase", "cellulose-degrading", "dye-degrading enzymes",
    "dye-decolorizing isolates", "azo-type dyes", "dye-decolorizing activity of the culture",
    "dye bb", "dye poly r-478", "dye rbbr", "dye-decolorizing", "g vss-1 d-1",
    "-peroxidase", "anthrachinonic", "grey", "smf", "500-700 mg l-1",
    "manganese-independent", "dye-decolorizing", "mn-independent", "tv laccase", "tv laccases",
}

KNOWN_FUNGAL_GENERA = {
    "abortiporus", "coriolus", "trametes", "pleurotus", "phanerochaete",
    "ganoderma", "funalia", "phlebia", "inonotus", "irpex", "lentinus",
    "panellus", "fomes", "cerrena", "dichomitus", "ceriporia", "bjerkandera",
    "polyporus", "schizophyllum", "talaromyces", "aspergillus", "penicillium",
    "streptomyces", "saccharomyces", "fusarium", "microporus", "pycnoporus",
    "dichomitus", "cyathus", "ischnoderma", "ceriporiopsis", "physisporinus",
    "oudemansiella", "lenzites", "sclerotium", "mycetinis", "moniliophthora",
    "yarrowia", "issatchenkia", "geotrichum", "diplodia", "thanatephorus",
    "pichia", "rhodococcus", "brevibacillus", "bacillus", "pseudomonas",
    "shewanella", "vibrio", "aliivibrio", "microcystis", "chlorella",
}

NON_MICROBIAL_GENERA = {"drosophila", "eucalyptus", "sepia"}
ORGANISM_NON_SPECIES_WORDS = {
    "laccase", "lip", "mnp", "peroxidase", "oxidase", "enzyme", "enzymes",
    "gene", "genes", "growth", "produced", "produce", "showed", "shows",
    "increased", "increase", "strains", "strain", "isolates", "isolate",
    "compared", "synthetized", "synthesized", "genome", "activity", "vp1",
    "despite", "expressed", "expression", "culture", "cultures", "biomass",
    "laccases", "peroxidases", "oxidases",
}

TAXON_BINOMIAL = re.compile(r"^([A-Z][a-z-]{2,})\s+([a-z][a-z-]{2,})$")
SHORT_TAXON = re.compile(r"^([A-Z])\.\s*([a-z][a-z-]{2,})$")
GENUS_SP = re.compile(r"^([A-Z][a-z-]{2,})\s+sp\.?\s*\d*$", re.I)
ACRONYM = re.compile(r"^[A-Z][A-Z0-9-]{1,8}$")
MIXED_ABBREVIATION = re.compile(r"^(?=.{2,7}$)(?=.*[A-Za-z])(?=.*\d)[A-Za-z0-9-]+$")


def _looks_like_unexpanded_abbreviation(value: str) -> bool:
    value = str(value or "").strip()
    compact = re.sub(r"[^A-Za-z0-9-]+", "", value)
    mixed_case_code = bool(re.fullmatch(r"(?=.{2,10}$)(?=.*[A-Z].*[A-Z])[A-Za-z0-9-]+", value))
    return bool(ACRONYM.fullmatch(value) or MIXED_ABBREVIATION.fullmatch(compact) or mixed_case_code)


DYE_FALSE_POSITIVE_EXACT = {
    "%c", "c.i.", "c.i", "r3 = 12.9 days", "paranaguá estuarine",
    "aroclor 1150", "bod 44,400 mg o2 l-1", "eucalyptus globulus", "sepia officinalis",
    "drosophila melanogaster",
}



def _is_concentration_measurement(value: str) -> bool:
    """Return True for numeric concentration expressions, never for taxon names.

    This is a defensive guard for NER false positives such as '= 87 μM'
    being tagged as ORGANISM or STRAIN. Enzyme activity units (U/L, U/mL)
    are intentionally not treated as concentrations.
    """
    text = clean_entity_text(value)
    if not text:
        return False
    number = r"\d+(?:[.,]\d+)?(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?"
    unit = (
        r"(?:mM|nM|pM|[µμu]?M|"
        r"(?:m?mol|[µμu]mol|nmol)\s*(?:/\s*L|·\s*L|L\s*[-−–]?\s*1)|"
        r"(?:mg|g|[µμu]g|ug|ng)\s*(?:/\s*(?:mL|ml|L|l)|(?:mL|ml|L|l)\s*[-−–]?\s*1))"
    )
    pattern = re.compile(
        rf"^\s*(?:(?:Km|Ki|Kd|Kcat|Vmax|IC50|EC50)\s*=\s*)?"
        rf"[=<>~≤≥]?\s*{number}\s*{unit}\s*$",
        re.I,
    )
    return bool(pattern.fullmatch(text))


def _clean_organism_candidate(value: str):
    """Trim NER boundary spillover and suppress obvious non-taxonomic spans."""
    text = clean_entity_text(value)
    if not text:
        return None
    words = text.split()
    if not words:
        return None

    # Genus + species abbreviation or full binomial: retain the taxon, not
    # following prose accidentally included by a boundary error.
    if len(words) >= 2:
        first_two = " ".join(words[:2])
        first_token = words[0].strip(".,;:")
        second_token = words[1].casefold().rstrip(".,;:()")
        if (_looks_like_unexpanded_abbreviation(first_token) and second_token in ORGANISM_NON_SPECIES_WORDS):
            return None
        short = SHORT_TAXON.fullmatch(first_two)
        binomial = TAXON_BINOMIAL.fullmatch(first_two)
        genus_sp = GENUS_SP.fullmatch(first_two)
        if short or binomial or genus_sp:
            second = words[1].casefold().rstrip(".")
            if second in ORGANISM_NON_SPECIES_WORDS:
                return None
            genus_name = words[0].casefold()
            if genus_name in NON_MICROBIAL_GENERA:
                return None
            if genus_sp:
                return f"{words[0]} sp."
            return first_two

        genus = words[0].casefold().rstrip(".")
        second = words[1].casefold().rstrip(".,;:()")
        if genus in KNOWN_FUNGAL_GENERA and second in {"isolates", "isolate", "strains", "strain"}:
            return words[0]
        if genus in KNOWN_FUNGAL_GENERA and second in ORGANISM_NON_SPECIES_WORDS:
            return None

    # A known genus alone is a valid genus-level mention. Generic acronym-only
    # tokens such as ATCC, TV, DB or isolated initials are not organism names.
    if len(words) == 1 and words[0].casefold().rstrip(".") in KNOWN_FUNGAL_GENERA:
        return words[0].rstrip(".")
    if len(words) == 1 and (words[0].casefold() in {"day", "anthraquinonic", "atcc", "db", "pe"} or _looks_like_unexpanded_abbreviation(words[0])):
        return None

    # Preserve strain-like identifiers only when NER explicitly labels them STRAIN.
    if re.fullmatch(r"(?:ATCC|DSM|CBS|BAFC)\s*\d+", text, re.I):
        return None
    if re.fullmatch(r"[A-Z0-9-]{2,10}", text):
        return None
    if any(word.casefold().strip(".,;:") in ORGANISM_NON_SPECIES_WORDS for word in words[2:]):
        # If the taxon starts with a valid binomial, the first two words above
        # would already have been retained. Other long spillover is suppressed.
        return None
    return text


def _looks_like_false_dye(value: str) -> bool:
    text = normalize(value)
    if text in DYE_FALSE_POSITIVE_EXACT:
        return True
    if re.search(r"\b(?:BOD|COD)\s*[=:]?\s*\d", value, re.I):
        return True
    if re.search(r"\b\d+(?:[.,]\d+)?\s*(?:mg|g|µg|ug)\s*(?:O2|L-?1|/L)\b", value, re.I):
        return True
    if re.fullmatch(r"[<>~≤≥]?\s*%?\s*[A-Za-z]?%?", text):
        return True
    if re.fullmatch(r"R\d+\s*=.*", value.strip(), re.I):
        return True
    if re.fullmatch(r"\d+(?:[.,]\d+)?(?:[-–]\d+(?:[.,]\d+)?)?\s*(?:mg|g|µg|ug)\s*L-?1", value, re.I):
        return True
    if text.startswith("c.i") and len(text) <= 5:
        return True
    return False


def _defined_aliases(text: str, names_by_label: dict) -> dict:
    """Extract acronym definitions only when both forms are NER mentions.

    Examples: ``Remazol Brilliant Blue R (RBBR)`` and ``RBBR
    (Remazol Brilliant Blue R)``. This prevents guessing expansions from an
    acronym alone and keeps figure/table abbreviations out of graph labels.
    """
    text = str(text or "")
    result = defaultdict(lambda: defaultdict(set))
    if not text:
        return result

    for label, raw_names in names_by_label.items():
        names = sorted({clean_entity_text(n) for n in raw_names if clean_entity_text(n)},
                       key=lambda x: (-len(x), x.casefold()))
        normalized_names = {normalize(n): n for n in names}
        for full in names:
            # Full name followed by an acronym in parentheses.
            pattern = re.compile(
                rf"(?<![\w]){re.escape(full)}\s*\(\s*([A-Z][A-Za-z0-9-]{{1,11}})\s*\)",
                re.I,
            )
            for match in pattern.finditer(text):
                acronym = match.group(1).strip()
                if normalize(acronym) in {normalize(n) for n in names}:
                    result[label][normalize(acronym)].add(full)
                    result[label][compact_alias(acronym)].add(full)

            # Acronym followed by the expanded form in parentheses.
            reverse = re.compile(
                rf"(?<![\w])([A-Z][A-Za-z0-9-]{{1,11}})\s*\(\s*{re.escape(full)}\s*\)",
                re.I,
            )
            for match in reverse.finditer(text):
                acronym = match.group(1).strip()
                if normalize(acronym) in {normalize(n) for n in names}:
                    result[label][normalize(acronym)].add(full)
                    result[label][compact_alias(acronym)].add(full)

    # If one abbreviation was explicitly defined as two different names in
    # the same article, discard it rather than creating a false merge.
    return {
        label: {alias: next(iter(values)) for alias, values in aliases.items() if len(values) == 1}
        for label, aliases in result.items()
    }


def _article_indexes(job):
    article_text = {}
    sentence_texts = defaultdict(list)
    for article in job.get("articles", []):
        pmid = str(article.get("pmid", ""))
        article_text[pmid] = " ".join([
            str(article.get("title", "") or ""),
            str(article.get("abstract", "") or ""),
        ])
    names = defaultdict(lambda: defaultdict(set))
    for ent in job.get("entities", []):
        pmid = str(ent.get("PMID", ""))
        label = str(ent.get("Label", "")).upper()
        name = clean_entity_text(ent.get("Entity", ""))
        if pmid and label and name:
            names[pmid][label].add(name)
            sentence = str(ent.get("Sentence", "") or "").strip()
            if sentence and sentence not in sentence_texts[pmid]:
                sentence_texts[pmid].append(sentence)
    # Imported/exported entity tables may not carry the complete abstract.
    # Sentence evidence is still enough to resolve explicit acronym definitions.
    for pmid, sentences in sentence_texts.items():
        if not article_text.get(pmid, "").strip():
            article_text[pmid] = " ".join(sentences)
    aliases = {}
    for pmid, text in article_text.items():
        aliases[pmid] = _defined_aliases(text, names.get(pmid, {}))
    # Corpus-level expansion is permitted only when an acronym has one unique
    # expansion across all articles. Article-local definitions always take
    # precedence; conflicting corpus definitions are intentionally discarded.
    global_candidates = defaultdict(lambda: defaultdict(dict))
    for pmid_aliases in aliases.values():
        for label, mapping in pmid_aliases.items():
            for alias, full in mapping.items():
                global_candidates[label][alias][normalize(full)] = full
    global_aliases = {
        label: {alias: next(iter(values.values())) for alias, values in mapping.items() if len(values) == 1}
        for label, mapping in global_candidates.items()
    }
    return article_text, names, aliases, global_aliases


def _split_abstract_sentences(text):
    """Split abstracts with spaCy's lightweight sentencizer when available.

    The NER pipeline uses spaCy sentence boundaries too. Reusing the same
    sentencizer lets relation windows include intervening sentences that do
    not themselves contain a recognized entity.
    """
    global _SENTENCE_PIPELINE
    text = str(text or "").strip()
    if not text:
        return []
    try:
        if _SENTENCE_PIPELINE is None:
            import spacy
            _SENTENCE_PIPELINE = spacy.blank("en")
            _SENTENCE_PIPELINE.add_pipe("sentencizer")
        return [sent.text.strip() for sent in _SENTENCE_PIPELINE(text).sents if sent.text.strip()]
    except Exception:
        # Conservative fallback for environments where spaCy is unavailable.
        return [part.strip() for part in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", text) if part.strip()]


def _resolve_organism_short_name(name, same_article_names):
    match = SHORT_TAXON.match(name.strip())
    if not match:
        return None
    initial, species = match.groups()
    candidates = []
    for full in same_article_names:
        taxon = TAXON_BINOMIAL.match(full.strip())
        if taxon and taxon.group(1)[0] == initial and taxon.group(2).casefold() == species.casefold():
            candidates.append(full)
    if len(candidates) == 1:
        return candidates[0]
    # If the article gives a full genus elsewhere, expand the abbreviated genus
    # while preserving the species. Do not guess from an initial alone.
    genera = {m.group(1) for full in same_article_names if (m := TAXON_BINOMIAL.match(full.strip()))}
    matching_genera = [g for g in genera if g[0] == initial]
    if len(matching_genera) == 1:
        return f"{matching_genera[0]} {species}"
    return None


def _is_fungal_binomial(name):
    value = clean_entity_text(name)
    match = TAXON_BINOMIAL.match(value)
    if match:
        genus = match.group(1).casefold()
        return genus in KNOWN_FUNGAL_GENERA or genus in {"aliivibrio", "vibrio", "bacillus", "brevibacillus", "pseudomonas", "shewanella", "microcystis", "chlorella", "rhodococcus", "yarrowia", "issatchenkia", "geotrichum", "pichia"}
    genus_sp = GENUS_SP.match(value)
    return bool(genus_sp and genus_sp.group(1).casefold() in KNOWN_FUNGAL_GENERA)


def _looks_like_non_dye(name):
    value = name.strip()
    if not value:
        return True
    if re.search(r"\b(?:pH|U\s*/\s*mL|IU|mg\s*/\s*L|g\s*/\s*L)\b", value, re.I):
        return True
    if re.fullmatch(r"[<>~≤≥]?\s*\d+(?:[.,]\d+)?(?:\s*[%°])?", value):
        return True
    if re.fullmatch(r"\d+(?:[.,]\d+)?\s*(?:U/?|IU(?:\.L-?1)?|mg/?L|g/?L)", value, re.I):
        return True
    if _is_fungal_binomial(value):
        return True
    return False


def canonicalize(label: str, name: str, pmid: str = "", job=None, indexes=None):
    """Return (canonical display, raw name, resolved_alias, effective_label).

    Unknown acronym-only names are intentionally omitted from graph nodes so the
    chart does not become a list of unexplained abbreviations. They remain in raw
    article-level NER output and CSV exports.
    """
    label = str(label or "").upper()
    raw = clean_entity_text(name)
    if label in {"ORGANISM", "STRAIN"} and _is_concentration_measurement(raw):
        return None, raw, False, label
    if label in {"ORGANISM", "STRAIN"}:
        cleaned_taxon = _clean_organism_candidate(raw) if label == "ORGANISM" else raw
        if cleaned_taxon is None:
            return None, raw, False, label
        raw = cleaned_taxon
    if not raw:
        return None, raw, False, label

    if indexes is None:
        indexes = _article_indexes(job or {"articles": [], "entities": []})
    _, names, article_aliases, global_aliases = indexes
    article_names = names.get(str(pmid), {})
    defined_aliases = article_aliases.get(str(pmid), {})

    effective_label = label
    if label == "DYE" and _is_fungal_binomial(raw):
        effective_label = "ORGANISM"
        raw = _clean_organism_candidate(raw) or raw

    if effective_label == "DYE":
        raw = re.sub(r"\s+dye$", "", raw, flags=re.I).strip()
        raw = re.sub(r"^triphenylmethane\s+", "", raw, flags=re.I).strip()
        normalized_raw = normalize(raw).rstrip(" .,:;")
        if _looks_like_false_dye(raw):
            return None, raw, False, effective_label
        defined = (defined_aliases.get("DYE", {}).get(normalized_raw)
                   or defined_aliases.get("DYE", {}).get(compact_alias(normalized_raw))
                   or global_aliases.get("DYE", {}).get(normalized_raw)
                   or global_aliases.get("DYE", {}).get(compact_alias(normalized_raw)))
        if defined:
            canonical = DYE_CANONICAL_NAMES.get(normalize(defined), defined)
            return canonical, raw, True, effective_label
        alias = DYE_ALIASES.get(normalized_raw)
        if alias is None:
            alias = DYE_ALIASES.get(compact_alias(normalized_raw))
        if alias is None:
            alias = DYE_CANONICAL_NAMES.get(normalized_raw)
        if alias:
            return alias, raw, normalize(alias) != normalize(raw), effective_label
        if _looks_like_non_dye(raw):
            return None, raw, False, effective_label
        if _looks_like_unexpanded_abbreviation(raw):
            return None, raw, False, effective_label
        return raw, raw, False, effective_label

    if effective_label == "STRAIN" and re.fullmatch(r"\d+", raw):
        return None, raw, False, effective_label
    if effective_label == "STRAIN" and raw.casefold().strip(" .") in {"atcc", "dsm", "cbs", "bafc", "mtcc", "nrrl"}:
        return None, raw, False, effective_label

    if effective_label in {"ORGANISM", "STRAIN"}:
        defined = (defined_aliases.get(effective_label, {}).get(normalize(raw))
                   or defined_aliases.get(effective_label, {}).get(compact_alias(raw))
                   or global_aliases.get(effective_label, {}).get(normalize(raw))
                   or global_aliases.get(effective_label, {}).get(compact_alias(raw)))
        if defined:
            return defined, raw, True, effective_label
        expanded = _resolve_organism_short_name(raw, article_names.get("ORGANISM", set()) | article_names.get("STRAIN", set()))
        if expanded:
            return expanded, raw, True, effective_label
        if SHORT_TAXON.match(raw):
            return None, raw, False, effective_label
        return raw, raw, False, effective_label

    if effective_label == "ENZYME":
        defined = (defined_aliases.get("ENZYME", {}).get(normalize(raw))
                   or defined_aliases.get("ENZYME", {}).get(compact_alias(raw))
                   or global_aliases.get("ENZYME", {}).get(normalize(raw))
                   or global_aliases.get("ENZYME", {}).get(compact_alias(raw)))
        if defined:
            alias = ENZYME_ALIASES.get(normalize(defined)) or ENZYME_ALIASES.get(compact_alias(defined))
            return alias or defined, raw, True, effective_label
        alias = ENZYME_ALIASES.get(normalize(raw)) or ENZYME_ALIASES.get(compact_alias(raw))
        if alias:
            return alias, raw, True, effective_label
        canonical = ENZYME_CANONICAL_NAMES.get(normalize(raw))
        if canonical:
            return canonical, raw, normalize(canonical) != normalize(raw), effective_label
        if normalize(raw) in ENZYME_FALSE_POSITIVES or re.fullmatch(r"\d+", raw):
            return None, raw, False, effective_label
        if re.search(r"\b(?:dye[- ]degrading enzymes?|cellulose[- ]degrading|dye[- ]decolorizing activity|azo[- ]type dyes?)\b", raw, re.I):
            return None, raw, False, effective_label
        if re.fullmatch(r"dye\s+[A-Z0-9-]+", raw, re.I):
            return None, raw, False, effective_label
        if re.fullmatch(r"[<>~≤≥]?\s*\d+(?:[.,]\d+)?(?:[-–]\d+(?:[.,]\d+)?)?\s*(?:mg|g|µg|ug|U|IU|mL|L)(?:\s*/?\s*L|\s*L-?1)?", raw, re.I):
            return None, raw, False, effective_label
        if _looks_like_unexpanded_abbreviation(raw):
            return None, raw, False, effective_label
        return raw, raw, False, effective_label

    return raw, raw, False, effective_label


def _distance(left, right):
    return min(
        max(0, max(ls, rs) - min(le, re_))
        for ls, le in left.get("positions", [(0, 0)])
        for rs, re_ in right.get("positions", [(0, 0)])
    )


RELATION_CUES = {
    "dye-organism": re.compile(r"\b(?:decolou?r\w*|degrad\w*|remov\w*|biodegrad\w*|biotransform\w*|adsorb\w*|biosorb\w*|detoxif\w*|treat\w*|oxid\w*|effluent|dye[- ]contaminat\w*|bioremediat\w*|white[- ]rot|fung\w*|mycel\w*|inoculat\w*|cultivat\w*)\b", re.I),
    "organism-enzyme": re.compile(r"\b(?:produc\w*|secret\w*|express\w*|synthesi[sz]\w*|extracellular|enzyme activit\w*|enzyme produc\w*|laccase|peroxidase|oxidase|reductase|hydrolase|catalase|fung\w*|mycel\w*)\b", re.I),
    "dye-enzyme": re.compile(r"\b(?:decolou?r\w*|degrad\w*|oxid\w*|substrate|cataly\w*|laccase|peroxidase|oxidase|enzyme\w*|mediator|biotransform\w*)\b", re.I),
}


def _has_relation_cue(kind, text):
    pattern = RELATION_CUES.get(kind)
    return bool(pattern and pattern.search(str(text or "")))


def build_relationship_map(job, kind):
    configs = {
        "dye-organism": {
            "left_labels": {"DYE"}, "right_labels": {"ORGANISM", "STRAIN"},
            "left_title": "COLORANTES", "right_title": "ORGANISMOS / CEPAS", "label": "DYE–ORGANISM",
        },
        "organism-enzyme": {
            "left_labels": {"ORGANISM", "STRAIN"}, "right_labels": {"ENZYME"},
            "left_title": "ORGANISMOS / CEPAS", "right_title": "ENZIMAS", "label": "ORGANISM–ENZYME",
        },
        "dye-enzyme": {
            "left_labels": {"DYE"}, "right_labels": {"ENZYME"},
            "left_title": "COLORANTES", "right_title": "ENZIMAS", "label": "DYE–ENZYME",
        },
        "dye-percentage": {
            "left_labels": {"DYE"}, "right_labels": {"PERCENTAGE"},
            "left_title": "COLORANTES", "right_title": "PORCENTAJES", "label": "DYE–PERCENTAGE",
        },
    }
    if kind not in configs:
        raise ValueError("Tipo de relación no disponible.")
    config = configs[kind]
    indexes = _article_indexes(job)
    article_text, _, _, _ = indexes

    grouped = {}
    left_seen, right_seen = set(), set()
    alias_count = 0
    hidden_abbreviations = 0
    filtered_false_positives = 0
    ambiguous_sentences = 0
    sentences_with_both = 0
    direct_evidence_count = 0
    context_evidence_count = 0
    article_evidence_count = 0

    # PMID -> sentence number -> bucket
    sentence_groups = defaultdict(dict)
    context_by_pmid = defaultdict(set)
    # Store all relevant entity identities across each abstract for article-level uniqueness.
    article_entities = defaultdict(lambda: {"left": {}, "right": {}, "sentence_rows": {}})

    # Seed every abstract sentence, including sentences without NER entities.
    # This is important for cross-sentence references such as a dye named in
    # one sentence and a fungus/enzyme described in the next sentence.
    for article in job.get("articles", []):
        pmid = str(article.get("pmid", ""))
        if not pmid:
            continue
        sentences = _split_abstract_sentences(article.get("abstract", ""))
        for number, sentence in enumerate(sentences, 1):
            sentence_groups[pmid][str(number)] = {
                "left": {}, "right": {}, "sentence": sentence,
                "title": article.get("title", ""), "doi": article.get("doi", ""),
                "year": article.get("year", ""),
            }

    def add_pair(left, right, record, left_label, right_label, left_raw=None, right_raw=None):
        nonlocal alias_count, direct_evidence_count, context_evidence_count, article_evidence_count
        left_key, right_key = normalize(left), normalize(right)
        if not left_key or not right_key:
            return
        key = (left_key, right_key)
        item = grouped.setdefault(key, {
            "left": left, "right": right, "left_label": left_label, "right_label": right_label,
            "left_key": left_key, "right_key": right_key, "mentions": 0,
            "pmids": set(), "records": [], "evidence": [],
            "left_aliases": set(), "right_aliases": set(),
            "methods": set(),
        })
        if left_raw and normalize(left_raw) != left_key:
            item["left_aliases"].add(left_raw)
            alias_count += 1
        if right_raw and normalize(right_raw) != right_key:
            item["right_aliases"].add(right_raw)
            alias_count += 1
        record_key = (
            str(record.get("pmid", "")), str(record.get("sentence_number", "")),
            str(record.get("method", "")), normalize(record.get("sentence", "")),
        )
        if any((str(r.get("pmid", "")), str(r.get("sentence_number", "")),
                str(r.get("method", "")), normalize(r.get("sentence", ""))) == record_key
               for r in item["records"]):
            return
        item["mentions"] += 1
        pmid = str(record.get("pmid", "") or "")
        if pmid:
            item["pmids"].add(pmid)
        item["records"].append(record)
        item["methods"].add(record.get("method", ""))
        item["evidence"].append({
            "pmid": pmid, "title": record.get("title", ""), "year": record.get("year", ""),
            "sentence_number": record.get("sentence_number", ""), "sentence": record.get("sentence", ""),
            "method": record.get("method", ""),
        })
        method = str(record.get("method", ""))
        if method.startswith("SAME_SENTENCE"):
            direct_evidence_count += 1
        elif method.startswith("CONTEXT") or method.startswith("ADJACENT"):
            context_evidence_count += 1
        elif method.startswith("ARTICLE"):
            article_evidence_count += 1

    # DYE–PERCENTAGE remains resolver-backed; this change does not weaken that resolver.
    if kind == "dye-percentage":
        for relation in job.get("relations", []):
            pmid = str(relation.get("pmid", ""))
            raw_dye = str(relation.get("dye", "")).strip()
            pct = str(relation.get("percentage", "")).strip()
            canonical_dye, _, _, effective_label = canonicalize("DYE", raw_dye, pmid, job, indexes)
            if not canonical_dye or not pct:
                continue
            record = {
                "id": relation.get("id"), "pmid": pmid,
                "title": relation.get("title", ""), "year": relation.get("year", ""),
                "sentence_number": relation.get("sentence_number", ""),
                "sentence": relation.get("evidence", "") or relation.get("condition", ""),
                "measurement": relation.get("measurement", "UNKNOWN"),
                "condition": relation.get("condition", ""), "method": relation.get("method", "RESOLVER_DYE_PERCENTAGE"),
                "status": relation.get("status", "PROVISIONAL"), "qualifier": relation.get("qualifier", ""),
            }
            add_pair(canonical_dye, pct, record, effective_label, "PERCENTAGE", raw_dye, pct)
        left_seen = {normalize(e.get("Entity", "")) for e in job.get("entities", []) if str(e.get("Label", "")).upper() == "DYE"}
        right_seen = {normalize(e.get("Entity", "")) for e in job.get("entities", []) if str(e.get("Label", "")).upper() == "PERCENTAGE"}
    else:
        for entity in job.get("entities", []):
            raw_label = str(entity.get("Label", "")).upper()
            if raw_label not in config["left_labels"] | config["right_labels"] and raw_label != "DYE":
                continue
            pmid = str(entity.get("PMID", ""))
            raw_name = clean_entity_text(entity.get("Entity", ""))
            canonical_name, raw_name, was_alias, effective_label = canonicalize(raw_label, raw_name, pmid, job, indexes)
            if canonical_name is None:
                if ACRONYM.match(raw_name) or SHORT_TAXON.match(raw_name):
                    hidden_abbreviations += 1
                else:
                    filtered_false_positives += 1
                continue
            if effective_label not in config["left_labels"] | config["right_labels"]:
                continue
            normalized = normalize(canonical_name)
            sentence_number = str(entity.get("Sentence_number", ""))
            sentence_key = (pmid, sentence_number)
            bucket = sentence_groups[pmid].setdefault(sentence_number, {
                "left": {}, "right": {}, "sentence": entity.get("Sentence", ""),
                "title": entity.get("Title", ""), "doi": entity.get("DOI", ""), "year": entity.get("Year", ""),
            })
            # Prefer the sentence text captured during NER if it is present;
            # it is the exact evidence associated with the entity offsets.
            if entity.get("Sentence"):
                bucket["sentence"] = entity.get("Sentence", "")
            side = "left" if effective_label in config["left_labels"] else "right"
            mention = bucket[side].setdefault(normalized, {
                "name": canonical_name, "label": effective_label, "positions": [], "raw_names": set(),
            })
            mention["positions"].append((int(entity.get("Start", 0) or 0), int(entity.get("End", 0) or 0)))
            mention["raw_names"].add(raw_name)
            article_bucket = article_entities[pmid]
            article_mention = article_bucket[side].setdefault(normalized, {
                "name": canonical_name, "label": effective_label, "raw_names": set(), "sentences": [],
            })
            article_mention["raw_names"].add(raw_name)
            article_mention["sentences"].append((sentence_number, str(entity.get("Sentence", ""))))
            article_bucket["sentence_rows"][sentence_number] = bucket
            (left_seen if side == "left" else right_seen).add(normalized)

        # 1) Same-sentence links. If one side has a single distinct entity, it can
        # connect to all entities on the other side; otherwise use mutual nearest pairs.
        direct_by_pmid = defaultdict(set)
        for pmid, sentences in sentence_groups.items():
            for sentence_number, bucket in sentences.items():
                left_items, right_items = list(bucket["left"].values()), list(bucket["right"].values())
                if not left_items or not right_items:
                    continue
                sentences_with_both += 1
                pairs = []
                if len(left_items) == 1:
                    pairs = [(left_items[0], right) for right in right_items]
                elif len(right_items) == 1:
                    pairs = [(left, right_items[0]) for left in left_items]
                else:
                    # Higher-recall nearest-neighbour matching: retain a clear
                    # nearest pair from either side (union), rather than requiring
                    # the match to be mutual. Long-distance links need a relation cue.
                    pair_keys = set()
                    sentence_text = str(bucket.get("sentence", ""))
                    has_cue = _has_relation_cue(kind, sentence_text)
                    for left in left_items:
                        distances = sorted([(_distance(left, right), right) for right in right_items], key=lambda x: x[0])
                        if distances and (len(distances) == 1 or distances[0][0] < distances[1][0]):
                            distance, right = distances[0]
                            if distance <= 240 or has_cue:
                                pair_keys.add((normalize(left["name"]), normalize(right["name"])))
                    for right in right_items:
                        distances = sorted([(_distance(left, right), left) for left in left_items], key=lambda x: x[0])
                        if distances and (len(distances) == 1 or distances[0][0] < distances[1][0]):
                            distance, left = distances[0]
                            if distance <= 240 or has_cue:
                                pair_keys.add((normalize(left["name"]), normalize(right["name"])))
                    for left in left_items:
                        for right in right_items:
                            if (normalize(left["name"]), normalize(right["name"])) in pair_keys:
                                pairs.append((left, right))
                    if not pairs:
                        ambiguous_sentences += 1
                for left, right in pairs:
                    record = {
                        "pmid": pmid, "title": bucket["title"], "doi": bucket["doi"], "year": bucket["year"],
                        "sentence_number": sentence_number, "sentence": bucket["sentence"],
                        "status": "PROVISIONAL", "method": "SAME_SENTENCE_SINGLE_SIDE" if len(bucket["left"]) == 1 or len(bucket["right"]) == 1 else "SAME_SENTENCE_NEAREST_MENTION",
                        "confidence": "DIRECT",
                    }
                    left_raw = next(iter(left["raw_names"]), left["name"])
                    right_raw = next(iter(right["raw_names"]), right["name"])
                    add_pair(left["name"], right["name"], record, left["label"], right["label"], left_raw, right_raw)
                    direct_by_pmid[pmid].add((normalize(left["name"]), normalize(right["name"])))

        # 2) Recover links over 2–3 consecutive sentences when the whole window
        # contains one distinct canonical entity on each side. Shortest window wins.
        for pmid, sentences in sentence_groups.items():
            rows = []
            for number, bucket in sentences.items():
                try:
                    sort_key = (0, int(number))
                except (TypeError, ValueError):
                    sort_key = (1, str(number))
                rows.append((sort_key, number, bucket))
            rows.sort(key=lambda row: row[0])
            already_linked = set(direct_by_pmid.get(pmid, set()))
            context_linked = context_by_pmid[pmid]
            for window_size in (2, 3, 4):
                for start in range(0, max(0, len(rows) - window_size + 1)):
                    window = rows[start:start + window_size]
                    numeric = [int(x[1]) for x in window if str(x[1]).isdigit()]
                    if len(numeric) != window_size or any(numeric[i + 1] != numeric[i] + 1 for i in range(len(numeric) - 1)):
                        continue
                    left_union, right_union = {}, {}
                    for _, _, bucket in window:
                        left_union.update(bucket["left"])
                        right_union.update(bucket["right"])
                    if not left_union or not right_union:
                        continue
                    sentence_text = " ".join(dict.fromkeys(b["sentence"] for _, _, b in window if b["sentence"]))
                    has_cue = _has_relation_cue(kind, sentence_text)
                    # A four-sentence window is deliberately stricter: it is
                    # admitted only when the context contains a relation cue.
                    if window_size == 4 and not has_cue:
                        continue
                    unique_pair = len(left_union) == 1 and len(right_union) == 1
                    anchored_pairs = []
                    if unique_pair:
                        anchored_pairs = [(next(iter(left_union.values())), next(iter(right_union.values())))]
                    elif window_size < 4 and ((len(left_union) == 1 and 1 < len(right_union) <= 3) or (len(right_union) == 1 and 1 < len(left_union) <= 3)):
                        if has_cue:
                            if len(left_union) == 1:
                                anchored_pairs = [(next(iter(left_union.values())), right) for right in right_union.values()]
                            else:
                                anchored_pairs = [(left, next(iter(right_union.values()))) for left in left_union.values()]
                    elif window_size == 4 and ((len(left_union) == 1 and len(right_union) == 2) or (len(right_union) == 1 and len(left_union) == 2)):
                        if has_cue:
                            if len(left_union) == 1:
                                anchored_pairs = [(next(iter(left_union.values())), right) for right in right_union.values()]
                            else:
                                anchored_pairs = [(left, next(iter(right_union.values()))) for left in left_union.values()]
                    if not anchored_pairs:
                        continue
                    first_bucket = window[0][2]
                    if unique_pair:
                        method = "CONTEXT_TWO_SENTENCE_UNIQUE" if window_size == 2 else "CONTEXT_THREE_SENTENCE_UNIQUE"
                        if window_size == 4:
                            method = "CONTEXT_FOUR_SENTENCE_CUE"
                    else:
                        method = "CONTEXT_FOUR_SENTENCE_SINGLE_ANCHOR" if window_size == 4 else "CONTEXT_WINDOW_SINGLE_ANCHOR"
                    for left, right in anchored_pairs:
                        pair = (normalize(left["name"]), normalize(right["name"]))
                        if pair in already_linked or pair in context_linked:
                            continue
                        record = {
                            "pmid": pmid, "title": first_bucket["title"], "doi": first_bucket["doi"], "year": first_bucket["year"],
                            "sentence_number": f"{numeric[0]}-{numeric[-1]}", "sentence": sentence_text,
                            "status": "PROVISIONAL", "method": method, "confidence": "CONTEXTUAL",
                        }
                        add_pair(left["name"], right["name"], record, left["label"], right["label"],
                                 next(iter(left["raw_names"]), left["name"]), next(iter(right["raw_names"]), right["name"]))
                        context_linked.add(pair)

        # 3) Article-level link only when the abstract contains exactly one unique
        # canonical entity of each requested class and no sentence/window link exists.
        for pmid, bucket in article_entities.items():
            left_items, right_items = bucket["left"], bucket["right"]
            if len(left_items) != 1 or len(right_items) != 1:
                continue
            left_key, left = next(iter(left_items.items()))
            right_key, right = next(iter(right_items.items()))
            if (left_key, right_key) in direct_by_pmid.get(pmid, set()):
                continue
            if (left_key, right_key) in context_by_pmid.get(pmid, set()):
                continue
            left_sentences = list(dict.fromkeys(text for _, text in left["sentences"] if text))
            right_sentences = list(dict.fromkeys(text for _, text in right["sentences"] if text))
            evidence = " ".join((left_sentences[:1] + [s for s in right_sentences[:1] if s not in left_sentences[:1]])).strip()
            article = next((a for a in job.get("articles", []) if str(a.get("pmid", "")) == pmid), {})
            record = {
                "pmid": pmid, "title": article.get("title", ""), "doi": article.get("doi", ""), "year": article.get("year", ""),
                "sentence_number": "ABSTRACT", "sentence": evidence or article_text.get(pmid, ""),
                "status": "PROVISIONAL", "method": "ARTICLE_UNIQUE_ENTITY_PAIR", "confidence": "LOW_CONTEXT",
            }
            add_pair(left["name"], right["name"], record, left["label"], right["label"],
                     next(iter(left["raw_names"]), left["name"]), next(iter(right["raw_names"]), right["name"]))

    relations = []
    four_sentence_evidence = 0
    for item in grouped.values():
        item["pmids"] = sorted(item["pmids"])
        item["article_count"] = len(item["pmids"])
        item["evidence_count"] = len(item["records"])
        item["weight"] = item["article_count"]
        item["left_aliases"] = sorted(item["left_aliases"], key=str.casefold)
        item["right_aliases"] = sorted(item["right_aliases"], key=str.casefold)
        item["methods"] = sorted(x for x in item["methods"] if x)
        item["records"].sort(key=lambda row: (str(row.get("pmid", "")), str(row.get("sentence_number", ""))))
        four_sentence_evidence += sum(
            1 for record in item["records"]
            if str(record.get("method", "")).startswith("CONTEXT_FOUR_SENTENCE")
        )
        item["evidence"] = item["evidence"][:100]
        relations.append(item)
    relations.sort(key=lambda row: (-row["article_count"], -row["evidence_count"], row["left"].casefold(), row["right"].casefold()))

    if kind == "dye-percentage":
        message = (f"El resolver DYE–PERCENTAGE aportó {len(relations)} asociaciones verificables por su evidencia. "
                   "No se crean vínculos nuevos por simple coaparición de un porcentaje.")
    elif relations:
        message = (
            f"{len(left_seen)} entidades del primer tipo y {len(right_seen)} del segundo. "
            f"{sentences_with_both} oraciones con coaparición; {direct_evidence_count} evidencias directas, "
            f"{context_evidence_count} contextuales y {article_evidence_count} a nivel de abstract. "
            f"Se normalizaron {alias_count} menciones abreviadas y se ocultaron {hidden_abbreviations} abreviaciones sin expansión fiable. "
            f"Los enlaces son asociaciones candidatas; consulta siempre la evidencia textual."
        )
    else:
        message = (f"Entidades detectadas: {len(left_seen)} del primer tipo y {len(right_seen)} del segundo. "
                   "No se encontraron coapariciones o contextos inequívocos suficientes.")

    return {
        "kind": kind, "label": config["label"], "left_title": config["left_title"], "right_title": config["right_title"],
        "relations": relations, "total": len(relations),
        "mentions": sum(x["evidence_count"] for x in relations),
        "evidence_count": sum(x["evidence_count"] for x in relations),
        "article_count": len({pmid for x in relations for pmid in x["pmids"]}),
        "diagnostics": {
            "left_entities": len(left_seen), "right_entities": len(right_seen),
            "sentences_with_both": sentences_with_both, "ambiguous_sentences": ambiguous_sentences,
            "direct_pairs": direct_evidence_count, "adjacent_pairs": context_evidence_count,
            "article_level_pairs": article_evidence_count, "aliases_resolved": alias_count,
            "hidden_abbreviations": hidden_abbreviations, "filtered_false_positives": filtered_false_positives,
            "four_sentence_evidence": four_sentence_evidence,
            "message": message,
        },
    }


def _sentence_interval(value):
    """Parse sentence references such as 3, 3-4 or 3/4 into an interval."""
    value = str(value or "").strip().upper()
    if not value or value == "ABSTRACT":
        return None
    numbers = [int(item) for item in re.findall(r"\d+", value)]
    if not numbers:
        return None
    return min(numbers), max(numbers)


def _sentence_interval_gap(left, right):
    a = _sentence_interval(left)
    b = _sentence_interval(right)
    if not a or not b:
        return None
    if a[0] <= b[1] and b[0] <= a[1]:
        return 0
    return max(a[0], b[0]) - min(a[1], b[1])


def build_sankey_paths(job):
    """Build corroborated ORGANISM → ENZYME → DYE paths.

    A path is shown only when all three pairwise relations (organism-enzyme,
    dye-enzyme, dye-organism) have evidence in the same PMID and their
    sentence intervals are no more than two sentences apart. This avoids
    turning two unrelated mentions in one abstract into a seemingly causal
    three-step pathway.
    """
    dye_organism = build_relationship_map(job, "dye-organism")["relations"]
    organism_enzyme = build_relationship_map(job, "organism-enzyme")["relations"]
    dye_enzyme = build_relationship_map(job, "dye-enzyme")["relations"]

    do_by = defaultdict(list)
    oe_by = defaultdict(list)
    de_by = defaultdict(list)
    for relation in dye_organism:
        for record in relation.get("records", []):
            do_by[(str(record.get("pmid", "")), normalize(relation["left"]), normalize(relation["right"]))].append((relation, record))
    for relation in organism_enzyme:
        for record in relation.get("records", []):
            oe_by[(str(record.get("pmid", "")), normalize(relation["left"]), normalize(relation["right"]))].append((relation, record))
    for relation in dye_enzyme:
        for record in relation.get("records", []):
            de_by[(str(record.get("pmid", "")), normalize(relation["left"]), normalize(relation["right"]))].append((relation, record))

    grouped = {}
    for (pmid, organism_key, enzyme_key), oe_records in oe_by.items():
        # Match the same organism, enzyme and dye in all three pairwise maps.
        for (do_pmid, dye_key, do_organism_key), do_records in do_by.items():
            if do_pmid != pmid or do_organism_key != organism_key:
                continue
            de_records = de_by.get((pmid, dye_key, enzyme_key), [])
            if not de_records:
                continue
            for oe_relation, oe_record in oe_records:
                for do_relation, do_record in do_records:
                    for de_relation, de_record in de_records:
                        intervals = [
                            oe_record.get("sentence_number"),
                            do_record.get("sentence_number"),
                            de_record.get("sentence_number"),
                        ]
                        parsed = [_sentence_interval(value) for value in intervals]
                        # Abstract-level pairings are too broad to establish a
                        # complete three-entity route; require sentence evidence.
                        if any(value is None for value in parsed):
                            continue
                        gap = max(value[0] for value in parsed) - min(value[1] for value in parsed)
                        if gap > 2:
                            continue
                        key = (organism_key, enzyme_key, dye_key)
                        item = grouped.setdefault(key, {
                            "organism": oe_relation["left"],
                            "enzyme": oe_relation["right"],
                            "dye": do_relation["left"],
                            "pmids": set(), "records": [], "methods": set(),
                        })
                        item["pmids"].add(pmid)
                        evidence_rows = [oe_record, do_record, de_record]
                        sentences = []
                        for row in evidence_rows:
                            sentence = str(row.get("sentence", "") or "").strip()
                            if sentence and sentence not in sentences:
                                sentences.append(sentence)
                        sentence_text = " ".join(sentences)
                        sentence_number = " / ".join(str(value) for value in intervals)
                        record_key = (pmid, sentence_number, normalize(sentence_text))
                        if not any((r["pmid"], r["sentence_number"], normalize(r["sentence"])) == record_key for r in item["records"]):
                            item["records"].append({
                                "pmid": pmid,
                                "title": oe_record.get("title", "") or do_record.get("title", "") or de_record.get("title", ""),
                                "year": oe_record.get("year", "") or do_record.get("year", "") or de_record.get("year", ""),
                                "sentence_number": sentence_number,
                                "sentence": sentence_text,
                                "organism_enzyme_evidence": oe_record.get("sentence", ""),
                                "dye_organism_evidence": do_record.get("sentence", ""),
                                "dye_enzyme_evidence": de_record.get("sentence", ""),
                                "method": "THREE_PAIR_CORROBORATED_CONTEXT_JOIN",
                                "pairwise_support": 3,
                                "max_sentence_gap": gap,
                            })
                        item["methods"].add("THREE_PAIR_CORROBORATED_CONTEXT_JOIN")

    paths = []
    for item in grouped.values():
        item["pmids"] = sorted(item["pmids"])
        item["article_count"] = len(item["pmids"])
        item["evidence_count"] = len(item["records"])
        item["records"].sort(key=lambda row: (str(row.get("pmid", "")), str(row.get("sentence_number", ""))))
        item["records"] = item["records"][:100]
        item["methods"] = sorted(item["methods"])
        item["pairwise_support"] = 3
        paths.append(item)
    paths.sort(key=lambda x: (-x["article_count"], -x["evidence_count"], x["organism"].casefold(), x["enzyme"].casefold(), x["dye"].casefold()))
    return {
        "paths": paths,
        "total": len(paths),
        "message": (
            "Se muestran rutas corroboradas por las tres relaciones por pares "
            "(organismo–enzima, enzima–colorante y organismo–colorante), con PMID "
            "común y evidencia en un intervalo máximo de dos oraciones. Son rutas "
            "documentadas candidatas; no demuestran causalidad por sí solas."
        ),
    }
