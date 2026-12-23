"""Wait for the peer-disabled pool, then validate, publish locally, and update the paper."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from run_intervention_pool import save,now,exclusive_lock
import run_experiments as h

FILES=['experiments/analyze_interventions.py','experiments/publish_external_controls.py',
       'experiments/peer_disabled_study.py','experiments/update_policy_paper.py',
       'experiments/summarize_peer_disabled.cjs','docs/results/interventions/pairwise-stats.js',
       'MobileBankMarkets_v1.nlogox','MobileBankMarkets_v2.nlogox']


def main(args):
    root=args.out.resolve()
    state=root/'finalization.json'
    hashes={name:hashlib.sha256((h.ABM/name).read_bytes()).hexdigest() for name in FILES}
    manifest=root/'finalization-inputs.json'
    if manifest.exists():
        old=json.loads(manifest.read_text())
        if old['sha256']!=hashes:
            raise ValueError('Finalizer inputs changed; review before resuming')
    else:
        save(manifest,{'created_utc':now(),'sha256':hashes})
    previous=root/'dashboard-before'
    if not previous.exists():
        shutil.copytree(h.ABM/'docs/results/interventions/data',previous)
    save(state,{'state':'waiting','pid':os.getpid(),'updated_utc':now()})
    last_heartbeat=0.0
    while True:
        status_path=root/'status.json'
        if status_path.exists():
            try:
                status=json.loads(status_path.read_text(encoding='utf-8'))
            except (PermissionError,json.JSONDecodeError):
                # OneDrive can briefly lock a status file during atomic replacement.
                time.sleep(2)
                continue
            if status['state']=='complete':break
            if status['state'] in ['failed','stopped']:
                raise RuntimeError('Simulation pool '+status['state']+'; completed dashboard retained')
            if time.monotonic()-last_heartbeat>=30:
                save(state,{'state':'waiting','pid':os.getpid(),'updated_utc':now(),
                            'successful_runs':status.get('successful_runs',0),'planned_runs':715200})
                last_heartbeat=time.monotonic()
        time.sleep(15)
    for name,expected in hashes.items():
        if hashlib.sha256((h.ABM/name).read_bytes()).hexdigest()!=expected:
            raise ValueError('Finalizer input changed: '+name)
    save(state,{'state':'validating_dashboard','updated_utc':now()})
    subprocess.run([sys.executable,'-X','utf8','-u',str(h.ABM/'experiments/publish_external_controls.py'),
        '--source',str(args.source),'--controls',str(args.controls),'--subsidies',str(args.subsidies),
        '--access-benchmarks',str(args.access_benchmarks),'--peer-disabled',str(root),'--previous',str(previous)],check=True)
    subprocess.run([args.node,str(h.ABM/'experiments/summarize_peer_disabled.cjs')],check=True)
    save(state,{'state':'updating_document','updated_utc':now(),'dashboard_runs':2587200})
    review=h.ABM.parent/'output/.simulation-paper-review/peer-disabled-complete'
    while True:
        result=subprocess.run([args.document_python,'-X','utf8',str(h.ABM/'experiments/update_policy_paper.py'),
                               '--review-dir',str(review)])
        if result.returncode==0:break
        if result.returncode!=75:
            raise RuntimeError(f'Paper update exited with code {result.returncode}; dashboard is complete')
        save(state,{'state':'waiting_for_document_unlock','updated_utc':now(),'dashboard_runs':2587200})
        time.sleep(30)
    save(state,{'state':'complete','updated_utc':now(),'runs':2587200,'peer_disabled_runs':715200,
                'document_review':str(review),'github_pushed':False})
    print('Complete results exported locally; paper updated and rendered in Microsoft Word.',flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,required=True)
    parser.add_argument('--source',type=Path,default=h.ABM/'results/v2-interventions-2026-12-15-final')
    parser.add_argument('--controls',type=Path,default=h.ABM/'results/v2-external-controls-final')
    parser.add_argument('--subsidies',type=Path,default=h.ABM/'results/v2-commission-subsidies')
    parser.add_argument('--access-benchmarks',type=Path,default=h.ABM/'results/v2-universal-access')
    parser.add_argument('--node',default='C:/Program Files/nodejs/node.exe')
    parser.add_argument('--document-python',default='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1218-836-0_26.1218.836.0_x64__3k8sg7r9htsxt/dependencies/python/python.exe')
    args=parser.parse_args()
    awake=False
    try:
        if os.name=='nt':
            import ctypes
            awake=bool(ctypes.windll.kernel32.SetThreadExecutionState(0x80000001))
        with exclusive_lock(args.out/'finalizer.lock'):
            main(args)
    except Exception as error:
        save(args.out/'finalization.json',{'state':'failed','updated_utc':now(),'error':str(error)})
        raise
    finally:
        if awake:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
