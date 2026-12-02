"""Invented workshop equipment only. Safe standalone example."""
from .graph import entity,edge,fingerprint
def demo():
    table='Fictional lab register'
    items=[('Demonstrator Alpha','jack A','Demonstrator Beta','jack B'),
           ('Demonstrator Beta','jack C','Demonstrator Gamma','jack D')]
    rows=[]
    for i,(a,x,b,y) in enumerate(items,1):
        d1=entity('EquipmentInstance',a,'demo');d2=entity('EquipmentInstance',b,'demo')
        p1=entity('Port',x,d1['id']);p2=entity('Port',y,d2['id'])
        s=dict(source_document=table,source_page=i,document_hash=fingerprint(items),
               source_excerpt=' / '.join(items[i-1]),evidence_ids=['demo-row-'+str(i)],
               verification_status='synthetic_design',extraction_method='synthetic_table')
        rows.extend([edge(d1,'HAS_PORT',p1,s),edge(p1,'CONNECTED_TO',p2,s),edge(d2,'HAS_PORT',p2,s)])
    return {table:rows}
def cross_document_demo():
    """Explicitly registered model identifier, deliberately shared by two demo documents."""
    device=entity('EquipmentInstance','Demo unit seven','invented inventory')
    model=entity('EquipmentModel','Training model S','invented controlled model catalog')
    other=entity('EquipmentModel','Training model T','invented controlled model catalog')
    result={}
    for title,rows in [
        ('Fictional inventory',[(device,'HAS_MODEL',model,'Demo unit seven carries Training model S.')]),
        ('Fictional manufacturer manual',[(model,'HAS_PARAMETER',entity('Fact','rated input','training standard'),'Training model S takes 12 V DC.'),
           (other,'HAS_PARAMETER',entity('Fact','rated input','training variant'),'Training model T takes 5 V DC.')])]:
        result[title]=[]
        for i,(a,rel,b,quote) in enumerate(rows,1):
            src=dict(source_document=title,source_page=i,document_hash=fingerprint([r[3] for r in rows]),source_excerpt=quote,evidence_ids=[title+'#'+str(i)],verification_status='synthetic',extraction_method='explicit_demo_identity')
            result[title].append(edge(a,rel,b,src))
    return result
if __name__=='__main__':
    from .graph import wire
    for rows in (demo()|cross_document_demo()).values():
        for r in rows:print(wire(r))
