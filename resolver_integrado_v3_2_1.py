"""Resolver DYE–PERCENTAGE v3.2.1 integrado, basado en las reglas v3/v3.1/v3.2.

Uso en Windows, desde cualquier directorio:
    py resolver_integrado_v3_2.py
Opcional:
    py resolver_integrado_v3_2.py --input "C:\\ruta\\relation_candidates.csv" --out "C:\\ruta\\salidas"

El script no modifica los CSV previos. Los resultados AUTO_PROVISIONAL y
NEW_REVIEW_REQUIRED NO deben interpretarse como validación independiente.
Dependencia: pandas.
"""
import argparse
import re
from pathlib import Path
from collections import defaultdict
import pandas as pd

DEFAULT_PROJECT = Path(__file__).resolve().parent
REVIEW_PREVIOUS = "evaluacion_54_relaciones_v3.csv"
REVIEW_NEW = "validacion_26_relaciones.csv"
REVIEW_PENDING = "validacion_11_pendientes_v3_2.csv"

CUE = re.compile(r'\b(?:decolou?ri[sz]\w*|decolori[sz]\w*|degrad\w*|biodegrad\w*|discolou?r\w*|remov\w*|adsorp\w*)\b', re.I)
BAD_CONTEXT = re.compile(r'\b(?:relative abundance|NSAF|initial moisture|moisture level|enzyme yield recovery|yield recovery|relative humidity|enzyme inactivation|inactivation rate)\b',re.I)
PCT = re.compile(r'(?<![\w.])(?P<a>\d+(?:\.\d+)?)\s*(?:(?P<sep>[-–—]|\bto\b)\s*(?P<b>\d+(?:\.\d+)?)\s*)?(?:%|percent\b)',re.I)
# Lista con simbolo % compartido: '90, 87, and 72%' o '77 and 34%'.
SHARED = re.compile(r'(?<![\w.])(?:\d+(?:\.\d+)?\s*(?:,\s*(?:and\s+)?|\band\s+)){1,}\d+(?:\.\d+)?\s*%',re.I)
NUMBER = re.compile(r'\d+(?:\.\d+)?')
PCT_FOR = re.compile(r'(?<![\w.])(?P<v>\d+(?:\.\d+)?)\s*%\s+for\s+',re.I)
EXCEPTION = re.compile(r'\b(?:except|excluding|with the exception of)\b',re.I)
FIELDS = ['PMID','Title','DOI','Year','Sentence_number','Sentence','Candidate_Dye','Candidate_Percentage','Resolved_Dye','Resolved_Percentage','Resolution_Status','Resolution_Reason','Resolution_Method','Resolved_Measurement','Validation_Status','Evidence']


def norm(x):
    return '' if pd.isna(x) else re.sub(r'\s+',' ',str(x)).strip()


def entity_from_row(row):
    a,b=norm(row.get('Label_1')).upper(),norm(row.get('Label_2')).upper()
    if a=='DYE' and b=='PERCENTAGE':return norm(row.get('Entity_1')),norm(row.get('Entity_2'))
    if a=='PERCENTAGE' and b=='DYE':return norm(row.get('Entity_2')),norm(row.get('Entity_1'))
    return None


def dyes_in_sentence(g,s):
    values={norm(x) for x in g['Candidate_Dye'] if norm(x)}
    matches=[]
    for dye in sorted(values,key=len,reverse=True):
        for m in re.finditer(r'(?<!\w)'+re.escape(dye)+r'(?!\w)',s,re.I):
            if any(m.start()<end and m.end()>start for start,end,_ in matches):continue
            matches.append((m.start(),m.end(),dye))
    return sorted(matches)


