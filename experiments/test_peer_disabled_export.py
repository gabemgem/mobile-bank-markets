"""Exercise the complete exporter on a small, balanced matched-study fixture."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import analyze_interventions as a
import external_controls
import intervention_study as study
import peer_disabled_study as off
import publish_external_controls as publish


class PeerDisabledExport(unittest.TestCase):
    def test_export_preserves_old_results_and_reuses_one_off_run_per_pair(self):
        spec, base, catalog, identity = study.load(study.DEFAULT)
        spec = spec | {'full': spec['full'] | {'sizes': [2], 'replicates': [1], 'seeds': [1,2]}}
        catalog = [r for r in catalog if int(r['n_nodes'])==2 and int(r['replicate'])==1]
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            source, controls, disabled = [root/name for name in ['source','controls','off']]
            before, after = root/'before', root/'after'

            def save(path, value):
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(value), encoding='utf-8')

            def results(path, rows):
                saved=[]
                for row in rows:
                    is_off=row['scenario'].startswith('off-')
                    external=row['block']=='external'
                    service=(55 if is_off else 40 if external else 50 if row['trading-rule']=='Peer first' else 60)+row['model-seed']
                    v=dict.fromkeys(a.RAW,0)
                    v.update(n_kiosks=2,requested_count=4000,served_count=service*40,
                        cash_failed_count=(100-service)*40,service_pct=service,
                        deposit_requested_value=400000,withdrawal_requested_value=400000,
                        deposit_served_value=service*4000,withdrawal_served_value=service*4000,
                        deposit_service_pct=service,withdrawal_service_pct=service,final_cash=1000,final_efloat=1000)
                    if row['aggregator-coverage-count']==2:
                        v.update(aggregator_served=2,served_count=4000,service_pct=100,cash_failed_count=0,
                            deposit_served_value=400000,withdrawal_served_value=400000,
                            deposit_service_pct=100,withdrawal_service_pct=100)
                    saved.append(row|v|{'status':'ok'})
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('w',newline='',encoding='utf-8') as handle:
                    writer=csv.DictWriter(handle,fieldnames=list(saved[0]));writer.writeheader();writer.writerows(saved)

            batches=[]
            totals={'source':0,'controls':0,'off':0}
            for family in spec['generators']:
                graphs=study.graphs(catalog,family,2,[1]); name=family+'-n02'
                designs={'source':study.design(spec,base,graphs,[1,2],1000,full=True),
                         'controls':external_controls.design(spec,base,graphs),'off':off.design(spec,base,graphs)}
                batches.append({'batch':name,'phase':'full','generator':family,'n':2,'runs':len(designs['source'])})
                for kind, rows in designs.items():
                    target=root/kind/'full'/name
                    results(target/'results.csv',rows)
                    save(target/'manifest.json',{'config':{'intervention_identity':identity}})
                    totals[kind]+=len(rows)
            save(source/'plan.json',{'fingerprint':identity['fingerprint'],'batches':batches,'totals':{'full':totals['source']}})
            save(source/'supervisor/snapshot.json',{'input_hashes':{},'revision':'test'})
            for target,kind in [(controls,'controls'),(disabled,'off')]:
                save(target/'plan.json',{'original_fingerprint':identity['fingerprint'],'input_hashes':{},'runs':totals[kind],'rules':['Peer first']})
                save(target/'status.json',{'state':'complete'})
            with patch.object(study,'load',return_value=(spec,base,catalog,identity)),patch.object(off,'RUNS',totals['off']):
                a.analyze(source,before,controls)
                a.analyze(source,after,controls,peer_disabled=disabled)
            publish.verify(before,after,intervention_runs=totals['source'],control_runs=totals['controls'],peer_disabled_runs=totals['off'])
            table=publish.records(after/'graphs-pooled-off-spread.json',['graph','scenario','rule'])
            graph=next(r['network_id'] for r in catalog if r['generator']=='pooled')
            peer=table[graph,'off-spread','peer']; timed=table[graph,'off-spread','timed']
            self.assertEqual(peer['service'],timed['service'])
            self.assertEqual(peer['gain_rule'],5)
            self.assertEqual(timed['gain_rule'],-5)
            meta=json.loads((after/'metadata.json').read_text())
            self.assertEqual(meta['runs'],sum(totals.values()))
            self.assertEqual(meta['peer_disabled_runs'],totals['off'])
            self.assertEqual(meta['cases']['off-spread']['settings']['trading-rule'],'Peer first')
            self.assertIn('off-aggregator-full',meta['cases'])


if __name__=='__main__':
    unittest.main()
