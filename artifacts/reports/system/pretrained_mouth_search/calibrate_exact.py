"""Validation-only threshold sweep over score boundaries, using cached inference."""
from evaluate_vsdlm import OUT, metrics
import csv, json
import numpy as np

def main():
    results=[]
    for family in ['vsdlm','hippoyd']:
        old=json.loads((OUT/f'evaluation_{family}.json').read_text())
        groups={}
        for r in csv.DictReader((OUT/f'predictions_{family}.csv').open(encoding='utf-8')):
            groups.setdefault((r['model'],r['crop']),[]).append(r)
        for (model,crop),rows in groups.items():
            p=np.asarray([float(r['prob_open']) for r in rows]);y=np.asarray([r['label']=='NORMAL_OPEN' for r in rows],np.int32)
            v=np.asarray([r['partition']=='validation' for r in rows]);u=np.unique(p[v])
            ts=np.unique(np.concatenate(([0.,.5,1.],(u[:-1]+u[1:])/2)))
            scores=[(metrics(y[v],p[v],float(t))['macro_f1'],-abs(t-.5),float(t)) for t in ts]
            threshold=max(scores)[2]
            source=next(c for c in old['candidates'] if c['model']==model and c['crop']==crop)
            c={k:source[k] for k in ['model','crop','graph','input']}
            c.update({'family':family,'threshold_selected_on_validation':threshold,'threshold_candidates':len(ts),
                      'max_validation_accuracy_over_thresholds':max(metrics(y[v],p[v],float(t))['accuracy'] for t in ts), 'splits':{}})
            for split in ['train','validation','test']:
                m=np.asarray([r['partition']==split for r in rows])
                c['splits'][split]=metrics(y[m],p[m],threshold)
            results.append(c)
            print(family,model,crop,threshold,'val',c['splits']['validation']['accuracy'],'test',c['splits']['test']['accuracy'],flush=True)
    best=max(results,key=lambda c:(c['splits']['validation']['macro_f1'],-c['graph']['file_bytes']))
    report={'date':'2026-10-13','selection':'Validation macro-F1 only; ties prefer smaller model. Test never used for ranking.',
            'calibration':'Thresholds in [0,1]: all midpoints of adjacent distinct validation probabilities, plus 0, 0.5, 1. Comparison >= threshold.',
            'scope':'769 original mouth ROIs; 568 train, 126 validation folder003, 75 development-test folder006; no paired/oversampled compositions.',
            'labels':'Original CLOSED/NORMAL_OPEN folder labels; some contradictory frames remain; no ground-truth corrections for these scores.',
            'caveats':old['caveats'],'backend':'OpenCV DNN CPU','candidates':results,'selected_by_validation':best,
            'meets_80_accuracy_validation_and_test':bool(best['splits']['validation']['accuracy']>.8 and best['splits']['test']['accuracy']>.8),
            'generalization_certified':False,'activated':False,'fpga_compatible_without_kernel_change':False}
    (OUT/'calibration_exact.json').write_text(json.dumps(report,indent=2),encoding='utf-8')

if __name__=='__main__':main()
