import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_python import PythonSite
from site_specs import SiteSpec
from site_python_publication import plan

class PythonPublicationPlanTests(unittest.TestCase):
    def setUp(self):
        self.names=['app.example.net','alias.example.net']
        self.ips={'8.8.8.8'}
        self.answers={n:{'domain':n,'A':{'status':'resolvido','addresses':['8.8.8.8']},'AAAA':{'status':'sem_registro','addresses':[]}} for n in self.names}
    def test_wsgi_and_asgi_no_php_public_files(self):
        for protocol in ('wsgi','asgi'):
            app=PythonSite(SiteSpec('app-example',self.names[0]),protocol,'main:app')
            p=plan(app,self.names,self.ips,self.answers,set())
            self.assertEqual(p['domains'],self.names)
            self.assertEqual(p['stack'],'python-'+protocol)
            self.assertEqual(len(p['units']),2)
            self.assertIn('MemoryMax=192M',p['units'][app.name+'.service'])
            self.assertIn('RestrictAddressFamilies=AF_UNIX',p['units'][app.name+'.service'])
            for name in self.names:
                self.assertIn('server_name '+name+';',p['original'])
                self.assertIn('server_name '+name+';',p['https'])
            self.assertIn('proxy_pass http://unix:'+app.socket+':;',p['https'])
            self.assertIn('listen 443 ssl;',p['https'])
            self.assertIn('return 308 https://app.example.net$request_uri;',p['https'])
            self.assertNotIn('return 308',p['challenge_http'])
            self.assertIn('/.well-known/acme-challenge/',p['challenge_http'])
            self.assertIn('location ~ /\\.',p['https'])
            self.assertNotIn('fastcgi_pass',p['https'])
            self.assertNotIn('root /srv/vps-control/sites',p['https'])
            self.assertIn('--cert-name',p['command'])
    def test_refuse_occupied_and_unverified_dns(self):
        app=PythonSite(SiteSpec('app-example',self.names[0]),'asgi','main:app')
        with self.assertRaises(ValueError):plan(app,self.names,self.ips,self.answers,{self.names[1]})
        with self.assertRaises(ValueError):plan(app,self.names,self.ips,{},set())
        local=PythonSite(SiteSpec('app-test','app.test',local=True),'asgi','main:app')
        with self.assertRaises(ValueError):plan(local,['app.test'],self.ips,{},set())

    def test_dual_stack_and_alias_certificate(self):
        app=PythonSite(SiteSpec('app-example',self.names[0]),'wsgi','main:app')
        ips={'8.8.8.8','2001:4860:4860::8888'}
        for value in self.answers.values():value['AAAA']={'status':'resolvido','addresses':['2001:4860:4860::8888']}
        p=plan(app,self.names,ips,self.answers,set())
        self.assertIn('listen [::]:80;',p['original'])
        self.assertIn('listen [::]:443 ssl;',p['https'])
        self.assertIn('alias.example.net',p['command'])