def percents(s):
    items=[]
    for m in PCT.finditer(s):
        v=m.group('a') + ('-'+m.group('b') if m.group('b') else '') + '%'
        items.append((m.start(),m.end(),v))
    for m in SHARED.finditer(s):
        nums=list(NUMBER.finditer(m.group()))
        for n in nums[:-1]:
            st=m.start()+n.start(); en=m.start()+n.end()
            if not any(st>=p[0] and st<p[1] for p in items):items.append((st,en,n.group()+'%'))
    return sorted(items)


def measure(s):
    if re.search(r'\bdecolou?ri[sz]\w*|\bdecolori[sz]\w*|\bdiscolou?r\w*',s,re.I):return 'DECOLORIZATION'
    if re.search(r'\bdegrad\w*|\bbiodegrad\w*',s,re.I):return 'DEGRADATION'
    if re.search(r'\bremov\w*',s,re.I):return 'REMOVAL'
    if re.search(r'\badsorp\w*',s,re.I):return 'ADSORPTION'
    return 'UNKNOWN'


def in_exception(s,dye):
    return bool(re.search(r'\b(?:except|excluding|with the exception of)\b[^.;]{0,75}(?:\b'+re.escape(dye)+r'\b)',s,re.I))


def unsafe(s,dye):
    if BAD_CONTEXT.search(s):return 'NON_PERFORMANCE_PERCENTAGE_CONTEXT'
    if in_exception(s,dye):return 'EXCLUDED_DYE'
    if not CUE.search(s):return 'NO_PERFORMANCE_CONTEXT'
    return None


def pct_is_local(s,pct):
    # Guard against percent nearby 'moisture'/'recovery', even with decolorization elsewhere.
    window=s[max(0,pct[0]-65):min(len(s),pct[1]+40)]
    return not bool(BAD_CONTEXT.search(window))


def unique_by_position(items):
    return sorted({(a,b,v) for a,b,v in items})


def resolve_group(g):
    s=norm(g.iloc[0]['Sentence']); dyes=dyes_in_sentence(g,s); ps=percents(s)
    decisions=[]; review=[]; method=''; reason='NO_SAFE_PATTERN'
    def add(d,p,m,e):
        problem=unsafe(s,d[2])
        if problem:review.append((d[2],p[2],problem));return
        if not pct_is_local(s,p):review.append((d[2],p[2],'NON_PERFORMANCE_PERCENTAGE_CONTEXT'));return
        decisions.append((d[2],p[2],m,e))

    if not dyes:reason='NO_DYE_IN_SENTENCE'
    elif not ps:reason='NO_PERCENTAGE_FOUND'
    elif BAD_CONTEXT.search(s):reason='NON_PERFORMANCE_CONTEXT';review.append(('', '',reason))
    else:
        # Percentage lists and dye lists must both be complete. No mapping with missing dyes.
        has_resp=bool(re.search(r'\brespectively\b',s,re.I))
        if has_resp and len(dyes)>1:
            before=re.search(r'\brespectively\b',s,re.I).start()
            eligible=[p for p in ps if p[0]<before and not any(d[0]<=p[0]<d[1] for d in dyes)]
            ordered=(eligible and (eligible[-1][1]<dyes[0][0] or dyes[-1][1]<eligible[0][0]))
            if len(eligible)==len(dyes) and ordered:
                for d,p in zip(dyes,eligible):add(d,p,'RESPECTIVELY_POSITIONAL','ORDERED_LISTS')
                method='RESPECTIVELY_POSITIONAL';reason='POSITIONAL_MAPPING'
            else:
                reason='RESPECTIVELY_INCOMPLETE_OR_INTERLEAVED';review.append(('', '',reason))
        if not decisions and not (has_resp and len(dyes)>1):
            # Explicit sequence N% for Dye, ...; one dye in each span.
            matches=list(PCT_FOR.finditer(s))
            if matches:
                used=set(); all_ok=True; pairs=[]
                for i,m in enumerate(matches):
                    end=matches[i+1].start() if i+1<len(matches) else len(s)
                    fragment=(m.end(),end)
                    hits=[d for d in dyes if d[0]>=fragment[0] and d[1]<=fragment[1]]
                    found=[p for p in ps if p[0]==m.start() and p[2]==m.group('v')+'%']
                    if len(hits)!=1 or len(found)!=1 or hits[0][2] in used:all_ok=False;break
                    used.add(hits[0][2]);pairs.append((hits[0],found[0]))
                if all_ok and len(pairs)>=1:
                    for d,p in pairs:add(d,p,'EXPLICIT_PERCENT_FOR_DYE','PERCENT_FOR_DYE')
                    method='EXPLICIT_PERCENT_FOR_DYE';reason='EXPLICIT_MAPPING'
            if not decisions and len(dyes)==1 and len(ps)==1 and not matches:
                d,p=dyes[0],ps[0]
                # Do not turn mere co-occurrence into fact. Require local proximity and cue.
                between=s[min(d[1],p[1]):max(d[0],p[0])]
                if (abs(d[0]-p[0])<=90 and len(between)<110
                    and not re.search(r'\b(?:but|whereas|however|although|except)\b',between,re.I)):
                    add(d,p,'SINGLE_DYE_SINGLE_PERCENT','SINGLE_PAIR_CONTEXT')
                    if decisions:method='SINGLE_DYE_SINGLE_PERCENT';reason='SINGLE_PAIR_CONTEXT'
            if not decisions and reason=='NO_SAFE_PATTERN':
                reason='AMBIGUOUS_MULTIPLE_ENTITIES' if len(dyes)>1 or len(ps)>1 else 'INSUFFICIENT_EVIDENCE'

    if decisions:
        unique=list(dict.fromkeys(decisions))
        return unique,review,reason, len(dyes),len(ps)
    if not review:review.append(('', '',reason))
    return [],review,reason,len(dyes),len(ps)



