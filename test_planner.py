import unittest
from copy import deepcopy

if __package__:
    from .planner import plan, step
else:
    from planner import plan, step


class Planning(unittest.TestCase):
    def setUp(self):
        self.rooms = {"living": dict(occupied=False, temp=29, light=100, ac=24),
                      "study": dict(occupied=True, temp=28, light=100, ac=24)}
        self.needs = {
            "living": dict(mode="unused", min_light=0, max_light=100, must_ac=False, temp=26),
            "study": dict(mode="study", min_light=83, max_light=100, must_ac=True, temp=25)}
        self.mind = dict(minutes=57, tariff=0.6, energy_weight=0.5, budget=1, needs=self.needs)
        self.state = dict(rooms=self.rooms, mind=self.mind)

    def test_physics_and_trajectory(self):
        old = deepcopy(self.state)
        result = plan(self.state)
        self.assertEqual(old, self.state)
        self.assertGreater(result["count"], 1000)
        self.assertGreater(len(result["alternatives"]), 0)
        for candidate in [result["best"], *result["alternatives"]]:
            self.assertGreaterEqual(candidate["actions"]["study"]["light"], 83)
            self.assertIsNotNone(candidate["actions"]["study"]["ac"])
            self.assertEqual(candidate["curve"][-1]["minute"], 57)
            for point in candidate["curve"]:
                energy = 0
                for name, room in self.rooms.items():
                    temp,kwh=room["temp"],0
                    for seg in candidate["segments"]:
                        t=min(seg["end"],point["minute"])-seg["start"]
                        if t<=0:break
                        temp,delta=step(dict(room,temp=temp),seg["actions"][name],t)
                        kwh+=delta
                    self.assertAlmostEqual(point["temps"][name], temp, delta=0.00051)
                    energy += kwh
                self.assertAlmostEqual(point["energy"], energy)
                self.assertAlmostEqual(point["cost"], energy * 0.6)

    def test_budget_boundary(self):
        self.mind["budget"] = 0
        no = plan(self.state)
        self.assertIsNone(no["best"])
        self.assertGreater(no["min_cost"], 0)
        self.mind["budget"] = no["min_cost"]
        self.assertEqual(plan(self.state)["best"]["actions"]["study"]["light"], 83)
        self.needs["study"]["max_light"] = 70
        self.assertEqual(plan(self.state)["count"], 0)

    def test_weight(self):
        self.mind["energy_weight"] = 0
        comfort = plan(self.state)["best"]
        self.mind["energy_weight"] = 1
        saving = plan(self.state)["best"]
        self.assertLess(saving["energy"], comfort["energy"])
        self.assertGreater(saving["loss"], comfort["loss"])

    def test_physical_recurrence(self):
        room = self.rooms["study"]
        act = dict(light=85, ac=25)
        t, e = step(room, act, 60)
        t1, e1 = step(room, act, 21)
        t2, e2 = step(dict(room, temp=t1), act, 39)
        self.assertAlmostEqual(t, t2)
        self.assertAlmostEqual(e, e1 + e2)
        self.assertAlmostEqual(step(room, dict(light=100, ac=None), 60)[1], 0.02)

    def test_dynamic_replay(self):
        self.rooms["living"].update(temp=26,outdoor=26)
        self.rooms["study"].update(temp=26,outdoor=28)
        self.state['future']=[
            dict(after=13,room="living",occupied=True,need=dict(self.needs["living"],mode="rest",forbid_ac=True,max_light=20)),
            dict(after=32,room="study",occupied=False,need=dict(self.needs["living"],forbid_ac=True,max_light=0)),
            dict(after=41,room="study",occupied=True,need=self.needs["study"])]
        p=plan(self.state)
        self.assertEqual(p["stages"],4)
        for option in [p['best'],*p['alternatives']]:
            self.assertEqual(option["actions"],option["segments"][0]["actions"])
            self.assertEqual(option["segments"][2]["actions"]["study"],{"light":0,"ac":None})
            r=deepcopy(self.rooms)
            cost=0
            for part in option["segments"]:
                for event in self.state["future"]:
                    if event["after"]==part["start"]:
                        r[event["room"]]["occupied"]=event["occupied"]
                for key,room in r.items():
                    t,e=step(room,part["actions"][key],part["end"]-part["start"])
                    room["temp"]=t
                    self.assertAlmostEqual(part["temps"][key],t,delta=.00051)
                    cost+=e*self.mind["tariff"]
                self.assertAlmostEqual(part["remaining"],self.mind["budget"]-cost,7)
            self.assertAlmostEqual(cost,option["cost"],7)
            self.assertEqual(option["curve"][-1]["cost"],option["cost"])

    def test_mandatory_and_forbidden(self):
        self.needs["study"]["forbid_ac"]=True
        self.assertIsNone(plan(self.state)["best"])
        self.needs["study"]["must_ac"]=False
        failed=plan(self.state)
        self.assertEqual(failed["issue"],"temperature")
        self.assertIn("禁开空调",failed["reason"])
        self.assertIsNone(failed["best"])
        self.rooms["study"].update(temp=25,outdoor=25)
        self.assertIsNone(plan(self.state)["best"]["actions"]["study"]["ac"])

    def test_small_grid_against_exhaustive(self):
        # 固定亮度，客厅禁用空调。独立穷举两段书房空调序列并按同一目标选优。
        from itertools import product
        self.needs["living"].update(max_light=0,forbid_ac=True)
        self.needs["study"].update(min_light=85,max_light=85,must_ac=False)
        self.rooms["study"].update(temp=26)
        self.mind.update(minutes=45,budget=.34)
        self.state["future"]=[dict(after=18,room="study",occupied=True,need=dict(self.needs["study"],temp=27))]
        choices=[None,*range(22,31)]
        scores=[]
        for early,late in product(choices,repeat=2):
            room=self.rooms["study"].copy()
            kwh=deviation=0
            valid=True
            deadline=15
            for t in range(45):
                if t==18:
                    earliest=next((j for j in range(28) if abs(step(room,dict(ac=None,light=85),j)[0]-27)<=1+1e-10),0)
                    deadline=18+max(15,earliest)
                ac=early if t<18 else late
                room["temp"],e=step(room,dict(ac=ac,light=85),1)
                kwh+=e
                deviation+=abs(room["temp"]-(25 if t<18 else 27))
                if t+1>=deadline and abs(room["temp"]-(25 if t<18 else 27))>1+1e-10:
                    valid=False
            if valid and kwh*.6<=.34:
                scores.append((kwh,deviation))
        front=[]
        for e,d in sorted(scores):
            if not front or d<front[-1][1]-1e-9:
                front.append((e,d))
        self.assertGreater(len(front),1)
        lo,hi=front[0],front[-1]
        scores=[max(.5*(e-lo[0])/(hi[0]-lo[0]),.5*(d-hi[1])/(lo[1]-hi[1])) for e,d in front]
        self.assertAlmostEqual(plan(self.state)["best"]["score"],min(scores),7)

    def test_grace_not_reset(self):
        self.state["future"]=[dict(after=t,room="living",occupied=False,need=self.needs["living"]) for t in (5,10,17)]
        p=plan(self.state)
        grace=p['best']['grace'][0]
        self.assertGreater(grace["minutes"],15)
        self.assertEqual(grace["deadline"],grace["earliest"])
        self.assertTrue(all(x["deadlines"]["study"]==grace["deadline"] for x in p["best"]["segments"]))
        self.assertEqual(len(p["alternatives"]),2)
        self.assertFalse(p["baseline"]["feasible"])
        self.mind["minutes"]=10
        self.assertEqual(plan(self.state)["issue"],"temperature")
        self.rooms["study"]["temp"]=26
        self.assertEqual(plan(self.state)["best"]["grace"][0]["minutes"],10)

    def test_no_extension_by_other_room_events(self):
        self.rooms["study"]["temp"]=25
        self.needs["study"].update(forbid_ac=True,must_ac=False)
        self.state["future"]=[dict(after=t,room="living",occupied=False,need=self.needs["living"]) for t in (13,26,39,52)]
        self.assertEqual(plan(self.state)["issue"],"temperature")

    def test_carry_deadline_across_replans(self):
        first=plan(self.state)["best"]
        old=first["grace"][0]["deadline"]
        self.state["deadline"]={"study":old-8}
        self.assertEqual(plan(self.state)["issue"],"temperature")
        for k,r in self.rooms.items():
            r["temp"],_=step(r,first["actions"][k],8)
        self.mind["minutes"]-=8
        second=plan(self.state)["best"]
        self.assertTrue(second["grace"][0]["carried"])
        self.assertEqual(second["grace"][0]["deadline"],old-8)
        self.state["deadline"]["study"]=0
        self.assertIsNone(plan(self.state)["best"])
        self.rooms["study"]["temp"]=25
        self.assertEqual(plan(self.state)["best"]["grace"][0]["minutes"],0)

    def test_new_occupancy_resets_old_deadline(self):
        self.rooms["study"].update(temp=25,outdoor=25)
        self.state["deadline"]={"study":0,"living":None}
        self.state["future"]=[dict(after=9,room="study",occupied=False,need=self.needs["living"]),
                              dict(after=20,room="study",occupied=True,need=self.needs["study"])]
        best=plan(self.state)["best"]
        self.assertEqual([x["deadlines"]["study"] for x in best["segments"]],[0,None,35])

    def test_future_constraints_cannot_be_ignored(self):
        self.state["future"]=[dict(after=40,room="living",occupied=True,need=dict(self.needs["living"],min_light=85,max_light=10))]
        self.assertIsNone(plan(self.state)["best"])
        self.state["future"][0]["after"]=57
        self.assertIsNotNone(plan(self.state)["best"])


if __name__ == "__main__":
    unittest.main()
