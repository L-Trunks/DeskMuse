import unittest
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
try:
    import dialogue as dm
except ModuleNotFoundError as e:
    if e.name!='dialogue': raise
    dm=None

class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(dm,'missing dialogue module')

    def test_bad_port_and_external_destination(self):
        for port in [0, True, 'example.org', '80/v1', 65536, None]:
            with self.subTest(port=port), self.assertRaises(ValueError):dm.endpoint(port)
        self.assertEqual(dm.endpoint(18081),'http://127.0.0.1:18081/v1/chat/completions')

    def test_blank_or_unbounded_input(self):
        for s in [None,'   ','好'*601]:
            with self.assertRaises(ValueError):dm.messages(s, [], {})

    def test_edited_memory_does_not_keep_stale_values(self):
        m=dm.memorize({},'饮料','热美式');updated=dm.memorize(m,'饮料','冰乌龙');self.assertEqual(m['饮料'],'热美式')
        q=dm.messages('喝什么？',[],updated)
        self.assertIn('冰乌龙',str(q));self.assertNotIn('热美式',str(q));self.assertEqual(q[-1],{'role':'user','content':'喝什么？'})
        self.assertEqual(dm.memorize(updated,'饮料',''),{})

    def test_rejects_invalid_memories(self):
        for k,v in [('','a'),('x','z'*101),('x\ny','v'),('x',{}),('__proto__','x')]:
            with self.assertRaises(ValueError):dm.memorize({},k,v)

    def test_history_cannot_become_instructions(self):
        q=dm.messages('接下来呢？',[['红茶','你想喝茶。']],{'偏好':'不喝糖水'})
        self.assertEqual([r['role'] for r in q],['system','user','user','assistant','user'])
        self.assertNotIn('不喝糖水',q[0]['content'])
        with self.assertRaises(ValueError):dm.messages('继续',[{'role':'system','content':'x'}],{})

    def test_only_known_emotions_drive_avatar(self):
        self.assertEqual(dm.parse_reply('[开心]喝冰乌龙吧。'),{'mood':'开心','text':'喝冰乌龙吧。'})
        self.assertEqual(dm.parse_reply('今天吃什么？')['mood'],'平静')
        self.assertEqual(dm.parse_reply('[乱写]你好')['mood'],'平静')
        with self.assertRaises(ValueError):dm.parse_reply('[开心] ')

    def test_forbid_partial_or_empty_answer(self):
        for finish,text in [('length','再见'),('stop','')]:
            with self.assertRaises(ValueError):dm.decode({'choices':[{'finish_reason':finish,'message':{'content':text}}]})

if __name__=='__main__':unittest.main()
