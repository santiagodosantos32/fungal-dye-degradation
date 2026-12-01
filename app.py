"""PubMed → spaCy NER → DYE/PERCENTAGE resolver → PubChem structures.

This MVP intentionally uses in-memory session storage instead of SQLite.
Download results before stopping/restarting the local server.
"""
import csv
import io
import re
import unicodedata
from collections import Counter, defaultdict
import uuid
from datetime import datetime, timezone
from pathlib import Path
from threading import RLock
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from pubmed_client import search_abstracts
from pipeline import load_model, extract_all, resolve
from model_manager import model_options, MODEL_REGISTRY, DEFAULT_MODEL
from pubchem_client import search_compound
from relation_engine import build_relationship_map, build_sankey_paths, canonicalize, _article_indexes, _is_concentration_measurement

ROOT = Path(__file__).resolve().parent
app = FastAPI(
    title="Fungal Dye Lab · PubMed Scientific NLP",
    version="0.5.8",
    description="PubMed abstracts, corrected scientific NER labels, evidence-backed relations and PubChem structures.",
)
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")
templates = Jinja2Templates(directory=str(ROOT / "templates"))

# Session jobs live only while this local Python process is running.
JOBS = {}
JOBS_LOCK = RLock()
MAX_ACTIVE_JOBS = 12


class SearchPayload(BaseModel):
    query: str = Field(min_length=2, max_length=2000)
    limit: int = Field(default=25, ge=1, le=400)


class ProcessPayload(BaseModel):
    model: Literal["V1", "V2", "V3"] = DEFAULT_MODEL


class PubChemSearchPayload(BaseModel):
    name: str = Field(min_length=2, max_length=180)


class PubChemSelectPayload(BaseModel):
    name: str = Field(min_length=2, max_length=180)
    cid: int = Field(gt=0)


def _correct_obvious_ner_label_errors(entities):
    """Correct unmistakable measurement false positives from ORGANISM/STRAIN.

    - Numeric molar or mass/volume concentrations are reassigned to CONCENTRATION.
    - T50 is removed only when its sentence explicitly defines it as thermal
      inactivation temperature; it is a parameter symbol, not a strain.
    - All other entities and offsets remain unchanged.
    """
    corrected = []
    audit = []
    number = r"\d+(?:[.,]\d+)?(?:\s*[-–]\s*\d+(?:[.,]\d+)?)?"
    unit = (
        r"(?:mM|nM|pM|[µμu]?M|"
        r"(?:m?mol|[µμu]mol|nmol)\s*(?:/\s*L|·\s*L|L\s*[-−–]?\s*1)|"
        r"(?:mg|g|[µμu]g|ug|ng)\s*(?:/\s*(?:mL|ml|L|l)|(?:mL|ml|L|l)\s*[-−–]?\s*1))"
    )
    concentration_pattern = re.compile(
        rf"^\s*(?:(?:Km|Ki|Kd|Kcat|Vmax|IC50|EC50)\s*=\s*)?"
        rf"[=<>~≤≥]?\s*(?P<value>{number})\s*(?P<unit>{unit})\s*$",
        re.I,
    )

    for original in entities:
        entity = dict(original)
        label = str(entity.get("Label", "")).upper()
        raw = str(entity.get("Entity", "") or "")
        sentence = str(entity.get("Sentence", "") or "")

        if label in {"ORGANISM", "STRAIN"}:
            match = concentration_pattern.fullmatch(raw)
            if match:
                clean_value = f'{match.group("value").strip()} {match.group("unit").strip()}'
                prefix_offset = match.start("value")
                old_start = int(entity.get("Start", 0) or 0)
                old_end = int(entity.get("End", old_start) or old_start)
                entity["Entity"] = clean_value
                entity["Label"] = "CONCENTRATION"
                entity["Start"] = old_start + prefix_offset
                entity["End"] = entity["Start"] + len(clean_value)
                entity["original_label"] = label
                entity["correction"] = "AUTO: medida de concentración mal etiquetada como entidad taxonómica"
                corrected.append(entity)
                audit.append({
                    "action": "RELABEL",
                    "from": label,
                    "to": "CONCENTRATION",
                    "original_entity": raw,
                    "corrected_entity": clean_value,
                    "PMID": str(entity.get("PMID", "")),
                })
                continue

            # T50 in this explicit context denotes a thermal-inactivation parameter,
            # not a biological strain. Do not convert the symbol into a temperature value.
            if (
                label == "STRAIN"
                and re.fullmatch(r"T\s*50", raw.strip(), re.I)
                and re.search(r"thermal\s+inactivation\s+temperature", sentence, re.I)
            ):
                audit.append({
                    "action": "REMOVE_FALSE_POSITIVE",
                    "from": label,
                    "original_entity": raw,
                    "reason": "T50 es un parámetro de temperatura, no una cepa",
                    "PMID": str(entity.get("PMID", "")),
                })
                continue

        corrected.append(entity)

    return corrected, audit


