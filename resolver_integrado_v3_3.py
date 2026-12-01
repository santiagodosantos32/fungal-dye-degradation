"""Resolver DYE–PERCENTAGE v3.3 (integral y conservador).

Conserva las salidas de v3.2.1 y propone relaciones adicionales con
trazabilidad de evidencia y condiciones, SIN convertir propuestas en validadas.

Windows:
 py resolver_integrado_v3_3.py --input "C:\\Users\\Admin\\Desktop\\linux_prueba\\projecto_python\\relation_extraction\\relation_candidates.csv"

Requisitos: pandas; resolver_integrado_v3_2_1.py en la misma carpeta.
"""
import argparse
from collections import defaultdict
import re
from pathlib import Path
import pandas as pd
import resolver_integrado_v3_2_1 as old

DEFAULT = Path(__file__).resolve().parent / 'relation_extraction' / 'relation_candidates.csv'
M = r'(?:(?:>|<|≥|≤|~|∼)\s*|(?:more than|over|above|at least|nearly|approximately|about|up to|less than)\s+)?\d+(?:\.\d+)?\s*(?:[-–—]|\bto\b)\s*\d+(?:\.\d+)?\s*%|(?:(?:>|<|≥|≤|~|∼)\s*|(?:more than|over|above|at least|nearly|approximately|about|up to|less than)\s+)?\d+(?:\.\d+)?\s*%'
RX_PERCENT = re.compile(M, re.I)
RX_NUMBER = re.compile(r'\d+(?:\.\d+)?')
PERF = re.compile(r'decolou?r|decolor|degrad|remov|adsorp|color intensity|colour intensity|efficien|dye removal', re.I)
NEGATIVE = re.compile(r'moisture|yield recovery|relative abundance|enzyme inactivation|NSAF|humidity|enzyme activity|residual activity|cellulase activity|laccase activity|concentration|immobilization time',re.I)
BAD_PCT_LOCAL = re.compile(r'\b(?:alginate|biochar|CaCl|Tween|mycelium suspension|humidity|moisture|enzyme activity|concentration|yield recovery|relative abundance)\b',re.I)

def fmt(raw):
    s=re.sub(r'\s+',' ',str(raw)).strip().replace('∼','~').replace('–','-').replace('—','-')
    if re.search(r'\bto\b',s,re.I) and re.search(r'\d\s+to\s+\d',s):s=re.sub(r'\s+to\s+','-',s,flags=re.I)
    # keep number range and sign exactly; semantic qualifiers should survive
    for prefix, symbol in [('more than','>'),('greater than','>'),('over','>'),('above','>'),('at least','≥'),('nearly','~'),('near','~'),('approximately','~'),('about','~'),('up to','≤'),('less than','<')]:
        if s.lower().startswith(prefix+' '):s=symbol+s[len(prefix):].strip();break
    return re.sub(r'\s*([-<>≥≤~])\s*',r'\1',s).replace(' ','')

def canonical(p):
    s=fmt(p);return s.replace('<=','≤').replace('>=','≥')

