import os, sys, unittest, json, threading
from unittest.mock import patch, MagicMock
from http.server import BaseHTTPRequestHandler,HTTPServer
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import desk,chat_api as api

class Config(unittest.TestCase):
    def test_rejects_secrets_in_url_unsafe_destinations_and_bad_protocol(self):
        for value in ['','http://example.org','file:///tmp/a','https://user:key@example.org','https://example.org/?key=secret','https://example.org/#key','https://host:70000','https://x\\@foo','http://127.0.0.1.evil','https://a/path/../b','https://a/\nfoo','https://a/secret%20key']:
            with self.subTest(value=value),self.assertRaises(ValueError):api.endpoint('chat',value)
        with self.assertRaises(ValueError):api.endpoint('bad','https://example.org')
        with self.assertRaises(ValueError):api.endpoint('chat','https://host/v1/responses')
    def test_full_url_or_prefix_and_endpoint_isolation(self):
        for mode,base,expected in [('chat','https://example.org','https://example.org/v1/chat/completions'),('chat','https://example.org/v1/','https://example.org/v1/chat/completions'),('chat','https://example.org/api/v2/chat/completions','https://example.org/api/v2/chat/completions'),('responses','https://api.openai.com/v1','https://api.openai.com/v1/responses'),('ollama','http://localhost:11434','http://localhost:11434/api/chat')]:
            self.assertEqual(api.endpoint(mode,base),expected)
        self.assertNotEqual(api.target('https://one.invalid/v1/chat/completions'),api.target('https://two.invalid/v1/chat/completions'))
        self.assertNotEqual(api.target('https://one.invalid/v1/chat/completions'),api.target('https://one.invalid/v1/responses'))
    def test_loopback_all_protocols_and_history(self):
        calls=[]
        class Service(BaseHTTPRequestHandler):
            def log_message(self,*a):pass
            def do_POST(self):
                body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append((self.path,self.headers.get('Authorization'),body))
                if self.path.endswith('/responses'):data={'status':'completed','output':[{'type':'message','content':[{'type':'output_text','text':'[开心]成功啦'}]}]}
                elif self.path=='/api/chat':data={'done':True,'message':{'content':'[开心]成功啦'}}
                else:data={'choices':[{'finish_reason':'stop','message':{'content':'[开心]成功啦'}}]}
                self.send_response(200);self.end_headers();self.wfile.write(json.dumps(data).encode())
        with HTTPServer(('127.0.0.1',0),Service) as server,patch.object(api,'read_key',return_value='testing'):
            server.timeout=2
            for mode in ['chat','responses','ollama']:
                thread=threading.Thread(target=server.handle_request);thread.start()
                profile=api.Profile(mode,'http://127.0.0.1:'+str(server.server_port),'example-chat',True)
                reply=api.respond(profile,'早上有什么安排',[['好','嗯']]);thread.join(3)
                self.assertEqual(reply,dict(mood='开心',text='成功啦'));self.assertFalse(thread.is_alive())
        self.assertEqual([c[0] for c in calls],['/v1/chat/completions','/v1/responses','/api/chat'])
        for _,auth,body in calls:
            self.assertEqual(auth,'Bearer testing');self.assertFalse(body['stream']);self.assertNotIn('testing',str(body));self.assertIn('早上有什么安排',str(body));self.assertIn('嗯',str(body))
    def test_malformed_or_truncated_reply_never_enters_chat(self):
        for mode,body in [('chat',{}),('responses',{'status':'incomplete'}),('ollama',{'done':False}),('chat',{'choices':[]})]:
            with self.assertRaises(RuntimeError):api.decode(mode,body)
    def test_never_follow_redirect_or_leak_header(self):
        for code in (302,401,402,429,500):
            with patch.object(api,'read_key',return_value='secret-fixture'),patch.object(api.http.client,'HTTPSConnection') as connect:
                conn=connect.return_value;conn.getresponse.return_value.status=code
                with self.assertRaises(RuntimeError) as caught:api.respond(api.Profile('chat','https://example.org/v1','example',True),'问题',[])
                self.assertEqual(conn.request.call_count,1);self.assertNotIn('secret-fixture',str(caught.exception))
    def test_missing_key_and_secret_content_never_submit(self):
        with patch.object(api,'read_key',return_value=''),patch.object(api.http.client,'HTTPSConnection') as call:
            for text in ['你好','验证码 123456']:
                with self.assertRaises((ValueError,RuntimeError)):api.respond(api.Profile('chat','https://example.org/v1','x',True),text,[])
            call.assert_not_called()

class SettingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=desk.QApplication.instance() or desk.QApplication([])
    def setUp(self):
        self.w=w=desk.Desk(None,18081,'test');self.addCleanup(w.close);w.activity.available=False;w.show();self.app.processEvents()
    def test_editor_never_displays_or_reads_saved_key(self):
        with patch.object(api,'read_key') as read,patch.object(api,'respond') as submit:
            d=api.Settings(self.w);self.addCleanup(d.close);self.assertEqual(d.key.echoMode(),desk.QLineEdit.Password);self.assertFalse(d.key.text())
            self.assertGreaterEqual(d.protocol.count(),3);read.assert_not_called();submit.assert_not_called()
    def test_form_saves_only_metadata_and_switching_hosts_requires_new_key(self):
        class Memory(dict):
            def value(self,k,default,type=None):return self.get(k,default)
            def setValue(self,k,value):self[k]=value
            def sync(self):pass
        store=Memory()
        with patch.object(api,'prefs',return_value=store),patch.object(api,'save_key') as save,patch.object(api,'read_key') as read,patch.object(api,'respond') as send:
            d=api.Settings(self.w);self.addCleanup(d.close)
            d.provider.setCurrentIndex(1);d.base.setText('https://one.invalid/v1');d.model.setText('chat-test');d.key.setText('fixture-only')
            d.save();self.assertEqual(d.result(),d.Accepted);self.assertNotIn('fixture-only',str(store));self.assertFalse(d.key.text())
            self.assertEqual(api.current().url,'https://one.invalid/v1/chat/completions');save.assert_called_once()
            other=api.Settings(self.w);self.addCleanup(other.close)
            other.key.setText('different-credential');other.base.setText('https://two.invalid/v1');self.assertFalse(other.key.text())
            other.save();self.assertNotEqual(other.result(),other.Accepted);self.assertIn('API Key',other.hint.text());self.assertEqual(api.current().base,'https://one.invalid/v1')
            read.assert_not_called();send.assert_not_called()

    def test_cloud_cancel_and_confirm_no_memory_card_or_notifications(self):
        w=self.w;w.text.setText('介绍一下宇宙');w.notes={'饮品':'示例隐私'};w.history=[['上一轮','回答']]
        cfg=api.Profile('chat','https://example.org/v1','test',True)
        with patch.object(api,'current',return_value=cfg),patch.object(api,'confirm',return_value=False) as consent,patch.object(w,'work') as run,patch.object(api,'respond') as send:
            w.send();run.assert_not_called();self.assertEqual(w.text.text(),'介绍一下宇宙');consent.assert_called_once()
            consent.return_value=True;w.send();run.call_args.args[1]();send.assert_called_once();self.assertNotIn('示例隐私',str(send.call_args))
