"""Offline candidate evaluation only; does not alter FPGA/runtime/model defaults."""
from pathlib import Path
from collections import Counter
import csv
import hashlib
import json
import time
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parent
MODELS = ROOT / 'models/reference/pretrained_mouth_vsdlm'


def metrics(y, p, threshold):
    z = p >= threshold
    cm = [[int(np.sum((y == a) & (z == b))) for b in (0, 1)] for a in (0, 1)]
    tn, fp, fn, tp = np.asarray(cm).ravel()
    f1 = lambda a, b, c: float(2*a / max(1, 2*a+b+c))
    return {'n': len(y), 'confusion_closed_open': cm,
            'accuracy': float(np.mean(z == y)),
            'balanced_accuracy': float((tn/max(1,tn+fp) + tp/max(1,tp+fn))/2),
            'macro_f1': (f1(tn,fp,fn)+f1(tp,fp,fn))/2,
            'open_precision': float(tp/max(1,tp+fp)),
            'open_recall': float(tp/max(1,tp+fn))}


def main():
    cv2.setNumThreads(4)
    manifest = json.loads((ROOT/'models/candidates/eye_mouth_state_v4_mixed/split_manifest.json').read_text())
    records = [r for r in manifest['source_files'] if r['task'] == 'mouth']
    rows = []
    for r in records:
        assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest() == r['file_sha256']
        r['pixels'] = cv2.imread(r['path'])
        assert r['pixels'] is not None
    report = {'date': '2026-10-13', 'purpose': 'offline external pretrained candidate evaluation',
              'activated': False, 'fpga_compatible_without_kernel_change': False,
              'backend': 'OpenCV DNN CPU', 'opencv_version': cv2.__version__,
              'dataset_source': manifest['source_root'],
              'label_scope': 'Only original CLOSED and NORMAL_OPEN directory labels; labels not independently corrected.',
              'caveats': ['Directory labels include some visibly contradictory frames.',
                          'Nominal subject folders are not a verified subject identity study.',
                          'Test folder 006 has already been inspected in previous development; this is exploratory evidence.',
                          'No camera or physical FPGA evidence is produced.'],
              'partition_counts': dict(Counter(r['partition'] for r in records)),
              'selection': 'model/crop/threshold ranked on validation macro-F1 only; test excluded from ranking',
              'candidates': []}
    for model in sorted(MODELS.glob('*.onnx')):
        net = cv2.dnn.readNetFromONNX(str(model))
        layers = [net.getLayer(n) for n in net.getLayerNames()]
        graph = {'layer_types': dict(Counter(l.type for l in layers)),
                 'conv_weight_shapes': [list(l.blobs[0].shape) for l in layers if l.type == 'Convolution' and l.blobs],
                 'file_bytes': model.stat().st_size,
                 'sha256': hashlib.sha256(model.read_bytes()).hexdigest()}
        for crop, xf, yf in [('full',1.,1.),('center_90x85',.9,.85),('center_80x70',.8,.7)]:
            inputs = []
            for r in records:
                im = r['pixels']; h,w=im.shape[:2]
                mh,mw=int(h*(1-yf)/2),int(w*(1-xf)/2)
                im=im[mh:h-mh,mw:w-mw]
                im=cv2.cvtColor(cv2.resize(im,(48,30),interpolation=cv2.INTER_LINEAR),cv2.COLOR_BGR2RGB)
                inputs.append(im.astype(np.float32).transpose(2,0,1)/255.)
            inputs=np.asarray(inputs)
            t=time.perf_counter(); outputs=[]
            for i in range(0,len(inputs),32):
                net.setInput(inputs[i:i+32]); outputs.extend(net.forward().reshape(-1).tolist())
            elapsed=time.perf_counter()-t
            assert len(outputs)==len(records)
            probs=np.asarray(outputs); assert np.isfinite(probs).all() and np.all((probs>=0)&(probs<=1))
            val=np.asarray([r['partition']=='validation' for r in records]); y=np.asarray([r['label']=='NORMAL_OPEN' for r in records],np.int32)
            choices=[(metrics(y[val],probs[val],v)['macro_f1'],-abs(v-.5),v) for v in np.linspace(.01,.99,99)]
            threshold=float(max(choices)[2])
            c={'model':model.name,'crop':crop,'threshold_selected_on_validation':threshold,'graph':graph,
               'input':'RGB float32 NCHW Nx3x30x48, divide 255; no CLAHE',
               'elapsed_seconds_all_rois':elapsed,'splits':{}}
            for split in ['train','validation','test']:
                mask=np.asarray([r['partition']==split for r in records])
                c['splits'][split]={'default_0_5':metrics(y[mask],probs[mask],.5),'tuned':metrics(y[mask],probs[mask],threshold)}
            report['candidates'].append(c)
            for r,p in zip(records,probs):
                rows.append({'model':model.name,'crop':crop,'path':r['path'],'file_sha256':r['file_sha256'],
                             'partition':r['partition'],'label':r['label'],'prob_open':float(p)})
            print(model.name,crop,'threshold',round(threshold,3),'val',c['splits']['validation']['tuned'],'test',c['splits']['test']['tuned'],flush=True)
    best=max(report['candidates'],key=lambda c:c['splits']['validation']['tuned']['macro_f1'])
    report['selected_by_validation']={k:best[k] for k in ['model','crop','threshold_selected_on_validation','splits']}
    (OUT/'evaluation_vsdlm.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    with (OUT/'predictions_vsdlm.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)


if __name__ == '__main__':
    main()