def spans(s):
    result=[]
    for m in RX_PERCENT.finditer(s):
        v=fmt(m.group())
        left=s[max(0,m.start()-23):m.start()]
        if not v.startswith(('>','<','≥','≤','~')):
            if re.search(r'\b(?:near|nearly|approximately|about)\s*$',left,re.I):v='~'+v
            elif re.search(r'\b(?:up to)\s*$',left,re.I):v='≤'+v
            elif re.search(r'\b(?:more than|over|above)\s*$',left,re.I):v='>'+v
        result.append({'start':m.start(),'end':m.end(),'value':v,'raw':m.group()})
    # n, n and n% : shared percent sign; avoid matching numbers from other contexts
    shared=re.compile(r'(?<![\w.])(?:\d+(?:\.\d+)?\s*(?:,\s*(?:and\s+)?|\band\s+)){1,}\d+(?:\.\d+)?\s*%',re.I)
    for m in shared.finditer(s):
        for n in list(RX_NUMBER.finditer(m.group()))[:-1]:
            pos=m.start()+n.start()
            if not any(x['start']<=pos<x['end'] for x in result):result.append({'start':pos,'end':m.start()+n.end(),'value':n.group()+'%','raw':n.group()})
    # Percentage ranges reported as 40%-80% represent one range, not two outcomes.
    ranges=list(re.finditer(r'(?<![\w.])(?P<a>\d+(?:\.\d+)?)\s*%\s*[-–—]\s*(?P<b>\d+(?:\.\d+)?)\s*%',s,re.I))
    for m in ranges:
        result=[x for x in result if not (m.start() <= x['start'] < m.end())]
        result.append({'start':m.start(),'end':m.end(),'value':m.group('a')+'-'+m.group('b')+'%','raw':m.group()})
    # 'between 30% and 50%' denotes a range only if 'between' immediately precedes it.
    for m in re.finditer(r'(?P<a>\d+(?:\.\d+)?)\s*%\s+and\s+(?P<b>\d+(?:\.\d+)?)\s*%',s,re.I):
        if re.search(r'\bbetween\s*$',s[max(0,m.start()-18):m.start()],re.I):
            result=[x for x in result if not (m.start()<=x['start']<m.end())]
            result.append({'start':m.start(),'end':m.end(),'value':m.group('a')+'-'+m.group('b')+'%','raw':m.group()})
    return sorted(result,key=lambda x:x['start'])

def dye_spans(g,s):
    found=old.dyes_in_sentence(g,s)
    return [{'start':a,'end':b,'name':v} for a,b,v in found]

def in_bad_local(s,p):
    # Local to numeric mention; avoid conditions such as 3% alginate mixed with 96% removal
    left=s[max(0,p['start']-35):p['start']]
    right=s[p['end']:min(len(s),p['end']+27)]
    if BAD_PCT_LOCAL.search(right) and not PERF.search(right):return True
    if re.search(r'\b(?:tween|alginate|biochar|cacl|moisture|humidity)\b',right,re.I):return True
    if re.search(r'\b(?:sodium alginate|biochar|mycelium suspension|CaCl|moisture|containing|supplemented with|glucose)\b',left,re.I):return True
    return False

def add(out,s,d,p,method,condition='',priority=1):
    if in_bad_local(s,p):return
    if re.search(r'\b(?:mixture|mixed dyes|dye mixture)\b',s,re.I):return
    d['name']=d['name'].rstrip('.,;:')
    # no global bare co-occurrence: rule must name an explicit association
    ev=s[max(0,min(d['start'],p['start'])-40):min(len(s),max(d['end'],p['end'])+45)]
    out.append({'Resolved_Dye':d['name'],'Resolved_Percentage':p['value'], 'Resolution_Method':method,
                'Evidence':ev,'Experimental_Context':condition,'_priority':priority,'_dstart':d['start'],'_pstart':p['start']})

def nearest_dye_before(ds,pos,maxdist=125):
    x=[d for d in ds if d['end']<=pos and pos-d['end']<=maxdist]
    return max(x,key=lambda d:d['end']) if x else None

