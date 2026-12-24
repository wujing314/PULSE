import unittest
from .main import CACHE, HERE, ROOT, generate, read, patents
from .search import rank, joint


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
