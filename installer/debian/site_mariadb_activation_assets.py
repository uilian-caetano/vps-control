"""Exact filesystem assets for fresh MariaDB activation, not a daemon adapter.

Only fixed config/drop-in and private marker directory are addressed. The
caller holds component/hosting/update locks and verifies the original fresh
APT receipt, no service and sufficient memory before prepare(). No data
directory is opened, read, modified or deleted.
"""
import json,os,re,stat
from pathlib import Path
from site_mariadb_host_transaction import CONFIG,DROP_IN
from site_mariadb_contract import CONFIG as CONFIG_PATH,DROP_IN as DROP_IN_PATH
from site_mariadb_runtime import ROOT,HOST,TENANTS
from site_hosting_transaction import directory,create,check_file,journal,require,sync_directory
from site_hosting_tls_transaction import read_record

JOB=re.compile(r'[a-f0-9]{32}\Z')
def inode(path):
    i=path.lstat();return {'device':i.st_dev,'inode':i.st_ino,'mode':stat.S_IMODE(i.st_mode)}

class Assets:
    """Internal adapter; alternate base is for disposable fixture only."""
    def __init__(self,base,receipt,job):
        self.base=Path(base);self.receipt=Path(receipt);self.job=job
        require(self.base.is_absolute() and type(job) is str and JOB.fullmatch(job),'identidade de candidato MariaDB inválida')
        self.paths={'config':self.base/CONFIG_PATH.lstrip('/'),'dropin':self.base/DROP_IN_PATH.lstrip('/'),
                    'root':self.base/str(ROOT).lstrip('/'),'tenants':self.base/str(TENANTS).lstrip('/'),
                    'host':self.base/str(HOST).lstrip('/')}
        self.paths['unitdir']=self.paths['dropin'].parent
        self.contents={'config':CONFIG.encode('ascii'),'dropin':DROP_IN.encode('ascii')}

    def secure_parent(self,path):
        relative=path.relative_to(self.base)
        require(not any(part in ('..','.') for part in relative.parts),'caminho MariaDB divergente')
        parent=self.base;directory(parent)
        for part in relative.parts[:-1]:
            parent=parent/part;directory(parent)

    def preflight(self):
        directory(self.receipt.parent,private=True)
        require(not os.path.lexists(self.receipt),'transação anterior MariaDB exige revisão')
        for name in ('config','dropin','tenants','host'):
            require(not os.path.lexists(self.paths[name]),'recurso MariaDB pré-existente')
        self.secure_parent(self.paths['dropin']);directory(self.paths['unitdir'])
        path=self.paths['root'];self.secure_parent(path)
        if os.path.lexists(path):
            directory(path,private=True)
            require(not any(path.iterdir()),'diretório MariaDB pré-existente não vazio')
        self.secure_parent(self.paths['config'])
        return True

    def _record(self,value,initial=False):
        journal(self.receipt,value,initial=initial)

    def read(self):
        value=read_record(self.receipt)
        require(set(value)=={'version','job','created','prior_dirs','phase'} and type(value['version']) is int and value['version']==1 and value['job']==self.job
                and type(value['created']) is dict and set(value['created'])<=set(self.paths)-{'unitdir'}
                and type(value['prior_dirs']) is dict and set(value['prior_dirs'])=={'root','unitdir'},'diário de ativos divergente')
        def valid(v):
            return type(v) is dict and set(v)=={'device','inode','mode'} and all(type(x) is int and x>=0 for x in v.values())
        require(all(valid(v) for v in value['created'].values()) and all(v is None or valid(v) for v in value['prior_dirs'].values()),
                'identidade de ativo inconclusiva')
        return value

    def _add(self,record,name,body=None,mode=0o700):
        path=self.paths[name];self.secure_parent(path)
        require(not os.path.lexists(path),'candidato MariaDB concorrente')
        # A crash after create but before the receipt is durable is uncertain;
        # no future process may adopt an unrecorded resource.
        if body is None:
            path.mkdir(mode=mode);path.chmod(mode);directory(path,private=mode==0o700)
        else:
            create(path,body,mode)
        sync_directory(path.parent)
        record['created'][name]=inode(path)
        self._record(record)

    def prepare(self,*,fresh_verified=False):
        require(fresh_verified is True and self.preflight() is True,'preparo original MariaDB não comprovado')
        prior={name:inode(self.paths[name]) if os.path.lexists(self.paths[name]) else None for name in ('root','unitdir')}
        row={'version':1,'job':self.job,'created':{},'prior_dirs':prior,'phase':'preparing'}
        self._record(row,initial=True)
        path=self.paths['root']
        if prior['root'] is None:self._add(row,'root',mode=0o700)
        else:require(inode(path)==prior['root'] and not any(path.iterdir()),'diretório candidato mudou')
        require(prior['unitdir'] is not None and inode(self.paths['unitdir'])==prior['unitdir'],'diretório systemd mudou')
        self._add(row,'tenants',mode=0o700)
        for name in ('config','dropin'):
            self._add(row,name,self.contents[name],mode=0o644)
        row['phase']='prepared';self._record(row)
        return self.prove_prepared()

    def _prove(self,name,record):
        path=self.paths[name]
        self.secure_parent(path)
        require(inode(path)==record['created'][name],'identidade de ativo MariaDB mudou')
        if name in self.contents:check_file(path,self.contents[name])
        elif name=='host':
            # Host marker contents are independently checked by verify_managed.
            read_record(path)
        else:directory(path,private=name!='unitdir')

    def _prove_prior(self,row):
        for name,prior in row['prior_dirs'].items():
            if name in row['created']:require(prior is None,'diretório anterior não pode ser adotado');continue
            path=self.paths[name]
            if prior is None:require(not os.path.lexists(path),'diretório não registrado exige revisão')
            else:
                require(os.path.lexists(path) and inode(path)==prior,'diretório anterior mudou')
                directory(path,private=name=='root')

    def prove_prepared(self):
        record=self.read()
        require(record['phase']=='prepared' and {'config','dropin','tenants'}<=set(record['created'])
                and 'host' not in record['created'] and not os.path.lexists(self.paths['host']),
                'ativos MariaDB não preparados')
        self._prove_prior(record)
        for name in record['created']:self._prove(name,record)
        require(not any(self.paths['tenants'].iterdir()),'inventário inicial MariaDB não vazio')
        return True

    def prove_for_stop(self):
        row=self.read()
        require(row['phase'] in ('prepared','committing','committed') and {'config','dropin','tenants'}<=set(row['created']),
                'ativos candidato não comprovados')
        self._prove_prior(row)
        for name in row['created']:self._prove(name,row)
        require(not any(self.paths['tenants'].iterdir()),'tenant inesperado exige revisão')
        return True

    def commit_host(self,marker,*,proved=False):
        require(proved is True and self.prove_prepared(),'host MariaDB não comprovado')
        require(type(marker) is dict and set(marker)=={'version','status','baseline'}
                and marker['version']==1 and marker['status']=='active','marcador host inválido')
        row=self.read();row['phase']='committing';self._record(row)
        self._add(row,'host',( json.dumps(marker,sort_keys=True)+'\n').encode('utf-8'),mode=0o600)
        require(read_record(self.paths['host'])==marker,'marcador MariaDB divergente')
        row['phase']='committed';self._record(row);return True

    def rollback(self,*,service_stopped=False,expected_marker=None):
        require(service_stopped is True,'serviço MariaDB não suspenso')
        row=self.read();created=set(row['created'])
        require(row['phase'] in ('preparing','prepared','committing','committed','rolling-back'),'estado MariaDB exige revisão')
        # All existing candidate resources must have positive create receipts,
        # no other contents or changed metadata. No best-effort deletion.
        for name in ('config','dropin','tenants','host'):
            require(os.path.lexists(self.paths[name])==(name in created),'ativo MariaDB não registrado')
        self._prove_prior(row)
        for name in sorted(created):self._prove(name,row)
        if 'host' in created:
            require(expected_marker is not None and read_record(self.paths['host'])==expected_marker,
                    'marcador host alterado')
        for parent,children in (('root',{'tenants','host'}),('tenants',set())):
            path=self.paths[parent]
            if os.path.lexists(path):
                directory(path,private=parent!='unitdir')
                expected={self.paths[x].name for x in children&created}
                require({entry.name for entry in path.iterdir()}==expected,'diretório candidato alterado')
        row['phase']='rolling-back';self._record(row)
        for name in ('host','config','dropin','tenants','root'):
            if name not in created:continue
            self._prove(name,row)
            path=self.paths[name]
            if name in ('tenants','root'):path.rmdir()
            else:path.unlink()
            sync_directory(path.parent)
            del row['created'][name];self._record(row)
        row['phase']='rolled-back';self._record(row)
        return True

def system_assets(job,receipt):
    require(os.geteuid()==0,'ativos de MariaDB exigem root')
    return Assets(Path('/'),receipt,job)
