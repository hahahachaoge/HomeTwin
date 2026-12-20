import unittest
import tempfile
from app import run

class Acceptance(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db=self.tmp.name+'/test.sqlite'
        self.go('确认客厅无人')
    def go(self,text='',**e):
        if text: e['text']=text
        result=run('home',e,self.db)
        self.s=result['state']
        return result
    def test_no_resume(self):
        self.go('我来接管')
        for text in ['不要恢复自动','先别恢复自动','可以恢复自动吗？','我没说要恢复自动','别管了']:
            self.assertEqual(self.go(text)['status'],'manual_override')
        self.assertEqual(self.go('恢复自动')['status'],'ok')
    def test_no_air(self):
        p=self.go('书房学习，灯光至少90%，不要开空调')['plan']
        self.assertTrue(self.s['mind']['needs']['study']['forbid_ac'])
        self.assertEqual(self.s['mind']['needs']['study']['min_light'],90)
        self.assertEqual(p['issue'],'temperature')
        self.assertIsNone(p['best'])
        self.go('书房温度29度')
        p=self.go('规划10分钟')['plan']
        self.assertIsNotNone(p['best'])
        for b in [p['best']]+p['alternatives']:
            self.assertIsNone(b['actions']['study']['ac'])
            self.assertGreaterEqual(b['actions']['study']['light'],90)
    def test_leave(self):
        self.go('今晚我要在书房学习两个小时，尽量省电。客厅应该没人。')
        self.assertEqual(self.go('我离开书房了')['status'],'needs_confirmation')
        self.assertEqual(self.s['mind']['intentions']['study']['status'],'cancelled')
        self.assertEqual(self.go('确认书房无人')['status'],'ok')
    def test_belief(self):
        self.go('我觉得客厅有人')
        self.assertIsNone(self.s['rooms']['living']['occupied'])
        self.assertTrue(self.s['mind']['belief']['living'])
        self.assertTrue(self.s['mind']['gaps'])
    def test_evidence(self):
        self.assertEqual(self.go(advance=5)['status'],'needs_confirmation')
        self.assertEqual(self.go('确认客厅有人')['status'],'ok')
        self.assertTrue(any(x['sample_id']=='D186' for x in self.s['evidence']['living']))
        self.assertEqual(self.go(advance=5)['status'],'needs_confirmation')
        self.assertIsNone(self.s['rooms']['living']['occupied'])
    def test_schedule(self):
        r=self.go('书房学习两小时，30分钟后客厅有人休息，60分钟后书房无人')
        self.assertEqual([x['start'] for x in r['plan']['best']['segments']],[0,30,60])
        self.go(apply=True,revision=self.s['revision'],plan_id=r['plan']['id'])
        self.go(advance=30)
        self.assertEqual(self.s['minute'],5)
        self.assertEqual(self.s['remaining'],25)
        self.assertAlmostEqual(self.s['spent'],r['plan']['best']['curve'][0]['cost'],6)
        self.assertEqual(len(self.s['receipts']),4)
        for _ in range(12):
            if self.s['minute']>=30:break
            self.go(advance=30-self.s['minute'])
        self.assertEqual(self.s['minute'],30)
        self.assertEqual(self.s['mind']['needs']['living']['mode'],'rest')
        self.assertTrue(self.s['mind']['gaps'])
    def test_no_invention(self):
        self.assertEqual(self.go('随便帮我弄一下')['status'],'needs_confirmation')
        with self.assertRaises(ValueError):self.go(apply=True,revision=self.s['revision'])
    def test_profile(self):
        self.go('记住书房温度26度')
        self.go('书房有点冷')
        self.assertGreater(self.s['mind']['needs']['study']['temp'],26)
        self.go('书房休息')
        self.assertEqual(self.s['mind']['needs']['study']['temp'],26)
    def test_replay(self):
        self.go(event_id='a',advance=5)
        self.go(event_id='a',advance=5)
        self.assertEqual(self.s['minute'],5)
    def test_teammate_nap(self):
        self.go('书房学习，灯至少88%，预算1.7元，90分钟')
        q=self.go('资料读完了，我要在书房小睡一会儿。取消学习时的照明下限，空调保持开启，预算和时长沿用上次的设置。')
        m=self.s['mind']
        n=m['needs']['study']
        self.assertEqual((n['mode'],n['min_light'],n['max_light'],n['must_ac'],m['budget'],m['minutes']),('rest',0,30,True,1.7,90))
        self.assertLessEqual(q['plan']['best']['actions']['study']['light'],30)
    def test_households(self):
        self.go('我来接管')
        self.go('记住书房温度26度')
        other=run('other',{},self.db)['state']
        self.assertFalse(other['manual'])
        self.assertFalse(other['profile'])
        self.assertTrue(self.go()['state']['manual'])
        self.assertEqual(self.s['profile']['study'],26)
    def test_stale(self):
        r=self.go()
        self.go('预算改成五毛')
        with self.assertRaises(ValueError):self.go(apply=True,revision=r['state']['revision'],plan_id=r['plan']['id'])
        self.assertFalse(self.go()['state']['receipts'])
    def test_manual_preview(self):
        r=self.go('人工接管')
        self.assertTrue(r['plan']['best'])
        with self.assertRaises(ValueError): self.go(apply=True,revision=self.s['revision'],plan_id=r['plan']['id'])
        self.assertEqual(self.go('可以恢复自动控制吗？')['status'],'manual_override')
        self.assertEqual(self.go('恢复自动控制')['status'],'ok')
    def test_conflict_preview(self):
        r=self.go(advance=5)
        self.assertEqual(self.s['mind']['needs']['living']['mode'],'unused')
        self.assertGreaterEqual(r['plan']['best']['actions']['living']['light'],60)
        with self.assertRaises(ValueError): self.go(apply=True,revision=self.s['revision'],plan_id=r['plan']['id'])
