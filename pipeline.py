"""spaCy NER extraction and candidate scientific relations."""
import re
import pandas as pd
import resolver_integrado_v3_3 as v33
from model_manager import load_spacy_model

PCT = re.compile(
    r"(?<!\w)(?:[<>~≤≥]\s*)?\d+(?:[.,]\d+)?"
    r"\s*(?:[-–]\s*\d+(?:[.,]\d+)?)?\s*(?:%|percent\b)",
    re.I,
)


def _ensure_sentence_segmenter(nlp):
    """Add sentence boundaries without changing or retraining the NER model.

    The trained project models contain only tok2vec + ner. spaCy does not
    expose doc.sents for that pipeline until a parser, senter or sentencizer
    has set sentence boundaries. Add a lightweight sentencizer after NER.
    """
    available = set(getattr(nlp, "pipe_names", []))
    if not available.intersection({"parser", "senter", "sentencizer"}):
        nlp.add_pipe("sentencizer", last=True)
    return nlp


def load_model(model_key=None):
    """Load a selected trained model (V1/V2/V3); no generic fallback is used."""
    nlp = load_spacy_model(model_key)
    return _ensure_sentence_segmenter(nlp)


def extract_all(articles, nlp):
    """Extract entities, DYE–PERCENTAGE candidates and DYE–ORGANISM links.

    DYE–ORGANISM links are conservative candidates: a sentence must contain
    exactly one distinct DYE and at least one distinct ORGANISM/STRAIN mention.
    Same-sentence co-occurrence is not proof of degradation or causality.
    """
    # The user's trained NER models have no parser/senter component. Ensure
    # doc.sents is available before processing any abstract.
    _ensure_sentence_segmenter(nlp)

    entities = []
    candidates = []
    organism_dye_relations = []

    for article in articles:
        abstract = article.get("abstract", "") or ""
        if not abstract.strip():
            continue

        doc = nlp(abstract)
        for index, sent in enumerate(doc.sents, 1):
            mentions = []
            for ent in doc.ents:
                if ent.start_char < sent.start_char or ent.end_char > sent.end_char:
                    continue
                entities.append({
                    "PMID": article["pmid"],
                    "Title": article.get("title", ""),
                    "DOI": article.get("doi", ""),
                    "Year": article.get("year", ""),
                    "Sentence_number": str(index),
                    "Sentence": sent.text,
                    "Entity": ent.text,
                    "Label": ent.label_,
                    "Start": ent.start_char,
                    "End": ent.end_char,
                })
                mentions.append(ent)

            dyes = [e for e in mentions if e.label_.upper() == "DYE"]
            percentages = [e for e in mentions if e.label_.upper() == "PERCENTAGE"]

            # Preserve the existing conservative raw-percentage fallback.
            if dyes and not percentages:
                for match in PCT.finditer(sent.text):
                    percentages.append(
                        type("PercentMention", (), {"text": match.group()})()
                    )

            for dye in dyes:
                for pct in percentages:
                    candidates.append({
                        "PMID": article["pmid"],
                        "Title": article.get("title", ""),
                        "DOI": article.get("doi", ""),
                        "Year": article.get("year", ""),
                        "Sentence_number": str(index),
                        "Sentence": sent.text,
                        "Entity_1": dye.text,
                        "Label_1": "DYE",
                        "Entity_2": pct.text,
                        "Label_2": "PERCENTAGE",
                    })

            # Avoid Cartesian links when a sentence names several dyes.
            unique_dyes = {}
            for dye in dyes:
                key = " ".join(dye.text.split()).casefold()
                unique_dyes.setdefault(key, dye)

            # STRAIN is included because a strain is a specific biological
            # entity relevant to the user's organism–dye map.
            biological_mentions = {}
            for mention in mentions:
                label = mention.label_.upper()
                if label not in {"ORGANISM", "STRAIN"}:
                    continue
                key = (label, " ".join(mention.text.split()).casefold())
                biological_mentions.setdefault(key, mention)

            if len(unique_dyes) == 1 and biological_mentions:
                dye = next(iter(unique_dyes.values()))
                for organism in biological_mentions.values():
                    organism_dye_relations.append({
                        "pmid": str(article["pmid"]),
                        "title": article.get("title", ""),
                        "doi": article.get("doi", ""),
                        "year": article.get("year", ""),
                        "sentence_number": str(index),
                        "dye": dye.text,
                        "organism": organism.text,
                        "organism_label": organism.label_.upper(),
                        "evidence": sent.text,
                        "association_basis": "SAME_SENTENCE_SINGLE_DYE",
                        "status": "PROVISIONAL",
                    })

    return entities, candidates, organism_dye_relations


def extract(articles, nlp):
    """Backward-compatible extractor for the original two-result interface."""
    entities, candidates, _ = extract_all(articles, nlp)
    return entities, candidates


def resolve(candidates):
    """Resolve DYE–PERCENTAGE candidates with the existing conservative resolver v3.3."""
    if not candidates:
        return []

    df = pd.DataFrame(candidates)
    _, baseline, added, rejected, _, _, _ = v33.process(df, {}, {})

    def key(row):
        return (
            str(row.get("PMID", "")),
            str(row.get("Sentence_number", "")),
            str(row.get("Resolved_Dye", "")).casefold(),
            v33.canonical(row.get("Resolved_Percentage", "")),
        )

    combined = {}
    for row in baseline + added:
        item_key = key(row)
        if item_key in combined:
            continue
        combined[item_key] = {
            "pmid": str(row.get("PMID", "")),
            "sentence_number": str(row.get("Sentence_number", "")),
            "dye": str(row.get("Resolved_Dye", "")),
            "percentage": str(row.get("Resolved_Percentage", "")),
            "measurement": str(row.get("Resolved_Measurement", "UNKNOWN")),
            "condition": str(row.get("Experimental_Context", "")),
            "qualifier": str(row.get("Percentage_Qualifier", "")),
            "method": str(row.get("Resolution_Method", "")),
            "evidence": str(row.get("Evidence", "")),
            "status": "PROVISIONAL",
        }

    return list(combined.values())
