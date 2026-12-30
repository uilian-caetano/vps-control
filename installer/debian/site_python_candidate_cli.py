"""Fixed candidate operations invoked by a future root coordinator as site UID."""
import argparse,json,os,pwd,re,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from site_python_bundle import MAX_ARCHIVE
from site_python_stage import stage_archive,JOB
from site_python_code_swap import snapshot,live_snapshot,switch,restore
from site_specs import SiteSpec

ROOT=Path('/srv/vps-control/sites')
SHA=re.compile(r'[a-f0-9]{64}\Z')
SMALL=2048


def execute(action,slug,job,payload,*,protocol=None,fingerprint=None,root=ROOT):
    if action not in ('stage','snapshot','live','switch','restore') or not isinstance(job,str) or not JOB.fullmatch(job):
        raise ValueError('pedido de candidato invalido')
    # SiteSpec validates slug syntax; the fixed account and path never come
    # from user-supplied filesystem or command parameters.
    site=SiteSpec(slug,'fixture.example.com',local=True);account=pwd.getpwnam(site.user)
    if account.pw_uid<=0 or account.pw_gid<=0 or (os.geteuid(),os.getegid())!=(account.pw_uid,account.pw_gid):
        raise ValueError('UID dedicado obrigatorio')
    app=Path(root)/slug/'app';uid,gid=account.pw_uid,account.pw_gid
    if action=='stage':
        if protocol not in ('wsgi','asgi') or not isinstance(fingerprint,str) or not SHA.fullmatch(fingerprint):
            raise ValueError('runtime candidato invalido')
        return stage_archive(payload,app,job,protocol,fingerprint,uid,gid)
    if protocol is not None or fingerprint is not None:raise ValueError('argumento inesperado')
    if not isinstance(payload,bytes) or len(payload)>SMALL:raise ValueError('manifesto candidato grande')
    if action in ('snapshot','live'):
        if payload:raise ValueError('argumento inesperado')
        return (snapshot if action=='snapshot' else live_snapshot)(app,job,uid,gid)
    plan=json.loads(payload)
    if not isinstance(plan,dict) or set(plan)!={'previous','candidate'}:raise ValueError('manifesto candidato invalido')
    operation=switch if action=='switch' else restore
    return {'done':operation(app,job,plan['previous'],plan['candidate'],uid,gid) is True}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('stage','snapshot','live','switch','restore'))
    parser.add_argument('slug');parser.add_argument('job')
    parser.add_argument('--protocol',choices=('wsgi','asgi'));parser.add_argument('--fingerprint')
    args=parser.parse_args();os.umask(0o077)
    try:
        cap=MAX_ARCHIVE if args.action=='stage' else SMALL
        value=execute(args.action,args.slug,args.job,sys.stdin.buffer.read(cap+1),
                      protocol=args.protocol,fingerprint=args.fingerprint)
        print(json.dumps(value,separators=(',',':'),ensure_ascii=True))
    except (OSError,ValueError,RuntimeError,KeyError):
        # The worker will publish only a fixed status, not raw private code.
        sys.exit('Operacao de candidato recusada.')


if __name__=='__main__':main()