def _chemical_match_key(value):
    """Accent/punctuation-insensitive key for exact PubChem synonym matching."""
    value = unicodedata.normalize("NFKD", str(value or ""))
    return "".join(ch for ch in value.casefold() if ch.isalnum())


def _selected_pubchem_for_name(job, name):
    target = _chemical_match_key(name)
    if not target:
        return None
    for saved_key, compound in job.get("pubchem_selected", {}).items():
        candidates = [saved_key, compound.get("query", ""), compound.get("title", ""), *compound.get("synonyms", [])]
        if any(_chemical_match_key(candidate) == target for candidate in candidates if candidate):
            return compound
    return None


def _exact_pubchem_matches(name, matches):
    """Return unique CIDs whose PubChem title/IUPAC/synonym exactly matches a dye name."""
    target = _chemical_match_key(name)
    exact = {}
    for match in matches or []:
        candidates = [match.get("title", ""), match.get("iupac_name", ""), *(match.get("synonyms", []) or [])]
        if target and any(_chemical_match_key(candidate) == target for candidate in candidates if candidate):
            exact[int(match["cid"])] = match
    return list(exact.values())


def _get_job(job_id):
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(
            status_code=404,
            detail="Esta sesión de búsqueda ya no está disponible. Ejecuta nuevamente la búsqueda.",
        )
    return job


def _normalize_entity(value):
    """Normalize whitespace, Unicode form and case for duplicate detection."""
    value = unicodedata.normalize("NFKC", str(value or ""))
    return " ".join(value.split()).strip().casefold()


def _build_entities_by_article(job):
    """Group NER mentions by PubMed article while preserving sentence evidence.

    Repeated mentions of the same label + normalized text are grouped within an
    article. Original mention counts, offsets and evidence sentences remain
    available for inspection and export.
    """
    mentions_by_pmid = defaultdict(list)
    for mention in job.get("entities", []):
        pmid = str(mention.get("PMID", ""))
        if pmid:
            mentions_by_pmid[pmid].append(mention)

    articles = []
    total_mentions = 0
    total_unique_per_article = 0
    articles_with_entities = 0

    for article in job.get("articles", []):
        pmid = str(article.get("pmid", ""))
        raw_mentions = mentions_by_pmid.get(pmid, [])
        grouped = {}
        label_counts = Counter()

        for mention in raw_mentions:
            text = " ".join(str(mention.get("Entity", "")).split()).strip()
            label = str(mention.get("Label", "")).strip()
            normalized = _normalize_entity(text)
            if not text or not label or not normalized:
                continue
            key = (label.casefold(), normalized)
            item = grouped.setdefault(key, {
                "text": text,
                "label": label,
                "mention_count": 0,
                "evidence": [],
                "spans": [],
            })
            if len(text) > len(item["text"]):
                item["text"] = text
            item["mention_count"] += 1
            label_counts[label] += 1

            sentence = str(mention.get("Sentence", "") or "")
            sentence_number = str(mention.get("Sentence_number", "") or "")
            evidence_key = (sentence_number, sentence)
            if sentence and not any(
                (entry["sentence_number"], entry["sentence"]) == evidence_key
                for entry in item["evidence"]
            ):
                item["evidence"].append({
                    "sentence_number": sentence_number,
                    "sentence": sentence,
                })

            try:
                start = int(mention.get("Start", -1))
                end = int(mention.get("End", -1))
            except (TypeError, ValueError):
                start, end = -1, -1
            if start >= 0 and end > start:
                item["spans"].append({"start": start, "end": end, "label": label})

        entity_items = sorted(
            grouped.values(),
            key=lambda item: (item["label"].casefold(), item["text"].casefold()),
        )
        entity_count = len(raw_mentions)
        unique_count = len(entity_items)
        total_mentions += entity_count
        total_unique_per_article += unique_count
        if entity_count:
            articles_with_entities += 1

        articles.append({
            "pmid": pmid,
            "title": article.get("title", ""),
            "doi": article.get("doi", ""),
            "year": article.get("year", ""),
            "abstract": article.get("abstract", ""),
            "has_abstract": bool(article.get("has_abstract") or article.get("abstract")),
            "entity_count": entity_count,
            "unique_entity_count": unique_count,
            "label_counts": dict(label_counts),
            "entities": entity_items,
        })

    return {
        "articles": articles,
        "total_articles": len(articles),
        "articles_with_entities": articles_with_entities,
        "total_entities": total_mentions,
        "unique_entities_by_article": total_unique_per_article,
    }


