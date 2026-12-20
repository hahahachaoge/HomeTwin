"""Offline regression of the six-tool observation and time-advance boundary."""
import json
import unittest
from collections import Counter
from app import Oracle
from reference import ROOT, schedule, sample
from radar.radar import feature, held_out, predict_feature


class Sense31(unittest.TestCase):
    def test_unseen_features_real_classification(self):
        directory=ROOT/'radar'
        archived={r['sample_id']:r for r in json.loads((directory/'replay.json').read_text('utf8'))}
        self.assertEqual(set(archived),set(held_out()))
        self.assertEqual(len(archived),240)
        for t in [0,5,10]:
            key=schedule[t][1]
            self.assertTrue((feature((directory/(key+'.png')).read_bytes())==held_out()[key]).all())
        counts=Counter()
        for t in schedule:
            item=sample(t)
            key=item['sample_id']
            self.assertGreater(int(key[1:]),160)
            # Neutral key must leave classification untouched.
            neutral=predict_feature(held_out()[key],'blind')
            for field in ['transition','confidence','activity']:
                self.assertEqual(item[field],archived[key][field])
                self.assertEqual(item[field],neutral[field])
            self.assertIs(item['occupied'],True if item['activity']=='active' else None)
            if item['confidence']<.7 or key[0] in 'EF':
                self.assertIsNone(item['occupied'])
            counts[item['activity']]+=1
        self.assertEqual(counts,{'active':128,'unknown':112})

    def test_continuous_replay(self):
        engine=Oracle()
        def call(tool,**args):
            response=engine.call(tool,dict(home_id='continuous',**args))
            self.assertTrue(response['ok'])
            return response
        call('get_home_state',init=True)
        first=call('get_radar_observation',room='study',expected_revision=0)['data']
        self.assertEqual(first['sample_id'],'A171')
        ids={first['sample_id']}
        for i in range(1,240):
            args=dict(command_id='clock'+str(i),expected_revision=i-1,minutes=240)
            tick=call('advance_environment',**args)
            self.assertEqual(tick,call('advance_environment',**args))
            self.assertEqual(tick['minute'],5*i)
            self.assertEqual(tick['data']['unconsumed'],235)
            event,=tick['data']['events']
            read=call('get_radar_observation',room=event['room'],expected_revision=i)
            self.assertEqual(event,read['data'])
            self.assertEqual(event['observed_minute'],5*i)
            self.assertNotIn(event['sample_id'],ids)
            ids.add(event['sample_id'])
        self.assertEqual(ids,set(held_out()))
        end=call('advance_environment',command_id='end',expected_revision=239,minutes=11)
        self.assertEqual(end['data']['events'],[])
        for room in ('study','living'):
            self.assertTrue(call('get_radar_observation',room=room,expected_revision=240)['data']['stale'])


if __name__=='__main__':
    unittest.main()