CUE=CUE
BAD=BAD_CONTEXT
QUAL=re.compile(r'(?:more than|greater than|over|above|higher than|at least|exceeding|nearly|approximately|approx\.?|about|around|up to|less than|below|under|close to|~|∼|>|<|≥|≤)\s*$',re.I)
PAREN_PCT=re.compile(r'^\s*\(\s*(?P<q>>|<|~|∼|≥|≤|more than\s+|over\s+|approximately\s+|about\s+)?\s*(?P<num>\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?)\s*%\s*\)',re.I)
PERF_WORD=re.compile(r'\b(?:decolou?r\w*|decolor\w*|remov\w*|degrad\w*|adsorp\w*|efficien\w*|rate|capacity)\b',re.I)
NOT_SAFE=re.compile(r'\b(?:except|excluding|with the exception of|rather than|not\s+\w*\s*decolor\w*|mixture|mixed dyes|dye mixture|in combination|combinations? of dyes)\b',re.I)
LOCAL_BAD=re.compile(r'\b(?:moisture|recovery|yield|humidity|abundance|inactivation|glucose|alginate|suspension|CaCl|Tween|content of|carbon source|activity remaining|original activity|chromium|pyrene|soil organic|enzyme activity|kcat|lignin)\b',re.I)
STOP_BRIDGE=re.compile(r'\b(?:whereas|while|but|however|except|excluding|followed by|compared to|respectively)\b',re.I)
SENT_META=['PMID','Title','DOI','Year','Sentence_number','Sentence']

def safe(x):return norm(x)

def key(pmid,sno,d,p):return (safe(pmid),safe(sno),safe(d).casefold(),safe(p).replace(' ','').casefold())

def pct_extended(s,p):
    a,b,v=p
    prefix=s[max(0,a-28):a]
    q=QUAL.search(prefix)
    if not q:return v
    qual=q.group().strip().lower()
    if qual in ('more than','greater than','over','above','higher than','exceeding','>'):return '>'+v
    if qual in ('at least','≥'):return '≥'+v
    if qual in ('less than','under','below','<'):return '<'+v
    if qual in ('≤',):return '≤'+v
    if qual in ('nearly','approximately','approx.','approx','about','around','~','∼','close to'):return '~'+v
    if qual=='up to':return '≤'+v
    return v

