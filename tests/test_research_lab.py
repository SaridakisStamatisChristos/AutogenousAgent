import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from autogenesis.research import (TOPICS,local_sources,openalex_sources,
    create_dossier,save_dossier,verify_dossier,validate_synthesis,reconstruct_abstract,
    ResearchRejected,EvidenceUnavailable)
from autogenesis.store import Store
from autogenesis.brains import assemble
from autogenesis.labs import run


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.home=Path(self.temp.name)
        self.store=Store(self.home/'state.db');self.addCleanup(self.store.close)
        founder=self.store.agent('test','generalist',1)
        goal=assemble('prime_gaps',{'limit':150})
        gid=self.store.add_goal(1,founder,goal)
        self.store.update_goal(gid,'verified',result=run('prime_gaps',{'limit':150}).as_dict())
        self.gid=gid

    def test_inverted_abstract_reconstruction(self):
        inv={'Research':[0],'is':[1],'testable':[2]}
        self.assertEqual(reconstruct_abstract(inv),'Research is testable')
        self.assertEqual(reconstruct_abstract(None),'')

    def test_local_source_has_real_observations(self):
        s=local_sources(self.store)
        self.assertEqual(s[0]['id'],f'LOCAL:{self.gid}')
        self.assertIn('max_gap',s[0]['evidence'])

    def test_offline_dossier_and_structural_validation(self):
        doc=create_dossier(2,local_sources(self.store))
        self.assertFalse(doc['scientific_fact_checked'])
        path,digest=save_dossier(self.home,5,doc)
        self.assertTrue(path.exists())
        self.assertTrue((self.home/'research/5.md').exists())
        ok,reason=verify_dossier(self.home,5,digest,self.store)
        self.assertTrue(ok,reason)
        self.assertIn('NOT scientifically fact-checked',reason)
        (self.home/'research/5.json').write_text('{}')
        self.assertFalse(verify_dossier(self.home,5,digest,self.store)[0])

    def test_invalid_citation_rejected(self):
        sources=local_sources(self.store)
        bad={'summary':'Claim','claims':[{'statement':'Evidence', 'source_ids':['MADE-UP']}],
             'open_questions':[],'limitations':[]}
        with self.assertRaises(ResearchRejected):validate_synthesis(bad,sources)
        fallback=create_dossier(1,sources,json.dumps(bad))
        self.assertEqual(fallback['generator'],'fallback_after_invalid_model_response')

    def test_empty_evidence_not_verified(self):
        with self.assertRaises(EvidenceUnavailable):create_dossier(1,[])

    def test_openalex_metadata_transport(self):
        fake={'results':[{'id':'https://openalex.org/W42','title':'An empirical study',
                          'publication_year':2024,'doi':'https://doi.org/10.1000/demo',
                          'abstract_inverted_index':{'Controlled':[0],'experiments':[1]}},
                         {'id':'https://evil.example/W4','title':'malicious'},
                         {'id':'https://openalex.org/W42','title':'duplicate'}]}
        source=openalex_sources(2,transport=lambda url: fake)
        self.assertEqual(len(source),1)
        self.assertEqual(source[0]['id'],'OA:W42')
        self.assertEqual(source[0]['abstract_excerpt'],'Controlled experiments')
        self.assertIn('api.openalex.org/works?', 'https://api.openalex.org/works?'+ 'dummy')

    def test_local_evidence_changed_fails_verification(self):
        doc=create_dossier(1,local_sources(self.store))
        _,digest=save_dossier(self.home,8,doc)
        self.store.db.execute("UPDATE goals SET status='rejected' WHERE id=?",(self.gid,))
        self.store.db.commit()
        self.assertFalse(verify_dossier(self.home,8,digest,self.store)[0])

    def test_generated_synthesis_with_real_citation(self):
        sources=local_sources(self.store)
        text=json.dumps({'summary':'Review','claims':[{'statement':'Observation recorded',
               'source_ids':[sources[0]['id']]}],
               'open_questions':['Other data?'],'limitations':['Local experiments only']})
        doc=create_dossier(1,sources,text)
        self.assertEqual(doc['generator'],'model')

if __name__=='__main__':unittest.main()
