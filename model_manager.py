"""Model registry for the three locally trained scientific NER models."""
import os
from pathlib import Path
from functools import lru_cache

APP_DIR = Path(__file__).resolve().parent


def find_project_root():
    """Find the project folder containing ner_model_output."""
    for candidate in (APP_DIR, *APP_DIR.parents):
        if (candidate / "ner_model_output").is_dir():
            return candidate
    # The supplied project has historically been nested two folders below
    # projecto_python; this fallback also works before model folders are copied.
    return APP_DIR.parents[2] if len(APP_DIR.parents) > 2 else APP_DIR.parent


PROJECT_ROOT = find_project_root()
NER_DIR = PROJECT_ROOT / "ner_model_output"

MODEL_REGISTRY = {
    "V1": {
        "name": "NER V1",
        "path": NER_DIR / "model-best",
        "precision": 86.70,
        "recall": 81.45,
        "f1": 83.99,
        "macro_f1": 78.33,
        "focus": "Mayor precisión y F1 general",
    },
    "V2": {
        "name": "NER V2",
        "path": NER_DIR / "model-best-v2",
        "precision": 85.59,
        "recall": 81.45,
        "f1": 83.47,
        "macro_f1": 81.91,
        "focus": "Mejor equilibrio entre las diez categorías",
    },
    "V3": {
        "name": "NER V3",
        "path": NER_DIR / "model-best-v3",
        "precision": 84.52,
        "recall": 81.45,
        "f1": 82.96,
        "macro_f1": 75.51,
        "focus": "Mejor F1 promedio en DYE y PERCENTAGE",
    },
}

DEFAULT_MODEL = "V3"


def model_path(model_key=None):
    """Return a registered model path or the legacy custom environment path."""
    if model_key is not None:
        key = str(model_key).upper()
        if key not in MODEL_REGISTRY:
            raise ValueError(f"Modelo desconocido: {model_key}. Usa V1, V2 o V3.")
        return MODEL_REGISTRY[key]["path"]

    custom = os.getenv("SPACY_MODEL_PATH", "").strip()
    if custom:
        return Path(custom)
    return MODEL_REGISTRY[DEFAULT_MODEL]["path"]


def model_options():
    options = []
    for key, spec in MODEL_REGISTRY.items():
        options.append({
            "key": key,
            "name": spec["name"],
            "available": spec["path"].is_dir(),
            "path": str(spec["path"]),
            "precision": spec["precision"],
            "recall": spec["recall"],
            "f1": spec["f1"],
            "macro_f1": spec["macro_f1"],
            "focus": spec["focus"],
            "recommended": key == DEFAULT_MODEL,
        })
    return options


@lru_cache(maxsize=3)
def _load_cached(path_string):
    import spacy

    path = Path(path_string)
    if not path.exists():
        raise RuntimeError(
            f"Modelo spaCy no encontrado: {path}. "
            "Comprueba que model-best, model-best-v2 y model-best-v3 "
            "estén dentro de ner_model_output."
        )
    try:
        nlp = spacy.load(str(path))
    except Exception as exc:
        raise RuntimeError(f"No se pudo cargar el modelo spaCy {path}: {exc}") from exc

    if "ner" not in nlp.pipe_names:
        raise RuntimeError(f"El modelo {path} no contiene el componente ner.")

    if not any(nlp.has_pipe(x) for x in ("parser", "senter", "sentencizer")):
        nlp.add_pipe("sentencizer")

    return nlp


def load_spacy_model(model_key=None):
    path = model_path(model_key)
    return _load_cached(str(path.resolve()))
