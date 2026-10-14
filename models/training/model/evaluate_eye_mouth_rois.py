"""Evaluate every retained held-out ROI once using the unchanged native P8 core.

Composite training examples are not independent observations. This report uses
each grouped eye pair or mouth image once and tunes thresholds on validation.
It is development evidence, not a physical-board or new-camera measurement.
"""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import argparse
import json
from pathlib import Path
import subprocess
import numpy as np
from app.eye_mouth_input import make_eye_mouth_input
from model.eye_mouth_pipeline import scan_sources, apply_mouth_review, sha, write_json, binary_metrics, validation_thresholds


def evaluate(candidate, dataset, review, write_thresholds=False):
    candidate=Path(candidate).resolve()
    manifest_path=candidate/'model_manifest.json'; manifest=json.loads(manifest_path.read_text())
    if not manifest['training']['independent_subnetwork_weight_masks']:
        raise ValueError('Single-ROI evaluation requires independent heads')
    pools,split=scan_sources(Path(dataset));apply_mouth_review(pools,split,review)
    reference_eye=pools['train']['eye'][0]; reference_mouth=pools['train']['mouth'][0]
    layout=manifest['runtime_preprocessing']['layout'];records=[];images=[]
    for partition in ('validation','test'):
        for task in ('eye','mouth'):
            for item in pools[partition][task]:
                eye=item if task=='eye' else reference_eye
                mouth=item if task=='mouth' else reference_mouth
                fallback=next(iter(eye['images'].values()))
                image=make_eye_mouth_input(eye['images'].get('left',fallback),eye['images'].get('right',fallback),
                                           next(iter(mouth['images'].values())),layout)
                images.append(image);records.append({'partition':partition,'task':task,'label':item['label'],
                                                     'files':item['files'],'id':item['id']})
    images=np.stack(images);input_path=candidate/'unique_rois_rgb.bin';logits_path=candidate/'unique_rois_logits_i32.bin'
    images.tofile(input_path)
    runner=candidate/'numeric_runner.exe';qcfg=next(candidate.glob('config_v*.qcfg'))
    subprocess.run([str(runner),str(qcfg),str(input_path),str(logits_path)],check=True,timeout=240)
    logits=np.fromfile(logits_path,dtype='<i4').reshape(-1,3)
    if len(logits)!=len(records) or np.any(logits[:,2]):raise ValueError('Numeric output size/reserved head mismatch')
    probabilities=1/(1+np.exp(-logits[:,:2].astype(np.float64)/32))
    results={};thresholds=[]
    for head,task in enumerate(('eye','mouth')):
        val=np.asarray([r['partition']=='validation' and r['task']==task for r in records])
        # The metric helper takes two heads. Duplicating this single head is only
        # an adapter for threshold calculation; counts below use one ROI each.
        truth=np.asarray([r['label'] for r in records])
        ys=np.stack((truth,truth),axis=1);ps=np.stack((probabilities[:,head],probabilities[:,head]),axis=1)
        threshold=validation_thresholds(ys[val],ps[val])[0];thresholds.append(threshold)
        results[task]={}
        for partition in ('validation','test'):
            mask=np.asarray([r['partition']==partition and r['task']==task for r in records])
            m=binary_metrics(ys[mask],ps[mask],[threshold,threshold])['eye_closed']
            results[task][partition]={**m,'n_unique_rois':int(mask.sum())}
    report={'scope':'Each retained held-out mouth image or grouped eye pair evaluated exactly once using native C P8.',
            'thresholds_selected_on':'validation ROIs only','thresholds':thresholds,'metrics':results,
            'mouth_coverage':split['mouth_review']['summary'],'mouth_review_sha256':sha(review),
            'qcfg_sha256':sha(qcfg),'physical_board':'NOT_RUN','generalization_certified':False,
            'caveats':['Labels are a frozen AI visual review, not independent human adjudication.',
                       'Directory subject IDs are disjoint, but real identities are unverified.',
                       'Test sources have previously been examined during development.'],
            'quality_gate':{'minimum_accuracy_and_macro_f1_per_head_on_both_splits':.8,
                            'status':'PASS' if all(m['accuracy']>.8 and m['macro_f1']>.8 for v in results.values() for m in v.values()) else 'FAIL'}}
    for i,r in enumerate(records):r.update(logits=logits[i].tolist(),probabilities=probabilities[i].tolist())
    write_json(candidate/'unique_roi_predictions.json',records)
    write_json(candidate/'unique_roi_evaluation.json',report)
    if write_thresholds:
        for head,threshold in zip(manifest['heads'],thresholds):head['threshold']=threshold
        manifest['training']['unique_roi_evaluation']='unique_roi_evaluation.json'
        manifest['training']['threshold_calibration']='native C P8, unique validation ROIs'
        write_json(manifest_path,manifest)
        previous=json.loads((candidate/'evaluation_report.json').read_text());previous['thresholds']=thresholds
        compositions=json.loads((candidate/'split_manifest.json').read_text())['composition_records']
        for part in ('validation','test'):
            ys=np.asarray([[r['eye_closed'],r['mouth_open']] for r in compositions[part]])
            ls=np.fromfile(candidate/(part+'_logits_i32.bin'),dtype='<i4').reshape(-1,3)
            ps=1/(1+np.exp(-ls[:,:2].astype(np.float64)/32))
            previous[part+'_int8']=binary_metrics(ys,ps,thresholds)
        # Historical float score used earlier thresholds; keep its scope explicit.
        previous['test_float_thresholds']=previous['test_float']['eye_closed']['threshold'],previous['test_float']['mouth_open']['threshold']
        previous['thresholds_selected_on']='native unique validation ROIs'
        previous['unique_roi_quality_gate']=report['quality_gate']
        for part,key in [('test','quality_gate'),('validation','validation_gate')]:
            previous[key]['status']='PASS' if min(previous[part+'_int8'][name]['macro_f1'] for name in ('eye_closed','mouth_open'))>=.75 else 'FAIL'
        previous['files']['model_manifest.json']=sha(manifest_path)
        write_json(candidate/'evaluation_report.json',previous)
    print(json.dumps(report,indent=2));return report


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate',required=True,type=Path)
    parser.add_argument('--dataset',default='D:/project/projet/project1.5v/trainer/dataset',type=Path)
    parser.add_argument('--review',required=True,type=Path)
    parser.add_argument('--write-thresholds',action='store_true')
    args=parser.parse_args();evaluate(args.candidate,args.dataset,args.review,args.write_thresholds)
