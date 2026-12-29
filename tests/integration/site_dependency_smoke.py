"""Real exact-plan APT exercise in disposable Debian CI, never on the VPS."""
import os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'installer/debian'))
from site_dependency_maintenance import APT,PACKAGES,installed,simulation,exact,expected_after,run,require
from site_sftp_password_pam import package_proof


def main():
    require(os.getenv('GITHUB_ACTIONS')=='true' and os.getenv('VPS_CONTROL_CI_DISPOSABLE')=='1'
            and os.geteuid()==0 and Path('/.dockerenv').exists(),'container CI descartavel obrigatorio')
    for component in ('python','sftp-password'):
        before=installed()
        output=run(*APT,'-s','install',*PACKAGES[component])
        # The disposable container uses no private package credentials.
        # Preserve the exact simulation in CI for precise policy diagnostics.
        print(output,flush=True)
        plan=simulation(component,output,before)
        pins=exact(plan)
        require(simulation(component,run(*APT,'-s','install',*pins),before)==plan,'simulacao exata divergente')
        # Actual packages installed by the test container, not root QA CLI.
        run(*APT,'-y','install',*pins,timeout=180)
        require(expected_after(before,installed(),plan),'inventario apos APT divergente')
        print('OK plano APT Debian real: '+component+' ('+str(len(pins))+' pacotes)',flush=True)
    require(run('/usr/bin/python3','-c','import venv,gunicorn,uvicorn; print("ok")').strip()=='ok','runtime ausente')
    require(package_proof(),'PAM ausente')


if __name__=='__main__':main()
