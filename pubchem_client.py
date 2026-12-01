"""Small, conservative PubChem PUG REST client for dye structure lookup.

A PubChem hit is a candidate, not proof that the article's dye mention
uniquely identifies that chemical. The user must confirm a CID.
"""
from functools import lru_cache
from urllib.parse import quote

import requests

BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug"
TIMEOUT = 25
MAX_RESULTS = 5


def _get_json(url):
    response = requests.get(
        url,
        headers={"User-Agent": "FungalDyeLab/1.0 (research prototype)"},
        timeout=TIMEOUT,
    )
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()


@lru_cache(maxsize=128)
def search_compound(name):
    """Search PubChem by dye name and return up to five candidate CIDs."""
    name = " ".join(str(name or "").split())
    if len(name) < 2:
        raise ValueError("Escribe un nombre de colorante de al menos dos caracteres.")
    if len(name) > 180:
        raise ValueError("El nombre del colorante es demasiado largo.")

    encoded = quote(name, safe="")
    cid_data = _get_json(f"{BASE}/compound/name/{encoded}/cids/JSON")

    if not cid_data:
        return []

    cids = cid_data.get("IdentifierList", {}).get("CID", [])[:MAX_RESULTS]
    if not cids:
        return []

    cid_path = ",".join(str(int(cid)) for cid in cids)
    properties = {}
    synonyms = {}

    property_fields = (
        "Title,MolecularFormula,MolecularWeight,IUPACName,"
        "ConnectivitySMILES,SMILES"
    )
    prop_data = _get_json(
        f"{BASE}/compound/cid/{cid_path}/property/{property_fields}/JSON"
    )
    if prop_data:
        for item in prop_data.get("PropertyTable", {}).get("Properties", []):
            properties[int(item["CID"])] = item

    synonym_data = _get_json(
        f"{BASE}/compound/cid/{cid_path}/synonyms/JSON"
    )
    if synonym_data:
        for item in synonym_data.get("InformationList", {}).get("Information", []):
            values = item.get("Synonym", []) or []
            synonyms[int(item["CID"])] = values

    matches = []
    for cid in cids:
        cid = int(cid)
        prop = properties.get(cid, {})
        syns = synonyms.get(cid, [])
        title = syns[0] if syns else (prop.get("IUPACName") or name)

        matches.append({
            "cid": cid,
            "title": prop.get("Title") or title,
            "query": name,
            "molecular_formula": prop.get("MolecularFormula", ""),
            "molecular_weight": prop.get("MolecularWeight", ""),
            "iupac_name": prop.get("IUPACName", ""),
            "canonical_smiles": prop.get("ConnectivitySMILES", ""),
            "isomeric_smiles": prop.get("SMILES", ""),
            "image_url": (
                f"https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{cid}/PNG?image_size=large"
            ),
            "pubchem_url": f"https://pubchem.ncbi.nlm.nih.gov/compound/{cid}",
            "synonyms": syns[:12],
        })

    return matches