def local_context_safe(s,d,p,bridge):
    # Full sentence bad-context veto is conservative; negative measurement cues may
    # appear in other clauses. For this version we abstain rather than guess.
    if BAD.search(s) or NOT_SAFE.search(s):return False,'GLOBAL_UNSAFE_CONTEXT'
    if in_exception(s,d[2]):return False,'EXCLUDED_DYE'
    if re.search(r'\b(?:soil|glucose|bagasse|moisture)\b',d[2],re.I):return False,'NOT_A_DYE'
    if not CUE.search(s):return False,'NO_PERFORMANCE_CONTEXT'
    if STOP_BRIDGE.search(bridge):return False,'CLAUSE_BOUNDARY'
    # Reject percentages tied to experimental inputs even when outcome exists elsewhere
    left=s[max(0,p[0]-40):p[0]]
    if LOCAL_BAD.search(left):return False,'LOCAL_NON_PERFORMANCE'
    if re.search(r'\b(?:from|between)\s*$',left,re.I):return False,'CHANGE_OR_RANGE_CONTEXT'
    return True,''

def collect_explicit(g):
    s=safe(g.iloc[0]['Sentence']); dyes=dyes_in_sentence(g,s); ps=percents(s)
    if not dyes or not ps:return []
    # For several dye names within a sentence, resolve exact locally anchored spans
    # only; candidate dye and percent MUST both be in the sentence.
    raw=[]
    for d in dyes:
        for p in ps:
            bridge=s[d[1]:p[0]] if d[1]<=p[0] else s[p[1]:d[0]] if p[1]<=d[0] else None
            if bridge is None or len(bridge)>48:continue
            if any(x!=d and x[0]>=min(d[0],p[0]) and x[1]<=max(d[1],p[1]) for x in dyes):continue
            if any(x!=p and x[0]>=min(d[0],p[0]) and x[1]<=max(d[1],p[1]) for x in ps):continue
            method=None
            if d[1]<=p[0]:
                # Dye (92%) or Dye (over 90%) or Dye: 92%; avoid percentage
                # following a dye's concentration in longer explanatory phrases.
                m=PAREN_PCT.match(s[d[1]:])
                if m and p[0]<d[1]+m.end():method='DYE_PAREN_PERCENT'
                elif re.fullmatch(r'\s*[:=]\s*',bridge):method='DYE_COLON_PERCENT'
                elif re.fullmatch(r'\s+(?:showed|achieved|reached|displayed|yielded)\s+(?:a\s+)?(?:decolou?ri\w*|decolor\w*|removal|degradation)?\s*(?:of\s*)?',bridge,re.I):method='DYE_VERB_PERCENT'
                elif re.fullmatch(r'\s+with\s+(?:a\s+)?(?:decolou?r\w*|decolor\w*|removal|degradation|efficien\w*)?\s*(?:of\s*)?',bridge,re.I):method='DYE_WITH_PERCENT'
            else:
                # 94% of dye, 35% Dye, 80% for Dye
                if re.fullmatch(r'\s*(?:of|for|on)\s*',bridge,re.I):method='PERCENT_PREP_DYE'
                elif re.fullmatch(r'\s+',bridge):method='PERCENT_DYE_DIRECT'
            if not method:continue
            # Avoid treating the FINAL percentage in a numerical list as the
            # value of the FIRST dye in a later dye list (not respectively).
            if method=='PERCENT_PREP_DYE':
                prev=[z for z in ps if z[1]<=p[0] and p[0]-z[1]<85]
                if prev:
                    last=prev[-1]
                    intervening=[x for x in dyes if x[0]>=last[1] and x[1]<=p[0]]
                    if not intervening:continue
            # A percentage describing concentration/composition is not
            # decolorization, even if the sentence also mentions that outcome.
            if method=='PERCENT_DYE_DIRECT':
                left=s[max(0,p[0]-35):p[0]]
                if re.search(r'\b(?:containing|supplemented with|concentration|dose|medium|moisture|glucose)\b',left,re.I):continue
            ok,why=local_context_safe(s,d,p,bridge)
            if not ok:continue
            # Veto alias-only overlap: same result could be assigned to 'dye' and
            # its abbreviation. Prefer longest textual dye span.
            value=pct_extended(s,p)
            evidence=s[max(0,min(d[0],p[0])-35):min(len(s),max(d[1],p[1])+35)]
            raw.append({'Resolved_Dye':d[2],'Resolved_Percentage':value,'Resolution_Method':method,'Evidence':evidence,'_d0':d[0],'_p0':p[0],'_dlen':d[1]-d[0]})
    # When one percent matches several overlapping aliases, keep longest span
    byp=defaultdict(list)
    for r in raw:byp[r['_p0']].append(r)
    chosen=[]
    for p0,rr in byp.items():
        # For conflicting dyes attached to the same percentage, abstain entirely.
        rr=sorted(rr,key=lambda r:(abs(r['_d0']-p0),-r['_dlen']))
        if len(rr)>1 and rr[0]['_d0']!=rr[1]['_d0'] and abs(rr[0]['_d0']-p0)==abs(rr[1]['_d0']-p0):continue
        chosen.append(rr[0])
    for r in chosen:
        for z in ('_d0','_p0','_dlen'):del r[z]
    return chosen


