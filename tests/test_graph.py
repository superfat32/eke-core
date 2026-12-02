import unittest
from eke_core.graph_demo import demo, cross_document_demo
from eke_core.graph import Archive,Explorer,edge,entity
from eke_core.identity import revised_documents

class Tests(unittest.TestCase):
    def setUp(self):
        self.store=Archive(':memory:')
        self.rows=demo();self.first=self.store.publish(self.rows);self.g=self.store.load(self.first)
        self.addCleanup(self.store.db.close)
    def test_stale_relation_identity_is_rejected(self):
        next(iter(self.rows.values()))[0]["source_excerpt"] += " Revised."
        with self.assertRaises(ValueError):
            self.store.publish(self.rows)
        self.assertEqual(self.store.load(self.first).number_of_edges(), 6)

    def test_typed_paths(self):
        ex=Explorer(self.g)
        for algorithm in ('bfs','ppr'):
            p=ex.search('jack A',['Demonstrator Alpha'],[['HAS_PORT','CONNECTED_TO','^HAS_PORT','HAS_PORT','CONNECTED_TO']],algorithm=algorithm)
            self.assertEqual(len(p['paths']),1)
            self.assertEqual(len(p['paths'][0]),5)
    def test_scope_and_direction(self):
        ex=Explorer(self.g)
        self.assertFalse(ex.search('',['jack B'],[['CONNECTED_TO']])['paths'])
        self.assertFalse(ex.search('',['jack A'],[['CONNECTED_TO']],conditions={'verification_status':'live_observation'})['paths'])
    def test_no_implicit_cause(self):
        x=next(iter(self.rows.values()))[0]
        with self.assertRaises(ValueError):edge(x['source'],'CAUSES',x['target'],{})
    def test_two_sources_and_variant(self):
        g=self.store.load(self.store.publish(cross_document_demo()))
        result=Explorer(g).search('rated input',['Demo unit seven'],[['HAS_MODEL','HAS_PARAMETER']])
        self.assertEqual(len(result['paths']),1)
        registry={k:r for _,_,k,r in g.edges(keys=True,data=True)}
        rows=[registry[s['relation_id']] for s in result['paths'][0]]
        self.assertEqual(len({r['source_document'] for r in rows}),2)
        self.assertEqual(rows[-1]['source_excerpt'],'Training model S takes 12 V DC.')
    def test_idempotent_incremental_and_rollback(self):
        changes=self.store.db.total_changes
        self.assertEqual(self.store.publish(self.rows),self.first)
        self.assertEqual(self.store.db.total_changes,changes)
        self.assertEqual(len(self.store.load(self.store.publish({}))),0)
        self.assertEqual(self.store.load(self.first).number_of_edges(),6)
    def test_identity_split(self):
        x=next(iter(self.rows.values()))[0]
        d=dict(relation_id=x['relation_id'],side='source',replacement=entity('EquipmentInstance','Revision Alpha','demo'),basis=x['evidence_ids'])
        version=self.store.publish(revised_documents(self.rows,[d]))
        self.assertNotEqual(version,self.first);self.assertEqual(self.store.load(self.first).number_of_edges(),6)
        with self.assertRaises(ValueError):revised_documents(self.rows,[dict(d,basis=['unknown'])])
if __name__=='__main__':unittest.main()
