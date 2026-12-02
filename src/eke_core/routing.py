"""Deterministic topic routing and source-preserving evidence selection."""
from collections import Counter
from copy import deepcopy
import json
import re

# Orthogonal dimensions; extensions can pass a different lexicon to select().
AXES = {
    'rating': {'rated':r'额定|\brated\b','nominal':r'标称|\bnominal\b','typical':r'典型|\btypical\b','measured':r'实测|实际测量|\bmeasured\b','operating':r'工作值|\boperating value\b'},
    'bound': {'max':r'最大|最高|上限|\bmax(?:imum)?\b','min':r'最小|最低|下限|\bmin(?:imum)?\b'},
    'event': {'trigger':r'触发|产生条件|\btrigger','recover':r'恢复条件|清除条件|\b(?:recover|clear)'},
    'flow': {'in':r'输入|\binput\b','out':r'输出|\boutput\b'},
    'scope': {'unit':r'整机|\bwhole (?:unit|system)','module':r'单模块|\bper module\b'},
    'pack': {'bare':r'未装箱|不含包装|without packaging','packed':r'含包装|with packaging'},
}
STOP=set('the a and for with without of in manual specifications technical device does what is are how many at from gen'.split())
def norm(s):return ' '.join(str(s or '').casefold().split())
def terms(s):return {w for w in re.findall(r'[a-z][a-z0-9-]+',norm(s)) if w not in STOP}
def signature(s,axes):
    return {k:{v for v,rx in groups.items() if re.search(rx,s,re.I)} for k,groups in axes.items()}
def mismatch(request,observed,axes=AXES):
    q=signature(request,axes);e=signature(observed,axes)
    return [k for k in q if q[k] and e[k] and q[k].isdisjoint(e[k])]
def covered(query,facts,axes=AXES):
    for f in facts:
        name=f.get('parameter') or '';words=terms(name)
        if words and words<=terms(query) and not mismatch(query,name+' '+str(f.get('conditions') or ''),axes) and f.get('spans'):
            return True
    return False
def route(topics,plans,doc_sets,navigation,relationship=False,live=False,axes=AXES):
    if live:return dict(mode='U',active=False,reason='现场状态需相应记录',gaps=list(topics))
    gaps=[tag for tag,t in topics.items() if not covered(t+' '+' '.join(plans.get(tag,[])),navigation.get(tag,[]),axes)]
    distinct=len({tuple(sorted(ds)) for ds in doc_sets.values() if ds})>1
    if relationship:return dict(mode='G',active=True,reason='查询有方向的实体关系',gaps=gaps)
    if len(topics)>1 and distinct and gaps:return dict(mode='G',active=True,reason='多个来源且有未绑定属性的子问',gaps=gaps)
    if not any(doc_sets.values()):return dict(mode='U',active=bool(gaps),reason='来源未定，按缺口有限补查',gaps=gaps)
    return dict(mode='S',active=False,reason='单来源常规问题或现有导航已覆盖',gaps=gaps)

def select(body,topics,plans,decision,records,count,*,constrain=False,axes=AXES,source_cards=None):
    """Pack within the baseline token ceiling. Drop optional duplicate navigation only.
    All raw evidence cards and their full dependency metadata remain byte-equivalent.
    """
    if not decision['active']:return body,[]
    budget=count(body);out=deepcopy(body);logs=[]
    buckets=out['evidence'];nav=out.setdefault('engineering_fact_navigation',{})
    for tag in decision['gaps']:
        query=topics[tag]+' '+' '.join(plans.get(tag,[]))
        cards=(source_cards[tag] if source_cards is not None else
               buckets.get(tag,[]) if isinstance(buckets,dict) else buckets)
        texts={r['record_id']:norm(r.get('text')) for r in cards}
        doc_text=' '.join(texts.values())
        def redundant(f):
            return bool(f.get('spans')) and all(norm(s['quote']) in texts.get(s['record_id'],'') for s in f['spans']) and all(norm(f.get(k)) in doc_text for k in ('conditions','exceptions'))
        retained=[];chosen=[];seen=set();filtered=[]
        for f in nav.get(tag,[]):
            desc=str(f.get('parameter') or '')+' '+str(f.get('conditions') or '')
            if constrain and mismatch(query,desc,axes) and redundant(f):
                filtered.append(f.get('parameter'));continue
            retained.append(f)
        for r in records:
            if r.get('verification_status')!='source_aligned' or r.get('conflict_status') not in ('not_assessed',None):continue
            if r['source']['kind']!='Fact':continue
            spans=r.get('source_spans') or []
            if not spans or not all(norm(s['quote']) in texts.get(s['record_id'],'') for s in spans):continue
            obj=r.get('applicable_model') or ''
            if obj and norm(obj) not in norm(query):continue
            name=r['source']['label'];desc=' '.join(str(r.get(k) or '') for k in ('applicable_model','section','applicable_version','applicable_conditions','source_excerpt'))
            overlap=terms(name)&terms(query)
            if not overlap:continue
            if constrain:
                needed=signature(query,axes);available=signature(name+' '+desc,axes)
                if any(v and not v.intersection(available[k]) for k,v in needed.items()) or mismatch(query,name+' '+desc,axes):
                    filtered.append(name);continue
                # Never promote a partial match to a requested unit, revision or named state.
                bounds=re.findall(r'\bv\d+(?:\.\d+)+',norm(query))
                if any(b not in norm(desc) for b in bounds):continue
            key=tuple((s['record_id'],s['start'],s['end']) for s in spans)
            if key in seen:continue
            seen.add(key)
            f=dict(parameter=name,value=r.get('value'),section=r.get('section'),conditions=r.get('applicable_conditions'),spans=[dict(record_id=s['record_id'],quote=s['quote']) for s in spans])
            for k in ('exceptions','unit','applicable_version','applicable_model'):
                if r.get(k):f[k]=r[k]
            chosen.append((len(overlap)/len(terms(name)),f))
        before=list(nav.get(tag,[]));selected=[]
        if chosen:
            ranked=[f for _,f in sorted(chosen,key=lambda x:-x[0])[:2]]
            # Only spend space freed by navigational paraphrases already present verbatim.
            base=[f for f in retained if not redundant(f)]
            for fact in ranked:
                nav[tag]=base+selected+[fact]
                if count(out)<=budget:selected.append(fact)
            if selected:retained=base+selected
        if retained:nav[tag]=retained
        else:nav.pop(tag,None)
        logs.append(dict(tag=tag,candidates=len(chosen),selected=[f['parameter'] for f in selected],filtered=sorted(set(filtered)),before=len(before),after=len(retained)))
    if not nav:out.pop('engineering_fact_navigation',None)
    if count(out)>budget:return body,logs+[{'fallback':'budget'}]
    assert out['evidence']==body['evidence']
    return out,logs
