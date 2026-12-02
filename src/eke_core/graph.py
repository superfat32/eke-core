"""Local snapshots of directed relations with source evidence."""
import hashlib
import json
import re
import sqlite3
from collections import defaultdict, deque
from pathlib import Path
import networkx as nx

TYPES = set("""Manufacturer EquipmentFamily EquipmentModel EquipmentInstance HardwareModule FirmwareVersion SoftwareVersion Port Interface Alarm Parameter OperatingCondition FaultCause MaintenanceAction System Site Document Evidence Fact""".split())
RELS = set("""HAS_MODEL HAS_MODULE HAS_PORT HAS_PARAMETER HAS_ALARM BELONGS_TO CONNECTED_TO DEPENDS_ON APPLIES_TO REQUIRES MAY_CAUSE MAY_AFFECT TRIGGERED_BY RECOVERS_WHEN CHECKED_BY RESOLVED_BY HAS_VERSION HAS_CONDITION SUPPORTED_BY DEFINED_IN EXCLUDES""".split())
def wire(x):
    return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':'))
def fingerprint(x):
    return hashlib.sha256(wire(x).encode()).hexdigest()
def normalized(s):
    return ' '.join(s.casefold().split())
def entity(kind,label,namespace):
    if kind not in TYPES or not label.strip() or not namespace:
        raise ValueError('Unknown or unscoped entity')
    return dict(id=fingerprint([kind,namespace,normalized(label)])[:32],kind=kind,label=label,namespace=namespace)
def edge(a,rel,b,src,**attrs):
    if rel not in RELS or not all(src.get(k) for k in ('source_document','source_page','document_hash','source_excerpt','evidence_ids','verification_status','extraction_method')):
        raise ValueError('Untyped or unsourced relation')
    record=dict(source=a,target=b,relation_type=rel,relation_direction='source_to_target',
                applicable_model=None,applicable_version=None,applicable_conditions=None,exceptions=None,
                conflict_status='not_assessed')
    record.update(src)
    record.update(attrs)
    record['relation_id']=fingerprint(record)
    return record

class Archive:
    """Immutable document generations. A release is the exact document->revision mapping."""
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS generation(doc,rev,PRIMARY KEY(doc,rev));
        CREATE TABLE IF NOT EXISTS relation(doc,rev,id,src,dst,kind,payload,PRIMARY KEY(doc,rev,id));
        CREATE INDEX IF NOT EXISTS outgoing ON relation(src,kind);
        CREATE INDEX IF NOT EXISTS incoming ON relation(dst,kind);
        CREATE TABLE IF NOT EXISTS citation(doc,rev,eid,id,PRIMARY KEY(doc,rev,eid,id));
        CREATE TABLE IF NOT EXISTS release(id PRIMARY KEY,manifest NOT NULL);
        """)
    def publish(self,docs):
        manifest={}
        with self.db:
            for doc,records in sorted(docs.items()):
                rows={}
                for r in records:
                    key = fingerprint({k: v for k, v in r.items() if k != "relation_id"})
                    if r.get("relation_id") != key:
                        raise ValueError("Relation ID does not match its contents")
                    rows[key] = r
                rev=fingerprint(sorted(rows))
                manifest[doc]=rev
                if self.db.execute('SELECT 1 FROM generation WHERE doc=? AND rev=?',(doc,rev)).fetchone():
                    continue
                self.db.execute('INSERT INTO generation VALUES(?,?)',(doc,rev))
                for i,r in rows.items():
                    self.db.execute('INSERT INTO relation VALUES(?,?,?,?,?,?,?)',(doc,rev,i,r['source']['id'],r['target']['id'],r['relation_type'],wire(r)))
                    self.db.executemany('INSERT INTO citation VALUES(?,?,?,?)',[(doc,rev,e,i) for e in set(r['evidence_ids'])])
            release=fingerprint(manifest)
            self.db.execute('INSERT OR IGNORE INTO release VALUES(?,?)',(release,wire(manifest)))
        return release
    def load(self,revision):
        row=self.db.execute('SELECT manifest FROM release WHERE id=?',(revision,)).fetchone()
        if row is None: raise KeyError(revision)
        graph=nx.MultiDiGraph(graph_version=revision)
        for doc,rev in json.loads(row[0]).items():
            for payload, in self.db.execute('SELECT payload FROM relation WHERE doc=? AND rev=? ORDER BY id',(doc,rev)):
                r=json.loads(payload)
                for n in (r['source'],r['target']):graph.add_node(n['id'],**n)
                graph.add_edge(r['source']['id'],r['target']['id'],key=r['relation_id'],**r)
        return graph

def words(s):
    return set(re.findall(r'[a-z0-9]+|[\u3400-\u9fff]',s.casefold()))

class Explorer:
    def __init__(self,g):
        self.g=g
        self.aliases=defaultdict(set)
        for i,d in g.nodes(data=True):
            self.aliases[normalized(d['label'])].add(i)

    def search(self,text,aliases,patterns,*,algorithm='bfs',scope=None,budget=18,branch=32,conditions=None,at=None):
        """Walk a typed path expression. Reverse traversal must be requested explicitly.
        Alternatives and branches are evidence leads, never causal conclusions."""
        scope=scope or {};conditions=conditions or {}
        exact=set()
        for s in aliases:
            exact.update(self.aliases.get(normalized(s),()))
        seeds=sorted(i for i in exact if all(self.g.nodes[i].get(k)==v for k,v in scope.items()))
        query=words(text)
        paths=[];sub=nx.DiGraph();overflow=False
        for pattern in patterns:
            if not 1<=len(pattern)<=6:raise ValueError('1..6 steps required')
            queue=deque((i,[],{i}) for i in seeds)
            visits=0
            while queue and visits<1200:
                u,trail,seen=queue.popleft();visits+=1
                step=pattern[len(trail)];reverse=step.startswith('^');kind=step.lstrip('^')
                edges=self.g.in_edges(u,keys=True,data=True) if reverse else self.g.out_edges(u,keys=True,data=True)
                choices=[]
                for a,b,key,r in edges:
                    v=a if reverse else b
                    expected=(at or {}).get(str(len(trail)+1))
                    if expected and normalized(self.g.nodes[v]['label'])!=normalized(expected):continue
                    if v in seen or r['relation_type']!=kind or any(r.get(k)!=value for k,value in conditions.items()):continue
                    score=len(query & words(' '.join([self.g.nodes[v]['label'],str(r.get('applicable_conditions') or ''),r['source_excerpt']])))
                    choices.append((-score,key,v,r))
                choices.sort(key=lambda x:x[:2])
                overflow |= len(choices)>branch
                for cost,key,v,r in choices[:branch]:
                    t=trail+[(key,r,reverse,-cost)]
                    sub.add_edge(u,v)
                    if len(t)==len(pattern):paths.append((v,t))
                    else:queue.append((v,t,seen|{v}))
            overflow |= bool(queue)
        ranks={}
        if algorithm=='ppr' and sub:
            personal={i:1 for i in seeds if i in sub}
            ranks=nx.pagerank(sub,alpha=.85,personalization=personal,max_iter=180,tol=1e-8)
        elif algorithm not in ('bfs','ppr'):raise ValueError(algorithm)
        paths.sort(key=lambda x:(-ranks.get(x[0],0),-sum(s[3] for s in x[1])/len(x[1]),[s[0] for s in x[1]]))
        return dict(seeds=seeds,limited=overflow,paths=[[{'relation_id':k,'reverse':v} for k,_,v,_ in t] for _,t in paths[:budget]])