def extract_patterns(g):
    s=old.norm(g.iloc[0]['Sentence']); ds=dye_spans(g,s);ps=spans(s);out=[]
    if not ds or not ps:return []
    # Percentage change in efficiency is NOT an absolute decolorization result.
    if re.search(r'\b(?:increased|decreased|reduced|declined)\s+by\s+\d',s,re.I):return []
    # Candidate-NER errors: soil samples, percentages of enzymatic inactivity or mixtures.
    ds=[d for d in ds if not re.search(r'^(?:soil\b|bagasse\b|enzyme\b)',d['name'],re.I)]
    if not ds:return []
    def p_overlap(a,b):return [p for p in ps if a<=p['start']<b]
    # 1. Dye decolorization (from X% to Y%) or Dye (from X% to Y%)
    pat=re.compile(r'\bfrom\s*('+M+r')\s+to\s*('+M+r')',re.I)
    for m in pat.finditer(s):
        d=nearest_dye_before(ds,m.start(),135)
        if not d:continue
        bridge=s[d['end']:m.start()]
        if re.search(r'\b(?:whereas|but|however|except|excluding)\b',bridge,re.I):continue
        if not (PERF.search(s[max(0,d['start']-45):m.start()]) or PERF.search(s[m.end():m.end()+55])):continue
        vals=p_overlap(m.start(),m.end());
        if len(vals)!=2:continue
        add(out,s,d,vals[0],'BEFORE_AFTER','before treatment',4)
        add(out,s,d,vals[1],'BEFORE_AFTER','after treatment',4)
    # 2. 'Dye decolorization (90%) compared ... (40%)' multi conditions
    for d in ds:
        start=d['end']; hi=min(len(s),start+115)
        segment=s[start:hi]
        if not PERF.search(segment[:65]):continue
        primary=re.search(r'\(\s*('+M+r')\s*\)',segment,re.I)
        if primary:
            vals=p_overlap(start+primary.start(),start+primary.end())
            if len(vals)==1:add(out,s,d,vals[0],'DYE_OUTCOME_PAREN','reported treatment',3)
            after=s[start+primary.end():min(len(s),start+250)]
            cm=re.search(r'\bcompared\s+to\b.{0,100}?\(\s*('+M+r')\s*\)',after,re.I)
            if cm:
                vals=p_overlap(start+primary.end()+cm.start(),start+primary.end()+cm.end())
                if len(vals)==1:add(out,s,d,vals[0],'SAME_DYE_COMPARISON',after[cm.start():cm.end()].strip(),3)
    # 3. Performance noun before dye with trailing percent: 'removal of Dye was 96%' or 'dye decolorization ... (90%)'
    for d in ds:
        for p in ps:
            if abs(d['start']-p['start'])>125:continue
            if p['start']>=d['end']:
                between=s[d['end']:p['start']]
                if re.search(r'\b(?:while|whereas|but|although|except)\b',between,re.I):continue
                if any(d2 is not d and d2['start']>=d['end'] and d2['start']<p['start'] for d2 in ds):continue
                if any(q is not p and q['start']>=d['end'] and q['start']<p['start'] for q in ps):continue
                lead=s[max(0,d['start']-38):d['start']]
                cond=bool(PERF.search(between) or (PERF.search(lead) and re.search(r'\b(?:was|were|reached|achieved|of|at|with|in|to|by|,|\(|\))\b',between,re.I)))
                if cond and not NEGATIVE.search(between):
                    # A nearby percentage is insufficient in multi-dye sentences.
                    # For such contexts rely on ordered lists or direct syntax.
                    if len(ds)==1 and len(ps)==1 and not re.search(r'\b(?:whereas|while|however|except)\b',s,re.I):
                        add(out,s,d,p,'LOCAL_OUTCOME','',2)
            else:
                between=s[p['end']:d['start']]
                if len(between)>43 or not re.search(r'^\s*(?:(?:decolou?r\w*|decolor\w*|removal|degradation)\s+)?(?:of|for|on|by)\s*$',between,re.I):continue
                # Do not pair the last percentage of a list with its first dye;
                # no co-occurrence acceptance for non-dyes/chemistry concentrations.
                prior=[q for q in ps if q['end']<=p['start'] and p['start']-q['end']<110]
                if prior or len(ds)>1 and len(ps)>2:continue
                if re.search(r'\b(?:soil|pyrene|organic matter|chromium|inactivation|lignin)\b',s[max(0,p['start']-95):d['end']],re.I):continue
                if PERF.search(s[max(0,p['start']-95):p['start']]) or PERF.search(s[d['end']:d['end']+75]):
                    add(out,s,d,p,'PERCENT_OUTCOME_OF_DYE','',3)
    # 4. Multi-condition percentages are only emitted by explicit patterns
    # (from/to or anchored comparison), never by generic same-sentence proximity.
    # 5. Respectively. Extract ordered lists from the same performance phrase, avoid later concentrations
    for rm in re.finditer(r'\brespectively\b',s,re.I):
        prefix=s[max(0,rm.start()-360):rm.start()]
        # % list before for and dye list after, ensure count matches
        for fm in re.finditer(r'\bfor\b',prefix,re.I):
            fidx=max(0,rm.start()-360)+fm.start()
            left=[p for p in ps if p['end']<=fidx and fidx-p['end']<90]
            right=[d for d in ds if d['start']>fidx and d['end']<rm.start()]
            if not left or not right:continue
            # require list spans (compact), verify no intervening extra lists
            if len(left)!=len(right) or len(left)<2:continue
            if left[-1]['end']-left[0]['start']>120 or right[-1]['end']-right[0]['start']>220:continue
            if any(p['start']>=fidx and p['start']<rm.start() for p in ps):continue
            between=s[left[-1]['end']:right[0]['start']]
            if not re.search(r'\bfor\b',between,re.I):continue
            if not PERF.search(s[max(0,left[0]['start']-140):right[-1]['end']]):continue
            for d,p in zip(right,left):add(out,s,d,p,'ORDERED_RESULTS_FOR_DYES','respectively',5)
            break
    # 6. Values before paired dyes are handled only if a single contiguous
    # ordered enumeration is demonstrable; otherwise abstain.
    # 6. Ordered percentage / dye lists: pair by LIST position, not candidate row.
    # Alias mentions in parentheses do not count as additional dyes.
    collapsed=[]
    for d in ds:
        if collapsed and re.fullmatch(r'\s*\(\s*'+re.escape(d['name'])+r'\s*\)',s[collapsed[-1]['end']:d['end']],re.I):continue
        collapsed.append(d)
    # Also suppress abbreviated aliases adjacent to longer dye mentions.
    ds_order=[]
    for d in collapsed:
        if ds_order and re.fullmatch(r'\s*\(\s*'+re.escape(d['name'])+r'\s*\)',s[ds_order[-1]['end']:d['end']],re.I):continue
        ds_order.append(d)
    for rm in re.finditer(r'\brespectively\b',s,re.I):
        before=[p for p in ps if p['end']<rm.start()]
        if not before:continue
        # Candidate dye list preceding the percentage list.
        for count in range(2,min(len(ds_order),len(ps),10)+1):
            pp=before[-count:]
            dd=[d for d in ds_order if d['end']<pp[0]['start']]
            if len(dd)<count:continue
            dd=dd[-count:]
            between=s[dd[-1]['end']:pp[0]['start']]
            if len(between)>110 or not PERF.search(s[max(0,dd[0]['start']-80):pp[0]['start']]):continue
            if any(p['start']>pp[-1]['end'] and p['end']<rm.start() for p in ps):continue
            if len(pp)>1 and re.search(r'\b(?:to|between|from)\b',s[pp[0]['start']:pp[-1]['end']],re.I):continue
            if pp[-1]['end']-pp[0]['start']>90:continue
            if re.search(r'\b(?:concentration|glucose|ammonium)\b',between,re.I):continue
            for d,p in zip(dd,pp):add(out,s,d,p,'ORDERED_DYES_THEN_RESULTS','respectively',6)
            break
        # Explicit 'n%, n% for Dye A and Dye B respectively'
        for fm in re.finditer(r'\bfor\b',s[:rm.start()],re.I):
            pp=[p for p in ps if p['end']<=fm.start() and fm.start()-p['end']<=30]
            dd=[d for d in ds_order if fm.end()<d['start']<rm.start()]
            if len(pp)<2 or len(dd)<2:continue
            count=len(dd)
            # The values must be a complete list. Otherwise positional shift
            # (six values, five detected dyes) creates false associations.
            entire_list=[p for p in ps if 0<=fm.start()-p['end']<=100]
            if len(entire_list)!=count:continue
            pp=entire_list
            if len(pp)!=count:continue
            if pp[-1]['end']-pp[0]['start']>120:continue
            if not PERF.search(s[max(0,pp[0]['start']-150):pp[0]['start']]):continue
            for d,p in zip(dd,pp):add(out,s,d,p,'ORDERED_RESULTS_THEN_DYES','respectively',6)
            break
    # 7. Performance percentage in front of dye, including ranges
    # E.g. 'more than 50% of the dye RBBR' and '94% of RB-5'
    for p in ps:
        right=s[p['end']:min(len(s),p['end']+48)]
        m=re.match(r'\s*(?:decolou?r\w*|decolor\w*|degrad\w*|remov\w*)?\s*(?:of|for)\s+(?:the\s+(?:azoic|anthraquinonic|triphenylmethane|dye)\s+)*(?:dye\s+)?',right,re.I)
        if not m:continue
        hits=[d for d in ds_order if p['end']+m.end()<=d['start']<=p['end']+m.end()+25]
        if len(hits)==1 and PERF.search(s[max(0,p['start']-125):p['start']]+s[hits[0]['end']:hits[0]['end']+65]):
            add(out,s,hits[0],p,'PERCENT_OF_DYE_EXPLICIT','',4)
    # 8. One dye with two reported treatment values (no other percentages).
    if len(ds_order)==1 and len(ps)==2 and PERF.search(s):
        d=ds_order[0]
        left=s[max(0,d['start']-100):d['start']]
        right=s[d['end']:min(len(s),d['end']+120)]
        if re.search(r'\b(?:decolorized|decolourized|degraded|removal|decolorization)\b',left+right,re.I):
            if all(abs(p['start']-d['start'])<180 and not in_bad_local(s,p) for p in ps):
                if re.search(r'\b(?:and|compared to|whereas|with|without|respectively)\b',s[min(d['start'],ps[0]['start']):max(d['end'],ps[-1]['end'])],re.I):
                    for p in ps:add(out,s,d,p,'SINGLE_DYE_TWO_TREATMENTS','MULTIPLE_CONDITIONS_REVIEW',2)
    # 9. 'Dye with X% decolourization' in mixed dye lists (each locally anchored).
    for d in ds_order:
        following=[p for p in ps if 0<=p['start']-d['end']<=28]
        if not following:continue
        p=following[0];bridge=s[d['end']:p['start']];after=s[p['end']:p['end']+24]
        if re.fullmatch(r'\s*,?\s*with\s*',bridge,re.I) and PERF.search(after):
            add(out,s,d,p,'DYE_WITH_PERCENT_OUTCOME','',5)
    # 10. Known product dye names without candidates are NOT fabricated. Flag for gold review.
    # merge identical (dye, percentage), preference by strongest evidence
    bykey={}
    for row in out:
        k=(row['Resolved_Dye'].casefold(),canonical(row['Resolved_Percentage']))
        if k not in bykey or row['_priority']>bykey[k]['_priority']:bykey[k]=row
    clean=[]
    for r in bykey.values():
        for k in list(r):
            if k.startswith('_'):del r[k]
        clean.append(r)
    return clean