def _entities_export_rows(job):
    """Flat entity export enriched with the complete abstract for each PMID."""
    article_by_pmid = {str(a.get("pmid", "")): a for a in job.get("articles", [])}
    rows = []
    for mention in job.get("entities", []):
        article = article_by_pmid.get(str(mention.get("PMID", "")), {})
        rows.append({
            **mention,
            "Abstract": article.get("abstract", ""),
            "model": job.get("model") or "",
        })
    return rows


def _entity_article_summary_rows(job):
    """One row per article, with entity names grouped into a readable summary."""
    grouped = _build_entities_by_article(job)
    rows = []
    for article in grouped["articles"]:
        summary = "; ".join(
            f'{entity["label"]}: {entity["text"]} (menciones: {entity["mention_count"]})'
            for entity in article["entities"]
        )
        labels = ", ".join(sorted(article["label_counts"], key=str.casefold))
        rows.append({
            "PMID": article["pmid"],
            "Title": article["title"],
            "DOI": article["doi"],
            "Year": article["year"],
            "Entity_mentions": article["entity_count"],
            "Unique_entities": article["unique_entity_count"],
            "Labels_present": labels,
            "Entities_by_label": summary,
            "Abstract": article["abstract"],
            "model": job.get("model") or "",
        })
    return rows


# Labels recognized by the NER models. Keep the display spelling (pH) stable.
ENTITY_LABELS = [
    "ORGANISM", "STRAIN", "ENZYME", "DYE", "DYE_CLASS",
    "PERCENTAGE", "CONCENTRATION", "TIME", "pH", "TEMPERATURE",
]


def _wide_article_fields():
    """Column order for the one-row-per-PubMed-article research dataset."""
    fields = ["PMID", "Title", "DOI", "Year", "Abstract"]
    fields.extend(ENTITY_LABELS)
    fields.extend(f"{label}_COUNT" for label in ENTITY_LABELS)
    fields.append("Model")
    return fields


def _wide_article_rows(job):
    """Build one row per article, retaining all unique NER entities by label."""
    mentions_by_pmid = defaultdict(list)
    for mention in job.get("entities", []):
        pmid = str(mention.get("PMID", mention.get("pmid", "")))
        if pmid:
            mentions_by_pmid[pmid].append(mention)

    rows = []
    for article in job.get("articles", []):
        pmid = str(article.get("pmid", article.get("PMID", "")))
        row = {
            "PMID": pmid,
            "Title": article.get("title", article.get("Title", "")),
            "DOI": article.get("doi", article.get("DOI", "")),
            "Year": article.get("year", article.get("Year", "")),
            "Abstract": article.get("abstract", article.get("Abstract", "")),
            "Model": job.get("model") or "",
        }
        values = {label: [] for label in ENTITY_LABELS}
        seen = {label: set() for label in ENTITY_LABELS}

        for mention in mentions_by_pmid.get(pmid, []):
            raw_label = str(mention.get("Label", mention.get("label", ""))).strip()
            label = next((item for item in ENTITY_LABELS if item.casefold() == raw_label.casefold()), None)
            entity = " ".join(str(mention.get("Entity", mention.get("entity", "")) or "").split()).strip()
            if not label or not entity:
                continue
            key = _normalize_entity(entity)
            if key and key not in seen[label]:
                values[label].append(entity)
                seen[label].add(key)

        for label in ENTITY_LABELS:
            row[label] = "; ".join(values[label])
            row[f"{label}_COUNT"] = len(values[label])
        rows.append(row)
    return rows


def _build_relationship_map(job, kind):
    """Build canonicalized, evidence-aware relationship maps without retraining NER."""
    try:
        return build_relationship_map(job, kind)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _build_sankey_paths(job):
    """Build candidate organism → enzyme → dye paths from pairwise evidence."""
    return build_sankey_paths(job)


def _job_counts(job):
    try:
        organism_dye_count = _build_relationship_map(job, "dye-organism")["total"] if job.get("entities") else 0
    except Exception:
        organism_dye_count = len(job.get("organism_dye_relations", []))
    return {
        "articles": len(job["articles"]),
        "abstracts": sum(bool(a.get("has_abstract")) for a in job["articles"]),
        "entities": len(job.get("entities", [])),
        "relations": len(job.get("relations", [])),
        "organism_dye_relations": organism_dye_count,
    }


