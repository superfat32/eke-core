"""Apply explicit identity decisions at import time. Keep source-scoped originals intact."""
from .graph import edge, fingerprint

def revised_documents(documents,decisions):
    """Address each endpoint by its original relation ID and side.
    Many old endpoints may map to one reviewed node, or separate records can map to distinct nodes.
    The returned generation can be published or discarded independently.
    """
    indexed={}
    for d in decisions:
        k=(d['relation_id'],d['side'])
        if k in indexed or d['side'] not in ('source','target') or not d.get('basis'):
            raise ValueError('Invalid or duplicate identity decision')
        indexed[k]=d
    found=set();out={}
    for doc,rows in documents.items():
        new=[]
        for row in rows:
            r=dict(row);reviews=[]
            for side in ('source','target'):
                k=(row['relation_id'],side)
                if k not in indexed:continue
                d=indexed[k];target=d['replacement']
                if target['kind']!=r[side]['kind'] or not set(row['evidence_ids'])&set(d['basis']):
                    raise ValueError('Unbound or incompatible identity decision')
                reviews.append(dict(side=side,original=r[side],basis=d['basis']))
                r[side]=target;found.add(k)
            if reviews:
                r.update(identity_review=reviews);del r['relation_id'];r['relation_id']=fingerprint(r)
            new.append(r)
        out[doc]=new
    if found!=indexed.keys():raise ValueError('Unresolved decision')
    return out