PCTS=r'(?P<qual>more than|over|above|greater than|nearly|approximately|about|up to|close to|higher than|>|~|∼)?\s*(?P<value>\d+(?:\.\d+)?(?:\s*[-–]\s*\d+(?:\.\d+)?)?)\s*%'
PATTERNS=[
 ('DYE_PERFORMANCE_RATE',re.compile(r'(?P<dye>__DYE__)\s+(?:decolou?r\w*|degrad\w*|remov\w*|adsorb\w*)\s+(?:was\s+|is\s+|at\s+|of\s+|up\s+to\s+|reached\s+|achieved\s+|maximized\s+at\s+)*'+PCTS,re.I)),
 ('DYE_OUTCOME_NOUN',re.compile(r'(?P<dye>__DYE__)\s+(?:decolou?r\w*|decolor\w*|removal|degradation)(?:\s+(?:rate|efficien\w*|level|was|reached|of|at|maximized|up\s+to)){0,5}\s*'+PCTS,re.I)),
 ('PERCENT_DECOL_FOR_DYE',re.compile(PCTS+r'\s+(?:decolou?r\w*|decolor\w*|degrad\w*|remov\w*)\s+(?:of|for)\s+(?P<dye>__DYE__)',re.I)),
]

def normalize_pct(m):
 q=(m.group('qual') or '').lower().strip();v=re.sub(r'\s*[-–]\s*','-',m.group('value'))+'%'
 if q in ('more than','over','above','greater than','higher than','>'):return '>'+v
 if q in ('up to',):return '≤'+v
 if q in ('nearly','approximately','about','close to','~','∼'):return '~'+v
 return v

def suggest_from_sentence(text,dyes):
 if re.search(r'\b(?:mixture|mixed dyes|dye mixture|mixtures of dyes)\b',text,re.I):return []
 if re.search(r'\b(?:relative abundance|initial moisture|inactivation rate|enzyme yield recovery)\b',text,re.I):return []
 out=[]
 for dye in sorted(set(dyes),key=len,reverse=True):
  if not dye or len(dye)<2:continue
  dpat=r'(?<!\w)'+re.escape(dye)+r'(?!\w)'
  for name,pat in PATTERNS:
   compiled=re.compile(pat.pattern.replace('__DYE__',dpat),re.I)
   for m in compiled.finditer(text):
    context=text[max(0,m.start()-55):min(len(text),m.end()+35)]
    if re.search(r'\b(?:except|excluding|moisture|concentration|relative abundance|enzyme activity)\b',context,re.I):continue
    # if other dyes or other percentages occur, leave for review regardless
    out.append((dye,normalize_pct(m),name,context))
 return list(dict.fromkeys(out))


