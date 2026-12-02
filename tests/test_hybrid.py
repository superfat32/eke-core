import unittest,json
from eke_core.routing import route,select,mismatch
from eke_core.paths import handoff

class HybridTests(unittest.TestCase):
    def test_independent_covered_topics(self):
        topics={'x':'load','y':'current'}
        nav={k:[dict(parameter=v,spans=[{'quote':v}])] for k,v in topics.items()}
        self.assertFalse(route(topics,{},dict(x={'manual one'},y={'manual two'}),nav)['active'])
    def test_uncertain_and_live(self):
        self.assertTrue(route({'t':'flow'},{},{},{})['active'])
        self.assertFalse(route({'t':'state'},{},{},{},relationship=True,live=True)['active'])
    def test_axes(self):
        for a,b in [('maximum input','minimum output'),('measured','typical'),('trigger threshold','clear threshold'),('per module','whole unit')]:
            self.assertTrue(mismatch(a,b))
    def test_evidence_preservation(self):
        b={'evidence':{'q':[dict(record_id='r',text='table header maximum pressure 6 kPa; footnote: cold')]},'engineering_fact_navigation':{'q':[dict(parameter='Maximum pressure',spans=[dict(record_id='r',quote='maximum pressure 6 kPa')])]}}
        count=lambda x:len(json.dumps(x))
        d,log=select(b,{'q':'minimum pressure'},{'q':[]},{'active':True,'gaps':['q']},[],count,constrain=True)
        self.assertEqual(d['evidence'],b['evidence'])
        self.assertLess(count(d),count(b))
    def test_indivisible_path(self):
        b={'rows':{},'paths':[]};rows={'x':'source row x','y':'source row y'}
        pack,why=handoff(b,[['x','y']],rows,lambda x:len(str(x)),2,400,'design','design')
        self.assertEqual(pack['rows'],rows)
        for cap,scope in ((5,'design'),(400,'live')):
            self.assertEqual(handoff(b,[['x','y']],rows,lambda x:len(str(x)),2,cap,scope,'design')[0],b)
if __name__=='__main__':unittest.main()
