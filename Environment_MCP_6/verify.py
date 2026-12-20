"""Run with Python 3.11+ and requirements.txt. No network or credentials needed."""
from pathlib import Path
import json,sys
root=Path(__file__).parent
tools={t['name']:t for t in json.loads((root/'tools.json').read_text('utf8'))['tools']}
rows=json.loads((root/'examples.json').read_text('utf8'))
assert len(rows)==12 and len(tools)==6
if '--oracle-only' not in sys.argv:
    from jsonschema import Draft202012Validator as V
    for t in tools.values():
        V.check_schema(t['inputSchema'])
        V.check_schema(t['outputSchema'])
    for x in rows:
        t=tools[x['params']['name']]
        V(t['inputSchema']).validate(x['params']['arguments'])
        V(t['outputSchema']).validate(x['expected'])
        assert not V(t['inputSchema']).is_valid(dict(x['params']['arguments'],unwanted=1))
    for i,changes in [(3,dict(brightness=101)),(4,dict(setpoint=25)),(4,dict(power=True)),(6,dict(setpoint=21)),(8,dict(minutes=0)),(8,dict(minutes=241))]:
        t=tools[rows[i]['params']['name']]
        assert not V(t['inputSchema']).is_valid(dict(rows[i]['params']['arguments'],**changes))
    print('PASS 6 schema pairs, 12 examples, 18 invalid inputs rejected')
if '--schema-only' not in sys.argv:
    from reference import Oracle
    s=Oracle()
    def call(i,**change):
        p=rows[i]['params']
        return s.call(p['name'],dict(p['arguments'],**change))
    for i,x in enumerate(rows):
        assert call(i)==x['expected'],i
    assert call(8)==rows[8]['expected']
    assert call(8,minutes=2)['error']['code']=='COMMAND_ID_REUSED'
    assert call(3,command_id='c9')['error']['code']=='REVISION_CONFLICT'
    assert call(7,home_id='other')['error']['code']=='HOME_NOT_FOUND'
    assert call(0,home_id='other')['revision']==0
    assert call(7,home_id='other')['error']['code']=='RECEIPT_NOT_FOUND'
    assert call(0)['revision']==5
    assert call(8,command_id='tick2',expected_revision=5)['data']['events'][0]['occupied'] is None
    assert call(8,command_id='tick3',expected_revision=6,minutes=1)['minute']==11
    assert call(1,expected_revision=7)['data']['stale']
    print('PASS 12 reference calls, replay, conflict, isolation, low confidence and expiry')