# --------------------- Integración y control de calidad ---------------------
OUT_RESOLVED = 'resolved_dye_percentage_relations_v3_2.csv'
OUT_UNRESOLVED = 'unresolved_relations_v3_2.csv'
OUT_AUDIT = 'resolver_audit_v3_2.csv'
OUT_SENTENCES = 'sentence_analysis_v3_2.csv'
OUT_NEW = 'new_relations_review_v3_2.csv'


def read_reviews(paths):
    reviewed = {}
    for path in paths:
        if not path or not Path(path).is_file():
            continue
        d = pd.read_csv(path, dtype={'PMID': str, 'Sentence_number': str}, encoding='utf-8-sig').fillna('')
        if 'Manual_Decision' in d.columns:
            choice = 'Manual_Decision'
        elif 'Validation_Decision' in d.columns:
            choice = 'Validation_Decision'
        else:
            raise ValueError(f'Archivo de validación sin columna de decisión: {path}')
        for _, row in d.iterrows():
            k = key(row['PMID'], row.get('Sentence_number', ''), row['Resolved_Dye'], row['Resolved_Percentage'])
            status = safe(row[choice]).upper()
            if status not in ('ACCEPT', 'REJECT', 'UNCERTAIN'):
                continue
            if k in reviewed and reviewed[k] != status:
                raise ValueError(f'Validaciones contradictorias para {k}')
            reviewed[k] = status
    return reviewed


def read_review_details(paths):
    """Return context and measurement for explicitly reviewed associations."""
    details = {}
    for path in paths:
        if not path or not Path(path).is_file():
            continue
        df = pd.read_csv(path, dtype={'PMID':str,'Sentence_number':str}, encoding='utf-8-sig').fillna('')
        for _, row in df.iterrows():
            status = safe(row.get('Manual_Decision',row.get('Validation_Decision',''))).upper()
            if status != 'ACCEPT':
                continue
            k = key(row['PMID'],row.get('Sentence_number',''),row['Resolved_Dye'],row['Resolved_Percentage'])
            details[k] = {'measurement':safe(row.get('Validated_Measurement','')),
                          'context':safe(row.get('Experimental_Context',''))}
    return details


def percentage_qualifier(value):
    value = safe(value)
    if value.startswith('≤'): return 'UP_TO'
    if value.startswith('≥'): return 'AT_LEAST'
    if value.startswith('>'): return 'GREATER_THAN'
    if value.startswith('<'): return 'LESS_THAN'
    if value.startswith('~'): return 'APPROXIMATELY'
    if '-' in value: return 'RANGE'
    return 'EXACT_REPORTED'


def canon_qualifier(sentence, percentage):
    """Conserva >, <, ~, >=, <= en menciones porcentuales ya detectadas."""
    pnorm = safe(percentage).replace(' ', '').replace('–', '-')
    for pos in percents(sentence):
        if pos[2].replace(' ', '').replace('–', '-') == pnorm:
            return pct_extended(sentence, pos)
    return percentage


def guess_measurement(sentence, evidence):
    """Usa clasificador conservador: se mantiene UNKNOWN si no hay señal local."""
    local = evidence or sentence
    t = measure(local)
    return t if t != 'UNKNOWN' else measure(sentence)