def normalize_key(pmid,sno,dye,pct):return (str(pmid),str(sno),str(dye).strip().casefold(),canonical(pct))

def process(df, reviews, review_details):
    c,base,unresolved,audit,summary,new=old.process(df,reviews,review_details)
    basemap={normalize_key(r['PMID'],r['Sentence_number'],r['Resolved_Dye'],r['Resolved_Percentage']):r for r in base}
    added=[];rejected=[];counts=defaultdict(int)
    for (pmid,sno,sentence),g in c.groupby(['PMID','Sentence_number','Sentence'],dropna=False,sort=False):
        meta={k:old.safe(g.iloc[0].get(k,'')) for k in old.SENT_META}
        for a in extract_patterns(g):
            k=normalize_key(pmid,sno,a['Resolved_Dye'],a['Resolved_Percentage'])
            # review lookup supports earlier Unicode <= notation
            decision=reviews.get(old.key(pmid,sno,a['Resolved_Dye'],a['Resolved_Percentage']))
            if k in basemap:continue
            if decision in ('REJECT','UNCERTAIN'):
                rejected.append({**meta,**a,'Manual_Decision':decision});continue
            rec={**meta,**a,'Source':'V3_3_PATTERN','Resolved_Measurement':old.guess_measurement(sentence,a['Evidence']),
                 'Percentage_Qualifier':old.percentage_qualifier(a['Resolved_Percentage']),
                 'Resolution_Status':'PROPOSED','Validation_Status':'NEW_REVIEW_REQUIRED',
                 'Validation_Scope':'UNVALIDATED','Resolution_Reason':'EXPLICIT_STRUCTURAL_PATTERN'}
            if decision=='ACCEPT':
                rec['Validation_Status']='TEXT_REVIEW_ACCEPT'
                rec['Validation_Scope']='TEXT_ONLY_NOT_INDEPENDENT'
                rec['Experimental_Context']=review_details.get(old.key(pmid,sno,a['Resolved_Dye'],a['Resolved_Percentage']),{}).get('context',a['Experimental_Context'])
            basemap[k]=rec;added.append(rec);counts[a['Resolution_Method']]+=1
    return c,base,added,rejected,audit,summary,dict(counts)