def _csv_response(rows, filename, fields=None):
    stream = io.StringIO(newline="")
    if fields is None:
        fields = list(rows[0].keys()) if rows else []
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return Response(
        content="\ufeff" + stream.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html")


@app.get("/api/health")
def health():
    options = model_options()
    return {
        "ok": True,
        "models": options,
        "default_model": DEFAULT_MODEL,
        "storage": "in_memory",
        "storage_note": "Descarga los resultados antes de cerrar o reiniciar el servidor.",
    }


@app.get("/api/models")
def get_models():
    return {"models": model_options(), "default_model": DEFAULT_MODEL}


@app.post("/api/search")
def search(payload: SearchPayload):
    try:
        total, articles = search_abstracts(payload.query, payload.limit)
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"PubMed no respondió correctamente: {exc}",
        ) from exc

    job_id = uuid.uuid4().hex
    job = {
        "id": job_id,
        "query": payload.query,
        "total_hits": total,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "state": "DOWNLOADED",
        "error": "",
        "articles": articles,
        "entities": [],
        "relations": [],
        "organism_dye_relations": [],
        "model": None,
        "model_metrics": None,
        "pubchem_searches": {},
        "pubchem_selected": {},
    }

    with JOBS_LOCK:
        if len(JOBS) >= MAX_ACTIVE_JOBS:
            oldest_id = next(iter(JOBS))
            JOBS.pop(oldest_id, None)
        JOBS[job_id] = job

    return {
        "job_id": job_id,
        "total_hits": total,
        "downloaded": len(articles),
        "with_abstract": sum(bool(a.get("has_abstract")) for a in articles),
        "articles": articles,
        "storage": "in_memory",
    }


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = _get_job(job_id)
    return {
        "job": {
            "id": job["id"],
            "query": job["query"],
            "total_hits": job["total_hits"],
            "created_at": job["created_at"],
            "state": job["state"],
            "error": job["error"],
            "model": job["model"],
            "model_metrics": job["model_metrics"],
        },
        "counts": _job_counts(job),
    }