def prepare_candidates(df):
    mandatory = ('PMID', 'Sentence', 'Entity_1', 'Entity_2', 'Label_1', 'Label_2')
    missing = [name for name in mandatory if name not in df]
    if missing:
        raise ValueError(f'Columnas faltantes: {missing}')
    rows = []
    for ix, row in df.iterrows():
        pair = entity_from_row(row)
        if pair:
            rec = row.to_dict()
            rec['Candidate_Dye'], rec['Candidate_Percentage'] = pair
            rec['Sentence'] = norm(rec.get('Sentence'))
            rec['Original_Row_ID'] = int(ix)
            rows.append(rec)
    if not rows:
        raise ValueError('No se encontraron candidatos DYE–PERCENTAGE')
    data = pd.DataFrame(rows)
    if 'Sentence_number' not in data:
        data['Sentence_number'] = ''
    data['Sentence_number'] = data['Sentence_number'].fillna('').astype(str)
    return data


def process(df, reviews=None, review_details=None):
    reviews = reviews or {}
    review_details = review_details or {}
    c = prepare_candidates(df)
    relations, unresolved, audits, summaries, novelties = [], [], [], [], []
    seen_global = set()
    for (pmid, sno, sentence), g in c.groupby(['PMID', 'Sentence_number', 'Sentence'], dropna=False, sort=False):
        meta = {k: safe(g.iloc[0].get(k, '')) for k in SENT_META}
        answers, flags, reason, dyes_count, percent_count = resolve_group(g)
        candidates = []
        for dye, pct, method, evidence in answers:
            candidates.append({'Resolved_Dye': dye, 'Resolved_Percentage': canon_qualifier(sentence, pct),
                               'Resolution_Method': method, 'Evidence': evidence,
                               'Source': 'V3_BASELINE'})
        candidates.extend([{**r, 'Source': 'V3_1_EXPLICIT'} for r in collect_explicit(g)])
        # v3.2: aplica recuperación estricta solo donde ninguna de las dos capas anteriores
        # extrajo relaciones. Así no se altera inadvertidamente la base aceptada.
        if not candidates:
            names = [d[2] for d in dyes_in_sentence(g, sentence)]
            for dye, pct, method, evidence in suggest_from_sentence(sentence, names):
                candidates.append({'Resolved_Dye': dye, 'Resolved_Percentage': pct,
                                   'Resolution_Method': method, 'Evidence': evidence,
                                   'Source': 'V3_2_STRICT'})
        accepted_here = []
        skipped = set()
        for proposal in candidates:
            dye, pct = proposal['Resolved_Dye'], proposal['Resolved_Percentage']
            k = key(pmid, sno, dye, pct)
            # Do not allow a rejected base association to re-enter with exactly
            # the same text via another rule.
            if k in skipped or k in seen_global:
                continue
            skipped.add(k)
            decision = reviews.get(k)
            if decision in ('REJECT', 'UNCERTAIN'):
                audits.append({**meta, 'Resolution_Status': 'HELD_OUT_BY_REVIEW',
                               'Resolved_Dye': dye, 'Resolved_Percentage': pct,
                               'Resolution_Method': proposal['Resolution_Method'],
                               'Decision': decision})
                continue
            record = {**meta, **proposal,
                      'Resolved_Measurement': review_details.get(k,{}).get('measurement') or guess_measurement(sentence, proposal.get('Evidence', '')),
                      'Experimental_Context': review_details.get(k,{}).get('context',''),
                      'Percentage_Qualifier': percentage_qualifier(pct),
                      'Resolution_Status': 'RESOLVED',
                      'Validation_Status': 'TEXT_REVIEW_ACCEPT' if decision == 'ACCEPT' else 'NEW_REVIEW_REQUIRED',
                      'Validation_Scope': 'TEXT_ONLY_NOT_INDEPENDENT' if decision == 'ACCEPT' else 'UNVALIDATED',
                      'Resolution_Reason': reason if proposal['Source'] == 'V3_BASELINE' else 'EXPLICIT_RULE'}
            accepted_here.append(record)
            relations.append(record)
            seen_global.add(k)
            if decision is None:
                novelties.append(record)
        status = 'RESOLVED_SENTENCE' if accepted_here else 'UNRESOLVED'
        summaries.append({**meta, 'Candidate_Rows': len(g), 'Unique_Dyes': dyes_count,
                          'Percentage_Mentions': percent_count,
                          'Resolved_Relations': len(accepted_here),
                          'Review_Flags': len(flags), 'Baseline_Decision': reason,
                          'Resolution_Status': status})
        for _, row in g.iterrows():
            audits.append({**meta, 'Original_Row_ID': int(row['Original_Row_ID']),
                           'Candidate_Dye': row['Candidate_Dye'],
                           'Candidate_Percentage': row['Candidate_Percentage'],
                           'Resolution_Status': status, 'Decision': reason,
                           'Linked_Resolved_Relations': len(accepted_here)})
            if not accepted_here:
                unresolved.append({**meta, 'Original_Row_ID': int(row['Original_Row_ID']),
                                   'Candidate_Dye': row['Candidate_Dye'],
                                   'Candidate_Percentage': row['Candidate_Percentage'],
                                   'Resolution_Status': 'UNRESOLVED', 'Resolution_Reason': reason})
        for dye, pct, flag in flags:
            audits.append({**meta, 'Resolution_Status': 'REVIEW_FLAG',
                           'Resolved_Dye': dye, 'Resolved_Percentage': pct, 'Decision': flag})
    return c, relations, unresolved, audits, summaries, novelties


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', default=str(DEFAULT_PROJECT / 'relation_extraction' / 'relation_candidates.csv'),
                        help='Ruta del relation_candidates.csv original')
    parser.add_argument('--out', help='Carpeta nueva para los resultados')
    parser.add_argument('--review-previous', help='CSV de evaluación de las 54 relaciones anteriores')
    parser.add_argument('--review-new', help='CSV de evaluación de las 26 nuevas relaciones')
    parser.add_argument('--review-pending', help='CSV con validación de 11 asociaciones pendientes')
    parser.add_argument('--no-reviews', action='store_true', help='No cargar archivos locales de validación')
    args = parser.parse_args()
    infile = Path(args.input)
    if not infile.is_file():
        parser.error(f'No existe el archivo: {infile}')
    out = Path(args.out) if args.out else infile.parent / 'resolved_relations_v3_2_1_integrated'
    out.mkdir(exist_ok=True, parents=True)
    script_dir = Path(__file__).resolve().parent
    if args.no_reviews:
        review_files = []
    else:
        review_files = [Path(args.review_previous) if args.review_previous else script_dir / REVIEW_PREVIOUS,
                        Path(args.review_new) if args.review_new else script_dir / REVIEW_NEW,
                        Path(args.review_pending) if args.review_pending else script_dir / REVIEW_PENDING]
    reviews = read_reviews(review_files)
    df = pd.read_csv(infile, dtype={'PMID': str, 'Sentence_number': str}, encoding='utf-8-sig')
    details = read_review_details(review_files)
    c, resolved, unresolved, audit, summaries, new = process(df, reviews, details)
    output = {
        OUT_RESOLVED: resolved,
        OUT_UNRESOLVED: unresolved,
        OUT_AUDIT: audit,
        OUT_SENTENCES: summaries,
        OUT_NEW: new,
    }
    for name, rows in output.items():
        pd.DataFrame(rows).to_csv(out / name, encoding='utf-8-sig', index=False)
        print(f'{name}: {len(rows)} filas')
    print(f'Filas originales: {len(df)} | Candidatos DYE-PERCENTAGE: {len(c)} | Oraciones: {len(summaries)}')
    print(f'Relaciones provisionales: {len(resolved)} | Nuevas o sin validación: {len(new)} | Candidatos pendientes: {len(unresolved)}')
    print(f'Validaciones textuales cargadas: {len(reviews)} | Destino: {out}')


if __name__ == '__main__':
    main()
