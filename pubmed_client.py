"""Official NCBI E-utilities PubMed retrieval, with bounded batch sizes."""
import os
import time
import xml.etree.ElementTree as ET
import requests

BASE = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'


def _params():
    params = {'tool': 'fungal_dye_nlp_research'}
    if os.getenv('NCBI_EMAIL', '').strip(): params['email'] = os.environ['NCBI_EMAIL'].strip()
    if os.getenv('NCBI_API_KEY', '').strip(): params['api_key'] = os.environ['NCBI_API_KEY'].strip()
    return params


def _call(name, params):
    for trial in range(3):
        try:
            response = requests.get(BASE + name, params={**_params(), **params}, timeout=35)
            if response.status_code in (429, 500, 502, 503, 504):
                response.raise_for_status()
            response.raise_for_status()
            return response
        except (requests.Timeout, requests.ConnectionError, requests.HTTPError):
            if trial == 2: raise
            time.sleep(1.5 * (trial + 1))


def search_abstracts(query: str, limit: int = 25):
    """Return (total_hits, records). Query syntax is passed unmodified to PubMed."""
    if not query or not query.strip(): raise ValueError('La búsqueda de PubMed está vacía.')
    if len(query) > 2000: raise ValueError('La búsqueda supera 2000 caracteres.')
    if limit < 1 or limit > 400: raise ValueError('El límite debe estar entre 1 y 400.')
    result = _call('esearch.fcgi', {'db':'pubmed','term':query,'retmax':limit,'retmode':'json','sort':'relevance'}).json()['esearchresult']
    pmids = result.get('idlist', [])
    if not pmids: return int(result.get('count', 0)), []
    # EFetch batches are intentionally small to limit network load.
    articles = []
    for i in range(0, len(pmids), 50):
        if i: time.sleep(0.37 if not os.getenv('NCBI_API_KEY') else 0.12)
        xml = _call('efetch.fcgi', {'db':'pubmed','id':','.join(pmids[i:i+50]),'retmode':'xml'}).content
        articles.extend(parse_pubmed_xml(xml))
    by_pmid = {r['pmid']:r for r in articles}
    return int(result.get('count', 0)), [by_pmid[id_] for id_ in pmids if id_ in by_pmid]


def _txt(node):
    return ' '.join(''.join(node.itertext()).split()) if node is not None else ''


def parse_pubmed_xml(data):
    root = ET.fromstring(data)
    rows=[]
    for article in root.findall('.//PubmedArticle'):
        pmid=_txt(article.find('./MedlineCitation/PMID'))
        title=_txt(article.find('./MedlineCitation/Article/ArticleTitle'))
        ab=article.findall('./MedlineCitation/Article/Abstract/AbstractText')
        chunks=[]
        for p in ab:
            label=p.attrib.get('Label') or p.attrib.get('NlmCategory','')
            content=_txt(p)
            if content: chunks.append(f'{label}: {content}' if label and label != 'UNASSIGNED' else content)
        abstract=' '.join(chunks).strip()
        doi=''
        for idnode in article.findall('./PubmedData/ArticleIdList/ArticleId'):
            if idnode.attrib.get('IdType')=='doi': doi=_txt(idnode); break
        if not doi:
            for node in article.findall('./MedlineCitation/Article/ELocationID'):
                if node.attrib.get('EIdType')=='doi': doi=_txt(node);break
        year = (_txt(article.find('./MedlineCitation/Article/Journal/JournalIssue/PubDate/Year')) or
                _txt(article.find('./MedlineCitation/Article/Journal/JournalIssue/PubDate/MedlineDate'))[:4])
        if pmid:
            rows.append({'pmid':pmid,'title':title,'abstract':abstract,'doi':doi,'year':year,'has_abstract':bool(abstract)})
    return rows