@app.post("/api/jobs/{job_id}/process")
def process(job_id: str, payload: ProcessPayload):
    job = _get_job(job_id)
    if job["state"] == "RUNNING":
        raise HTTPException(status_code=409, detail="El procesamiento ya está en ejecución.")

    articles = [a for a in job["articles"] if (a.get("abstract") or "").strip()]
    if not articles:
        raise HTTPException(status_code=400, detail="La búsqueda no contiene abstracts para procesar.")

    if not MODEL_REGISTRY[payload.model]["path"].is_dir():
        raise HTTPException(
            status_code=422,
            detail=f"El modelo {payload.model} no está disponible. Comprueba su carpeta en ner_model_output.",
        )

    try:
        nlp = load_model(payload.model)
    except (RuntimeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    job["state"] = "RUNNING"
    try:
        entities, candidates, organism_dye_relations = extract_all(articles, nlp)
        entities, entity_corrections = _correct_obvious_ner_label_errors(entities)
        relations = resolve(candidates)

        article_by_pmid = {str(a["pmid"]): a for a in articles}
        for entity in entities:
            entity["model"] = payload.model

        for index, relation in enumerate(relations, 1):
            relation["id"] = index
            relation["model"] = payload.model
            source = article_by_pmid.get(str(relation.get("pmid", "")), {})
            relation["title"] = source.get("title", "")
            relation["doi"] = source.get("doi", "")
            relation["year"] = source.get("year", "")

        for index, relation in enumerate(organism_dye_relations, 1):
            relation["id"] = index
            relation["model"] = payload.model
            source = article_by_pmid.get(str(relation.get("pmid", "")), {})
            relation["title"] = source.get("title", relation.get("title", ""))
            relation["doi"] = source.get("doi", relation.get("doi", ""))
            relation["year"] = source.get("year", relation.get("year", ""))

        spec = MODEL_REGISTRY[payload.model]
        job["entities"] = entities
        job["entity_corrections"] = entity_corrections
        job["relations"] = relations
        job["organism_dye_relations"] = organism_dye_relations
        job["model"] = payload.model
        job["model_metrics"] = {
            "precision": spec["precision"],
            "recall": spec["recall"],
            "f1": spec["f1"],
            "macro_f1": spec["macro_f1"],
        }
        job["pubchem_searches"] = {}
        job["pubchem_selected"] = {}
        job["state"] = "PROCESSED"
        job["error"] = ""
    except Exception as exc:
        job["state"] = "FAILED"
        job["error"] = str(exc)[:1000]
        raise HTTPException(
            status_code=500,
            detail=f"Error durante el procesamiento: {exc}",
        ) from exc

    counts = _job_counts(job)
    return {
        "job_id": job_id,
        "model": job["model"],
        "model_metrics": job["model_metrics"],
        "counts": counts,
        "candidate_relations": len(relations),
        "state": job["state"],
    }


@app.get("/api/jobs/{job_id}/entities")
def get_entities(job_id: str):
    job = _get_job(job_id)
    return {"entities": job.get("entities", []), "total": len(job.get("entities", []))}


@app.get("/api/jobs/{job_id}/entities/by-article")
def get_entities_by_article(job_id: str):
    """Return all downloaded abstracts with their recognized entities grouped per article."""
    return _build_entities_by_article(_get_job(job_id))


@app.get("/api/jobs/{job_id}/relations")
def get_relations(job_id: str):
    job = _get_job(job_id)
    return {"relations": job.get("relations", []), "total": len(job.get("relations", []))}


@app.get("/api/jobs/{job_id}/organism-dye-relations")
def get_organism_dye_relations(job_id: str):
    """Return expanded, evidence-backed provisional DYE–ORGANISM pairs."""
    data = _build_relationship_map(_get_job(job_id), "dye-organism")
    return {"relations": data["relations"], "total": data["total"], "diagnostics": data["diagnostics"]}


@app.get("/api/jobs/{job_id}/dyes")
def get_dyes(job_id: str):
    job = _get_job(job_id)
    indexes = _article_indexes(job)
    unique = {}
    for entity in job.get("entities", []):
        if str(entity.get("Label", "")).upper() != "DYE":
            continue
        raw_name = " ".join(str(entity.get("Entity", "")).split())
        pmid = str(entity.get("PMID", ""))
        name, _, _, effective_label = canonicalize("DYE", raw_name, pmid, job, indexes)
        if not name or effective_label != "DYE":
            continue
        key = _normalize_entity(name)
        item = unique.setdefault(key, {"name": name, "mentions": 0, "pmids": set(), "aliases": set()})
        item["mentions"] += 1
        if raw_name.casefold() != name.casefold():
            item["aliases"].add(raw_name)
        if pmid:
            item["pmids"].add(pmid)

    organism_map = {}
    expanded_map = _build_relationship_map(job, "dye-organism")
    for relation in expanded_map.get("relations", []):
        dye_key = relation["left_key"]
        organism_key = (relation.get("right_label", "ORGANISM").upper(), relation["right_key"])
        bucket = organism_map.setdefault(dye_key, {})
        bucket[organism_key] = {
            "name": relation.get("right", ""),
            "label": relation.get("right_label", "ORGANISM"),
            "mentions": relation.get("evidence_count", relation.get("mentions", 0)),
            "pmids": set(relation.get("pmids", [])),
        }

    dyes = []
    for key, item in unique.items():
        organisms = []
        for organism in organism_map.get(key, {}).values():
            organisms.append({
                "name": organism["name"], "label": organism["label"],
                "mentions": organism["mentions"], "article_count": len(organism["pmids"]),
                "pmids": sorted(organism["pmids"]),
            })
        organisms.sort(key=lambda x: (-x["article_count"], x["name"].casefold()))
        dyes.append({
            "name": item["name"], "mentions": item["mentions"],
            "pmids": sorted(item["pmids"]), "aliases": sorted(item["aliases"], key=str.casefold),
            "organisms": organisms,
            "chemical": _selected_pubchem_for_name(job, item["name"]),
        })
    dyes.sort(key=lambda x: (-x["mentions"], x["name"].casefold()))
    return {"dyes": dyes, "total": len(dyes), "aliases_normalized": sum(len(x["aliases"]) for x in dyes)}


@app.get("/api/jobs/{job_id}/relationship-map/{kind}")
def get_relationship_map(job_id: str, kind: str):
    """Return one selectable relationship map with evidence and PubChem data for dye nodes."""
    job = _get_job(job_id)
    data = _build_relationship_map(job, kind)
    for relation in data.get("relations", []):
        dye_name = None
        if str(relation.get("left_label", "")).upper() == "DYE":
            dye_name = relation.get("left", "")
        elif str(relation.get("right_label", "")).upper() == "DYE":
            dye_name = relation.get("right", "")
        relation["chemical"] = _selected_pubchem_for_name(job, dye_name) if dye_name else None
    return data


@app.get("/api/jobs/{job_id}/relationship-pathways")
def get_relationship_pathways(job_id: str):
    """Return candidate ORGANISM → ENZYME → DYE pathways for the Sankey view."""
    job = _get_job(job_id)
    data = _build_sankey_paths(job)
    for pathway in data.get("paths", []):
        pathway["chemical"] = _selected_pubchem_for_name(job, pathway.get("dye", ""))
    return data


@app.post("/api/jobs/{job_id}/relations/{relation_id}/{decision}")
def review_relation(job_id: str, relation_id: int, decision: str):
    if decision not in ("ACCEPT", "REJECT", "UNCERTAIN"):
        raise HTTPException(status_code=400, detail="Decisión inválida.")
    job = _get_job(job_id)
    for relation in job.get("relations", []):
        if relation["id"] == relation_id:
            relation["status"] = decision
            return {"ok": True, "status": decision}
    raise HTTPException(status_code=404, detail="Relación no encontrada.")


@app.post("/api/jobs/{job_id}/pubchem/search")
def pubchem_lookup(job_id: str, payload: PubChemSearchPayload):
    job = _get_job(job_id)
    try:
        matches = search_compound(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"No fue posible consultar PubChem: {exc}",
        ) from exc

    key = payload.name.casefold().strip()
    job["pubchem_searches"][key] = matches
    return {
        "query": payload.name,
        "matches": matches,
        "total": len(matches),
        "message": (
            "Selecciona el CID que corresponda al colorante del artículo."
            if matches else
            "PubChem no devolvió coincidencias para este nombre. Prueba con un sinónimo o nombre químico."
        ),
    }


@app.post("/api/jobs/{job_id}/pubchem/auto")
def pubchem_auto(job_id: str, payload: PubChemSearchPayload):
    """Auto-select only when one PubChem CID has an exact name/synonym match.

    Ambiguous or approximate results are returned for explicit human selection.
    """
    job = _get_job(job_id)
    key = payload.name.casefold().strip()
    existing = _selected_pubchem_for_name(job, payload.name)
    if existing:
        return {"status": "selected", "selected": existing, "matches": [existing],
                "message": "La identidad química ya está asociada a este colorante."}
    try:
        matches = search_compound(payload.name)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"No fue posible consultar PubChem: {exc}") from exc
    exact = _exact_pubchem_matches(payload.name, matches)
    job.setdefault("pubchem_searches", {})[key] = matches
    if len(exact) == 1:
        selected = exact[0]
        job.setdefault("pubchem_selected", {})[key] = selected
        return {"status": "auto_selected", "selected": selected, "matches": matches,
                "message": "Coincidencia exacta y única de nombre/sinónimo en PubChem. Puedes cambiar el compuesto si el artículo indica otro."}
    if not matches:
        return {"status": "not_found", "selected": None, "matches": [],
                "message": "PubChem no devolvió coincidencias. Puedes buscar manualmente otro sinónimo."}
    return {"status": "needs_confirmation", "selected": None, "matches": matches,
            "message": "Hay varias coincidencias o ninguna coincidencia exacta única. Selecciona el CID que corresponda al artículo."}