def compare_gold(pred,gold):
    pkeys={normalize_key(r['PMID'],r['Sentence_number'],r['Resolved_Dye'],r['Resolved_Percentage']) for r in pred}
    records=[]
    for _,row in gold.iterrows():
        k=normalize_key(row['PMID'],row['Sentence_number'],row['Resolved_Dye'],row['Resolved_Percentage'])
        records.append({'Reference_ID':row['Reference_ID'],'PMID':row['PMID'],'Sentence_number':row['Sentence_number'],
                        'Resolved_Dye':row['Resolved_Dye'],'Resolved_Percentage':row['Resolved_Percentage'],
                        'Recovered':k in pkeys,'Condition':row.get('Condition','')})
    return pd.DataFrame(records)

def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--input',default=str(DEFAULT));a.add_argument('--out')
    a.add_argument('--gold',help='Gold diagnóstico opcional; no es evaluación independiente')
    a.add_argument('--no-reviews',action='store_true')
    args=a.parse_args();src=Path(args.input)
    if not src.exists():a.error(f'No existe {src}')
    folder=Path(__file__).resolve().parent
    review_files=[] if args.no_reviews else [folder/f for f in (old.REVIEW_PREVIOUS,old.REVIEW_NEW,old.REVIEW_PENDING)]
    reviews=old.read_reviews(review_files);details=old.read_review_details(review_files)
    df=pd.read_csv(src,encoding='utf-8-sig',dtype={'PMID':str,'Sentence_number':str})
    c,base,added,rejected,audit,summary,counts=process(df,reviews,details)
    output=Path(args.out) if args.out else src.parent/'resolved_relations_v3_3'
    output.mkdir(parents=True,exist_ok=True)
    original_keys={normalize_key(r['PMID'],r['Sentence_number'],r['Resolved_Dye'],r['Resolved_Percentage']) for r in base}
    final=base+[r for r in added if normalize_key(r['PMID'],r['Sentence_number'],r['Resolved_Dye'],r['Resolved_Percentage']) not in original_keys]
    with_review=[r for r in final if r.get('Validation_Status')!='TEXT_REVIEW_ACCEPT']
    # partial unresolved must be explicitly identifiable; row-level full sentence unresolved kept separately
    pd.DataFrame(final).to_csv(output/'relations_all_provisional_v3_3.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(with_review).to_csv(output/'new_relations_review_v3_3.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(added).to_csv(output/'new_rule_proposals_v3_3.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(rejected).to_csv(output/'blocked_by_manual_review.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(summary).to_csv(output/'sentence_analysis.csv',index=False,encoding='utf-8-sig')
    pd.DataFrame(audit).to_csv(output/'candidate_audit.csv',index=False,encoding='utf-8-sig')
    print('Original rows:',len(df),'DYE–PERCENTAGE:',len(c),'sentences:',len(summary))
    print('v3.2.1 baseline:',len(base),'new rule proposals:',len(added),'combined provisional:',len(final))
    print('Review pending:',len(with_review),'blocked previous rejects:',len(rejected))
    print('Methods:',counts)
    if args.gold:
        g=pd.read_csv(args.gold,dtype={'PMID':str,'Sentence_number':str})
        cmp=compare_gold(final,g);cmp.to_csv(output/'gold_diagnostic_comparison.csv',index=False,encoding='utf-8-sig')
        print('Diagnostic gold coverage:',int(cmp.Recovered.sum()),'/',len(cmp),'=',round(cmp.Recovered.mean()*100,2),'% (PURPOSIVE SUBSET, NOT GLOBAL RECALL)')
    print('Output:',output)

if __name__=='__main__':main()
