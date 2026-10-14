"""Development evaluation with explicit neutral-lip calibration frames excluded.

Choose model/margin on validation only. Six chronological neutral frames of
each held-out recording are calibration data, not test observations. This
requires a known closed-lip startup pose at deployment; it is not a claim of
accuracy with a global threshold or without user calibration.
"""

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
from pathlib import Path
import argparse,json,re
import numpy as np
from app.eye_mouth_decode import EyeMouthDecoder
from model.eye_mouth_pipeline import write_json,sha


def metric(y,z):
    tp=int(np.sum(y&z));tn=int(np.sum(~y&~z));fp=int(np.sum(~y&z));fn=int(np.sum(y&~z))
    return {'n':len(y),'tp':tp,'tn':tn,'fp':fp,'fn':fn,'accuracy':float(np.mean(y==z)),
            'macro_f1':(2*tp/max(1,2*tp+fp+fn)+2*tn/max(1,2*tn+fp+fn))/2,
            'open_precision':tp/max(1,tp+fp),'open_recall':tp/max(1,tp+fn)}


def prepare(candidate,samples=6):
    predictions=json.loads((candidate/'unique_roi_predictions.json').read_text())
    report=json.loads((candidate/'unique_roi_evaluation.json').read_text());groups={}
    for split in ('validation','test'):
        rows=[r for r in predictions if r['task']=='mouth' and r['partition']==split]
        def chronology(r):
            p=Path(next(iter(r['files'].values())))
            return re.search(r'\d{8}_\d{6}',p.parent.name).group(),p.name
        rows.sort(key=chronology)
        neutral=rows[:samples]
        # This asserts the explicitly labelled calibration pose; the rest of
        # the test labels are never used to choose a model/margin/baseline.
        if len(neutral)!=samples or any(r['label']!=0 for r in neutral):
            raise ValueError('Chronological startup frames do not establish the required neutral pose')
        groups[split]={'neutral':neutral,'evaluation':rows[samples:]}
    return groups,report


def evaluate(candidate,margin,samples=6):
    groups,unique=prepare(candidate,samples);results={};eye_threshold=unique['thresholds'][0]
    for split,data in groups.items():
        decoder=EyeMouthDecoder(eye_threshold,margin,samples)
        for r in data['neutral']:decoder.add_neutral_frame(r['logits'])
        rows=data['evaluation'];y=np.asarray([r['label']==1 for r in rows]);z=np.asarray([decoder.decode(r['logits'])['mouth']=='OPEN' for r in rows])
        results[split]={**metric(y,z),'baseline_logit':decoder.baseline,'threshold_logit':decoder.baseline+margin,
                        'calibration_frames_excluded':samples,'calibration_roi_ids':[r['id'] for r in data['neutral']]}
    return {'mouth':results,'eye':unique['metrics']['eye']}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidates',required=True,type=Path,nargs='+')
    parser.add_argument('--output',required=True,type=Path)
    args=parser.parse_args();candidates=[]
    for path in args.candidates:
        # Tune the margin using validation alone; do not evaluate test at each
        # trial. The selected margin is then applied once to test observations.
        groups,unique=prepare(path)
        neutral=groups['validation']['neutral'];rows=groups['validation']['evaluation']
        baseline=float(np.median([r['logits'][1] for r in neutral]))
        y=np.asarray([r['label']==1 for r in rows]);p=np.asarray([r['logits'][1] for r in rows])
        margin=max((metric(y,p>=baseline+d)['macro_f1'],-abs(d-32),d) for d in range(8,97))[2]
        metrics=evaluate(path,margin)
        candidates.append({'candidate':str(path.resolve()),'mouth_logit_margin':margin,'neutral_samples':6,
                           'metrics':metrics,'qcfg_sha256':sha(next(path.glob('config_v*.qcfg')))})
    selected=max(candidates,key=lambda c:c['metrics']['mouth']['validation']['macro_f1'])
    report={'scope':'Known-closed-lip calibration, six chronological frames excluded from scoring; native C P8 development evaluation.',
            'selection':'Margin and candidate selected by validation mouth macro-F1 only; test never used for ranking.',
            'startup_requirement':'Current person keeps lips closed for the first six valid FPGA results; reset on new person/crop/lighting/session.',
            'not_global_threshold_accuracy':True,'physical_board':'NOT_RUN','generalization_certified':False,
            'label_review':'Frozen AI visual review; not independently human-adjudicated.',
            'test_limit':'These recordings were previously inspected during development, and calibration explicitly uses their neutral startup frames.',
            'candidates':candidates,'selected':selected,
            'quality_gate':{'minimum_accuracy_and_macro_f1':.8,
                            'status':'PASS' if all(m['accuracy']>.8 and m['macro_f1']>.8 for head in selected['metrics'].values() for m in head.values()) else 'FAIL'}}
    write_json(args.output,report);print(json.dumps(report,indent=2))


if __name__=='__main__':main()