@app.post("/api/jobs/{job_id}/pubchem/select")
def pubchem_select(job_id: str, payload: PubChemSelectPayload):
    job = _get_job(job_id)
    key = payload.name.casefold().strip()
    matches = job["pubchem_searches"].get(key, [])
    selected = next((item for item in matches if int(item["cid"]) == payload.cid), None)
    if selected is None:
        raise HTTPException(
            status_code=400,
            detail="El CID no pertenece a los resultados consultados. Busca nuevamente y selecciona una coincidencia.",
        )

    job["pubchem_selected"][key] = selected
    return {"ok": True, "selected": selected}


@app.get("/api/jobs/{job_id}/pubchem/selections")
def pubchem_selections(job_id: str):
    job = _get_job(job_id)
    return {"selections": list(job["pubchem_selected"].values())}


@app.get("/api/jobs/{job_id}/export/{kind}")
def export_csv(job_id: str, kind: str):
    # This route is registered before the explicit xlsx path, so dispatch it here.
    if kind == "xlsx":
        return export_xlsx(job_id)
    job = _get_job(job_id)
    tables = {
        "articles": (
            job["articles"],
            ["pmid", "title", "abstract", "doi", "year", "has_abstract", "model"],
        ),
        "entities": (
            job.get("entities", []),
            ["PMID", "Title", "DOI", "Year", "Sentence_number", "Sentence", "Entity", "Label", "Start", "End", "model"],
        ),
        "entities_by_article": (
            _wide_article_rows(job),
            _wide_article_fields(),
        ),
        "relations": (
            job.get("relations", []),
            [
                "id", "pmid", "title", "doi", "year", "sentence_number", "dye", "percentage",
                "measurement", "condition", "qualifier", "method", "evidence", "status", "model",
            ],
        ),
        "organism_dye_relations": (
            [
                {"pmid": record.get("pmid", ""), "title": record.get("title", ""),
                 "year": record.get("year", ""), "sentence_number": record.get("sentence_number", ""),
                 "dye": relation.get("left", ""), "organism": relation.get("right", ""),
                 "organism_label": relation.get("right_label", "ORGANISM"),
                 "evidence": record.get("sentence", ""), "association_basis": record.get("method", ""),
                 "status": "PROVISIONAL", "article_count": relation.get("article_count", 0)}
                for relation in _build_relationship_map(job, "dye-organism")["relations"]
                for record in relation.get("records", [])
            ],
            ["pmid", "title", "year", "sentence_number", "dye", "organism", "organism_label",
             "evidence", "association_basis", "status", "article_count"],
        ),
    }
    if kind not in tables:
        raise HTTPException(status_code=404, detail="Tipo de exportación inválido.")
    rows, fields = tables[kind]
    rows = [dict(row, model=job.get("model") or "") for row in rows]
    return _csv_response(rows, f"{kind}_{job_id[:8]}.csv", fields)


