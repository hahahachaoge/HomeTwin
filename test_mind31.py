import copy
import unittest
from mind import initial, parse, align, elapsed

class Mind31(unittest.TestCase):
    def setUp(self):
        s=self.s=initial()
        s['rooms']={k:dict(temp=28,occupied=k=='study',sample_id='old',stale=False) for k in s['mind']['belief']}
        parse(s,'确认客厅无人')
    def test_reject_negated_confirmation(self):
        s=self.s
        s['rooms']['living'].update(sample_id='D186',occupied=True)
        s['minute']=5
        for t in ('我不确认客厅无人','能确认客厅无人吗？','我没有确认客厅无人','不要确认客厅无人','我不确定，确认客厅无人'):
            parse(s,t)
            p=align(s)
            self.assertTrue(p['rooms']['living']['occupied'])
            self.assertTrue(s['mind']['gaps'])
            self.assertFalse(s['mind']['belief']['living'])
        parse(s,'确认客厅有人')
        align(s)
        self.assertFalse(s['mind']['gaps'])
    def test_what_if_no_side_effect(self):
        orig=copy.deepcopy(self.s)
        b=parse(self.s,'如果预算只有0.1元，书房改为休息会怎样？')
        self.assertEqual(self.s,orig)
        self.assertEqual(b['mind']['needs']['study']['mode'],'rest')
        self.assertEqual(b['mind']['budget'],.1)
    def test_locks(self):
        s=self.s
        parse(s,'书房始终禁止开空调')
        parse(s,'书房改为休息，其他限制保持不变')
        self.assertTrue(s['mind']['needs']['study']['forbid_ac'])
        parse(s,'30分钟后书房学习')
        self.assertTrue(s['future'][0]['need']['forbid_ac'])
        elapsed(s,30,0)
        self.assertTrue(s['mind']['needs']['study']['forbid_ac'])
        parse(s,'书房取消空调限制')
        self.assertFalse(s['mind']['needs']['study']['forbid_ac'])
    def test_concurrent(self):
        parse(self.s,'30分钟后客厅有人看电视，书房无人')
        self.assertEqual([(x['room'],x['need']['mode'],x['after']) for x in self.s['future']],[('living','normal',30),('study','unused',30)])
    def test_model(self):
        s=self.s
        parse(s,'客厅打个盹，冷气停掉，亮度封顶20',dict(rooms={'living':dict(mode='rest',ac='off',max_light=20)},manual=False,apply=True))
        n=s['mind']['needs']['living']
        self.assertEqual((n['mode'],n['forbid_ac'],n['max_light']),('rest',True,20))
        self.assertIn('living',s['mind']['pending'])
        orig=copy.deepcopy(s)
        with self.assertRaises(ValueError):parse(s,'书房休息',dict(rooms={'study':dict(temp=80)}))
        self.assertEqual(s,orig)
    def test_lock_override_requires_release(self):
        parse(self.s,'书房始终禁止开空调')
        old=copy.deepcopy(self.s)
        with self.assertRaises(ValueError):parse(self.s,'书房休息，空调保持开启')
        self.assertEqual(old,self.s)
        parse(self.s,'书房取消空调限制，空调保持开启')
        self.assertTrue(self.s['mind']['needs']['study']['must_ac'])
    def test_feedback_adjustment(self):
        s=self.s
        parse(s,'书房始终禁止开空调')
        parse(s,'书房太热')
        a=s['mind']['feedback'][-1]
        self.assertLess(a['target'],25)
        s['minute']=3
        parse(s,'书房太热')
        self.assertTrue(s['mind']['feedback'][-1]['repeat'])
        self.assertTrue(s['mind']['needs']['study']['forbid_ac'])
    def test_indirect_question(self):
        old=copy.deepcopy(self.s)
        for ending in ['会怎么样','会怎样','够不够','呢','会有什么影响吗','会如何','会不会太低']:
            branch=parse(self.s,'预算改成0.1元'+ending)
            self.assertEqual(old,self.s)
            self.assertEqual(branch['mind']['budget'],.1)
    def test_negated_modes(self):
        m=copy.deepcopy(self.s['mind'])
        for t in ['不要把书房切换成休息','别让书房改为休息','书房先不休息','我不想在书房睡觉','不要改为休息模式']:
            parse(self.s,t,{'rooms':{'study':{'mode':'rest'}}})
            self.assertEqual(self.s['mind'],m)
    def test_ac_prohibitions(self):
        for t in ['书房不允许开空调','书房不可以开空调','书房空调不要开启','书房空调不许开','请勿开启书房空调','书房禁止启动空调','书房不希望开冷气','书房现在不要把空调打开']:
            s=copy.deepcopy(self.s)
            parse(s,t,{'rooms':{'study':{'ac':'on'}}})
            n=s['mind']['needs']['study']
            self.assertTrue(n['forbid_ac'],t)
            self.assertFalse(n['must_ac'],t)
    def test_negative_release(self):
        parse(self.s,'书房始终禁止开空调')
        old=copy.deepcopy(self.s['mind'])
        for t in ['书房不要取消空调限制','书房不要解除空调限制','请勿解除书房的空调禁令','别把书房的空调限制取消','书房不能取消禁止开空调','书房不允许取消空调限制']:
            parse(self.s,t,{'rooms':{'study':{'ac':'on'}}})
            self.assertEqual(self.s['mind'],old)
    def test_authority(self):
        parse(self.s,'不要人工接管')
        self.assertFalse(self.s['manual'])
        parse(self.s,'人工接管')
        for t in ['别恢复自动控制','不可以退出手动模式','不要结束人工接管','确认恢复自动控制吗','我没说恢复自动控制']:
            parse(self.s,t)
            self.assertTrue(self.s['manual'])
        parse(self.s,'确认恢复自动控制')
        self.assertFalse(self.s['manual'])
