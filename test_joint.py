"""Independent replay of physical + latent comfort state and controlled ablations."""
from copy import deepcopy
from itertools import islice
import unittest
from benchmark import scenarios, measure
from planner import plan, observe_strain


class JointPlanning(unittest.TestCase):
    def setUp(self):
        self.s=next(islice(scenarios(),18,None))
        self.s["mind"]["budget"]=.3491

    def test_cut_makes_low_budget_feasible(self):
        s=deepcopy(self.s)
        single=plan(dict(s,mind=dict(s["mind"],auto_switch=False)))
        self.assertEqual(single["issue"],"budget")
        self.assertAlmostEqual(single["min_cost"],.351373,6)
        p=plan(s)
        self.assertEqual(s,self.s)
        self.assertTrue(p["best"]["auto_switches"])
        self.assertIn(10,p["switch_grid"])
        for option in [p["best"],*p["alternatives"]]:
            cost,loss,bad,_,_=measure(s,option["segments"])
            self.assertFalse(bad)
            self.assertLessEqual(cost,.3491)
            self.assertAlmostEqual(loss,option["loss"])
            self.assertAlmostEqual(cost,option["cost"])

    def test_delayed_feedback_changes_action(self):
        normal=plan(self.s)
        ablated=plan(dict(self.s,mind=dict(self.s["mind"],joint=False)))
        self.assertEqual(normal["switch_grid"],ablated["switch_grid"])
        self.assertAlmostEqual(ablated["best"]["joint_loss"],ablated["best"]["loss"])
        self.assertNotEqual(normal["best"]["actions"],ablated["best"]["actions"])
        self.assertNotEqual(normal["alternatives"][0]["curve"][-1]["strain"],
                            normal["alternatives"][1]["curve"][-1]["strain"])

    def test_crosscheck_branch_recurrence(self):
        self.s["mind"]["strain"]={"study":{"thermal":.6,"light":.4}}
        p=plan(self.s)
        for option in [p["baseline"],p["best"],*p["alternatives"]]:
            total=0
            for k,r in self.s["rooms"].items():
                n=self.s["mind"]["needs"][k]
                t=r["temp"]
                thermal,light=(.6,.4) if k=="study" else (0,0)
                for segment in option["segments"]:
                    act=segment["actions"][k]
                    for minute in range(segment["start"]+1,segment["end"]+1):
                        t=.988*t+.012*32+.004
                        if act["ac"] is not None:
                            t-=max(0,min(.17,t-act["ac"]))
                        error=abs(t-n["temp"])
                        dim=abs(act["light"]-n["preferred_light"])
                        total+=.175*error*(1+2*thermal)+.003*dim*(1+2*light)
                        thermal=.9*thermal+min(.1,.05*error)
                        light=.9*light+min(.1,dim/400)
                        if minute%5==0:
                            q=option["curve"][minute//5-1]["strain"][k]
                            self.assertAlmostEqual(thermal,q["thermal"],5)
                            self.assertAlmostEqual(light,q["light"],5)
            self.assertAlmostEqual(total/120,option["joint_loss"])

    def test_experienced_not_projected(self):
        s=self.s
        actual=observe_strain(s["mind"],s["rooms"],5)
        p=plan(s)
        for key in actual:
            for kind,v in actual[key].items():
                self.assertAlmostEqual(v,p["baseline"]["curve"][0]["strain"][key][kind],5)
        self.assertNotAlmostEqual(actual["living"]["light"],p["best"]["curve"][0]["strain"]["living"]["light"],5)
        s["rooms"]["living"]["effective"]=None
        self.assertEqual(observe_strain(s["mind"],s["rooms"],5)["living"]["light"],0)