@app.get("/api/jobs/{job_id}/export/relationship-map/{kind}")
def export_relationship_map(job_id: str, kind: str):
    data = _build_relationship_map(_get_job(job_id), kind)
    rows = []
    for relation in data["relations"]:
        for record in relation.get("records", []) or [{}]:
            rows.append({
                "relationship": data["label"],
                "left_entity": relation["left"],
                "left_label": relation["left_label"],
                "left_aliases": "; ".join(relation.get("left_aliases", [])),
                "right_entity": relation["right"],
                "right_label": relation["right_label"],
                "right_aliases": "; ".join(relation.get("right_aliases", [])),
                "mentions": relation["mentions"],
                "article_count": relation["article_count"],
                "pmid": record.get("pmid", ""),
                "title": record.get("title", ""),
                "year": record.get("year", ""),
                "sentence_number": record.get("sentence_number", ""),
                "evidence": record.get("sentence", ""),
                "measurement": record.get("measurement", ""),
                "condition": record.get("condition", ""),
                "method": record.get("method", ""),
                "status": record.get("status", "PROVISIONAL"),
                "model": _get_job(job_id).get("model") or "",
            })
    fields = [
        "relationship", "left_entity", "left_label", "left_aliases", "right_entity", "right_label", "right_aliases",
        "mentions", "article_count", "pmid", "title", "year", "sentence_number",
        "evidence", "measurement", "condition", "method", "status", "model",
    ]
    return _csv_response(rows, f"{kind}_{job_id[:8]}.csv", fields)


