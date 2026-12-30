import unittest
from .main import CACHE, HERE, ROOT, CATALOGUE, generate, read, patents
from .search import rank, joint
from .recent import FROM, TO, SNAPSHOT, dedup, dedup_key


class ResearchTests(unittest.TestCase):
    def test_identity(self):
        rows = [dict(title=t,url=u,event=i) for i,(t,u) in enumerate([
            ('Cycle-Net','a'),('cycle net','b'),('Other title','b')])]
        self.assertEqual(rank(rows,read(HERE/'plan.json'))[0]['events'],[0,1,2])

    def test_combined(self):
        self.assertFalse(joint('Forecast model selection'))
        self.assertTrue(joint('Counterfactual replacement and forecast error'))

    def test_import(self):
        runs = list(patents(HERE/'patents'))
        self.assertGreaterEqual(len(runs),2)
        self.assertTrue(all(r[-1] for r in runs))

    def test_replay(self):
        data = read(CACHE)
        report = generate(data,read(HERE/'review.json'),HERE/'patents')
        self.assertEqual(report,(ROOT/'相关进展综述.md').read_text(encoding='utf8'))
        self.assertIn('CN120725232B',report)
        self.assertIn('待补查',report)

    def test_missing(self):
        data = read(CACHE)
        data['papers'] = []
        report = generate(data,read(HERE/'review.json'),HERE/'patents')
        self.assertNotIn('[ForecastCF]',report)
        self.assertIn('本轮未返回',report)

    def test_recent_window(self):
        recent = read(SNAPSHOT)
        self.assertEqual(recent['window'],[FROM,TO])
        self.assertGreaterEqual(len(recent['papers']),1300)
        self.assertTrue(all(FROM <= p['date'] <= TO for p in recent['papers']))
        self.assertFalse(any(e.get('error') for e in recent['events']))
        self.assertEqual(len(recent['events']),33)

    def test_recent_dedup(self):
        a = dict(title='Same Work',date='2026-05-01',url='https://arxiv.org/abs/2605.00001',
                 arxiv='2605.00001',doi='',source='arXiv',abstract='short',venue='arXiv preprint')
        b = dict(title='Same Work',date='2026-05-01',url='https://doi.org/10.48550/arxiv.2605.00001',
                 arxiv='',doi='10.48550/arxiv.2605.00001',source='OpenAlex',
                 abstract='a much longer abstract',venue='ICML')
        self.assertEqual(dedup_key(a),dedup_key(b))
        merged = dedup([a,b])
        self.assertEqual(len(merged),1)
        self.assertEqual(merged[0]['abstract'],b['abstract'])
        self.assertEqual(merged[0]['venue'],'ICML')

    def test_recent_section(self):
        report = (ROOT/'相关进展综述.md').read_text(encoding='utf8')
        self.assertIn('## 6. 近一年相关进展全景',report)
        self.assertIn('2610.22872',report)
        self.assertIn('2606.23448',report)
        self.assertTrue(CATALOGUE.exists())
        self.assertIn('近一年全量目录 CSV',report)
