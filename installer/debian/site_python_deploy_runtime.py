"""Root adapter for code-only deployment on a proved active HTTPS Python site.

Not routed to a web/agent endpoint in this release. The caller must hold
exclusive maintenance and account locks and separately authorize the job.
All file writes and reads of tenant code occur in the dedicated UID helper.
"""
import json,os,subprocess
from pathlib import Path
import activate_hosting_site as hosting
import activate_hosting_tls as tls
from activate_python_tls import verify_identity,verify_http,probe_https_path,probe_redirect,syntax
from activate_python_http import probe_socket
from site_python_runtime import app_for,ctl,state
from site_python_starter import probe_identity
from site_python_publication import plan as public_plan
from site_python_ready import check as python_ready
from site_publication_inventory import load
from site_hosting_tls_transaction import read_record,tls_record_for
from site_hosting_transaction import require
from site_python_code_swap import validate_parts,digest
from site_python_deploy_transaction import validate
from release_compatibility import APP,compatible_pair
from deploy_python import probe

MINIMUM=207


class Runtime:
    def __init__(self,target,occupied,pair):
        self.target=target;self.occupied=occupied;self.pair=pair;self.app=app_for(target)
        self.names=(self.app.name+'.socket',self.app.name+'.service')
        self.config=self.candidate()

    def candidate(self):
        ips=hosting.read_ips();answers=hosting.dns_answers(self.target.site,list(self.target.names))
        return public_plan(self.app,list(self.target.names),ips,answers,self.occupied,contact=tls.contact())

    def exact(self,*,live):
        require(os.geteuid()==0 and compatible_pair(MINIMUM)==self.pair and python_ready(),
                'runtime Python nao homologado ou release mudou')
        require(load(self.target.site.slug)==(self.target,'active',self.occupied)
                and not self.target.site.local and self.candidate()==self.config,'inventario Python mudou')
        require(read_record(hosting.STATE/('tls-'+self.target.site.slug+'.json'))==tls_record_for(self.config,'active'),
                'diario TLS Python divergente')
        verify_identity(self.target,self.config,live=live)
        verify_http(self.target,self.config,base=Path('/'),state=hosting.STATE,tls=True)
        # Never issue, renew, or add a certificate as part of code deployment.
        result=tls.verify_certificate(self.config)
        hosting.services();syntax()
        return result

    def cli(self,action,job,payload=b'',*,protocol=None,fingerprint=None):
        require(action in ('stage','snapshot','live','switch','restore'),'operacao Python invalida')
        script=APP/'installer/debian/site_python_candidate_cli.py'
        args=['/usr/sbin/runuser','-u',self.target.site.user,'--','/usr/bin/python3','-I','-B',
              str(script),action,self.target.site.slug,job]
        if action=='stage':
            require(protocol==self.app.protocol and fingerprint==self.target.fingerprint,'runtime candidato mudou')
            args+=['--protocol',protocol,'--fingerprint',fingerprint]
        else:require(protocol is None and fingerprint is None,'argumentos candidato inesperados')
        # Only trusted helper code runs, as the site's UID. No shell and no
        # raw tenant source or subprocess error is projected to the panel.
        result=subprocess.run(args,input=payload,check=True,timeout=45,capture_output=True,
                              env={'PATH':'/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C.UTF-8'})
        require(0<len(result.stdout)<=4096,'resposta candidato invalida')
        value=json.loads(result.stdout);require(isinstance(value,dict),'resposta candidato invalida')
        return value

    def proof(self,job):
        value=self.cli('snapshot',job)
        require(set(value)=={'previous','candidate'},'manifesto candidato invalido')
        return {'previous':validate_parts(value['previous']),
                'candidate':validate_parts(value['candidate'],candidate=True)}

    def preflight(self,record):
        record=validate(record)
        require(record['slug']==self.target.site.slug and record['site_fingerprint']==self.target.fingerprint,
                'identidade deploy mudou')
        self.exact(live=True)
        require(self.proof(record['job'])=={'previous':record['previous_parts'],'candidate':record['candidate_parts']},
                'plano Python mudou')
        # Prove the previous application before accepting a rollback obligation.
        return self.verify(record,record['previous'])

    def stop(self,record):
        self.exact(live=False)
        ctl('stop',*self.names)
        require(all(state(name)=='inactive' for name in self.names) and not os.path.lexists(self.app.socket),
                'socket/servico Python nao suspenso')
        return True

    def swap(self,action,record):
        require(action in ('switch','restore'),'operacao de troca invalida')
        self.exact(live=False)
        require(all(state(name)=='inactive' for name in self.names) and not os.path.lexists(self.app.socket),
                'runtime Python ainda ativo')
        value=json.dumps({'previous':record['previous_parts'],'candidate':record['candidate_parts']},
                         sort_keys=True,separators=(',',':')).encode('ascii')
        return self.cli(action,record['job'],value)=={'done':True}

    def switch(self,record):return self.swap('switch',record)

    def start(self,record):
        self.exact(live=False);ctl('start',self.names[0])
        self.exact(live=True)
        return True

    def verify(self,record,expected):
        fingerprint=self.exact(live=True)
        require(digest(validate_parts(self.cli('live',record['job'])))==expected,'codigo Python ativo divergente')
        # The wrapper probe alone would not prove the application responds.
        probe(self.app)
        name,marker=probe_identity(self.target.fingerprint)
        probe_socket(self.app,name,marker)
        probe_https_path(self.config,'/'+name,marker.encode('ascii'),fingerprint)
        probe_redirect(self.config)
        self.exact(live=True)
        return True

    def restore(self,record):
        # Stop after a failed switch/start, reclassify exact artifacts before
        # moving, then start only the original site's socket.
        self.stop(record)
        require(self.swap('restore',record),'restauracao de codigo nao comprovada')
        return self.start(record)