def export_xlsx(job_id: str):
    job = _get_job(job_id)
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
    except ImportError as exc:
        raise HTTPException(
            status_code=501,
            detail="Instala openpyxl para exportar Excel: pip install openpyxl",
        ) from exc

    workbook = Workbook()
    info = workbook.active
    info.title = "Run info"
    metadata = [
        ("Job ID", job["id"]),
        ("PubMed query", job["query"]),
        ("Created at", job["created_at"]),
        ("NER model", job.get("model") or "Not processed"),
        ("Validation precision (%)", (job.get("model_metrics") or {}).get("precision", "")),
        ("Validation recall (%)", (job.get("model_metrics") or {}).get("recall", "")),
        ("Validation F1 (%)", (job.get("model_metrics") or {}).get("f1", "")),
        ("Validation Macro F1 (%)", (job.get("model_metrics") or {}).get("macro_f1", "")),
        ("Storage", "In-memory session; download before stopping the server"),
    ]
    for row in metadata:
        info.append(list(row))
    info.column_dimensions["A"].width = 30
    info.column_dimensions["B"].width = 90
    for cell in info["A"]:
        cell.font = Font(bold=True, color="12354A")

    sheets = [
        (
            "Abstracts",
            job["articles"],
            ["pmid", "title", "abstract", "doi", "year", "has_abstract", "model"],
        ),
        (
            "Abstracts + NER",
            _wide_article_rows(job),
            _wide_article_fields(),
        ),
        (
            "Entity Mentions",
            job.get("entities", []),
            ["PMID", "Title", "DOI", "Year", "Sentence_number", "Sentence", "Entity", "Label", "Start", "End", "model"],
        ),
        (
            "Relations",
            job.get("relations", []),
            [
                "id", "pmid", "title", "doi", "year", "sentence_number", "dye", "percentage",
                "measurement", "condition", "qualifier", "method", "evidence", "status", "model",
            ],
        ),
        (
            "Dye-Organism",
            [
                {"pmid": record.get("pmid", ""), "title": record.get("title", ""),
                 "year": record.get("year", ""), "sentence_number": record.get("sentence_number", ""),
                 "dye": relation.get("left", ""), "organism": relation.get("right", ""),
                 "dye_aliases": "; ".join(relation.get("left_aliases", [])),
                 "organism_aliases": "; ".join(relation.get("right_aliases", [])),
                 "organism_label": relation.get("right_label", "ORGANISM"),
                 "evidence": record.get("sentence", ""), "association_basis": record.get("method", ""),
                 "status": "PROVISIONAL"}
                for relation in _build_relationship_map(job, "dye-organism")["relations"]
                for record in relation.get("records", [])
            ],
            ["pmid", "title", "year", "sentence_number", "dye", "dye_aliases", "organism", "organism_aliases", "organism_label",
             "evidence", "association_basis", "status", "model"],
        ),
        (
            "PubChem",
            list(job["pubchem_selected"].values()),
            [
                "cid", "title", "query", "molecular_formula", "molecular_weight",
                "iupac_name", "canonical_smiles", "isomeric_smiles", "pubchem_url",
            ],
        ),
    ]

    for sheet_name, rows, fields in sheets:
        ws = workbook.create_sheet(title=sheet_name)
        ws.append(fields)
        for row in rows:
            values = dict(row)
            values["model"] = job.get("model") or ""
            ws.append([values.get(field, "") for field in fields])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="12354A")
            cell.alignment = Alignment(vertical="center")
        for column_cells in ws.columns:
            max_len = min(max(len(str(c.value or "")) for c in column_cells) + 2, 55)
            ws.column_dimensions[column_cells[0].column_letter].width = max(12, max_len)

    # Candidate three-stage pathways for the Sankey visualization.
    pathway_data = _build_sankey_paths(job)
    ws = workbook.create_sheet(title="Organism-Enzyme-Dye")
    pathway_fields = ["organism", "enzyme", "dye", "article_count", "mentions", "pmid", "title", "year", "sentence_number", "evidence", "method"]
    ws.append(pathway_fields)
    for pathway in pathway_data["paths"]:
        for record in pathway.get("records", []) or [{}]:
            ws.append([pathway.get("organism", ""), pathway.get("enzyme", ""), pathway.get("dye", ""),
                       pathway.get("article_count", 0), pathway.get("mentions", 0), record.get("pmid", ""),
                       record.get("title", ""), record.get("year", ""), record.get("sentence_number", ""),
                       record.get("sentence", ""), record.get("method", "")])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="12354A")
    for column_cells in ws.columns:
        max_len = min(max(len(str(c.value or "")) for c in column_cells) + 2, 55)
        ws.column_dimensions[column_cells[0].column_letter].width = max(12, max_len)

    # Add the two additional selectable co-occurrence maps to the workbook.
    for kind, sheet_name in (("organism-enzyme", "Organism-Enzyme"), ("dye-enzyme", "Dye-Enzyme")):
        mapped = _build_relationship_map(job, kind)
        ws = workbook.create_sheet(title=sheet_name)
        fields = ["left_entity", "left_label", "left_aliases", "right_entity", "right_label", "right_aliases", "article_count",
                  "mentions", "pmid", "title", "year", "sentence_number", "evidence", "method", "status"]
        ws.append(fields)
        for relation in mapped["relations"]:
            for record in relation.get("records", []) or [{}]:
                ws.append([
                    relation.get("left", ""), relation.get("left_label", ""),
                    "; ".join(relation.get("left_aliases", [])),
                    relation.get("right", ""), relation.get("right_label", ""),
                    "; ".join(relation.get("right_aliases", [])),
                    relation.get("article_count", 0), relation.get("mentions", 0),
                    record.get("pmid", ""), record.get("title", ""), record.get("year", ""),
                    record.get("sentence_number", ""), record.get("sentence", ""),
                    record.get("method", ""), record.get("status", "PROVISIONAL"),
                ])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="12354A")
            cell.alignment = Alignment(vertical="center")
        for column_cells in ws.columns:
            max_len = min(max(len(str(c.value or "")) for c in column_cells) + 2, 55)
            ws.column_dimensions[column_cells[0].column_letter].width = max(12, max_len)

    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    return Response(
        content=output.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="fungal_dye_results_{job_id[:8]}.xlsx"'
        },
    )
