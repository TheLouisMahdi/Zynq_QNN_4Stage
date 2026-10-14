"""Offline external model comparison; no production or FPGA changes."""
from evaluate_vsdlm import ROOT, OUT, metrics
from pathlib import Path
from collections import Counter
import csv, hashlib, json, time
import cv2
import numpy as np

def main():
    cv2.setNumThreads(4)
    manifest=json.loads((ROOT/'models/candidates/eye_mouth_state_v4_mixed/split_manifest.json').read_text())
    records=[r for r in manifest['source_files'] if r['task']=='mouth']
    for r in records:
        assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['file_sha256']
        r['pixels']=cv2.imread(r['path']); assert r['pixels'] is not None
    vsdlm=json.loads((OUT/'evaluation_vsdlm.json').read_text())
    report={k:v for k,v in vsdlm.items() if k not in ['candidates','selected_by_validation']}
    report['candidates']=[]; rows=[]
    for model in sorted((ROOT/'models/reference/pretrained_mouth_hippoyd').rglob('*.onnx')):
        name=model.parent.name; net=cv2.dnn.readNetFromONNX(str(model))
        layers=[net.getLayer(n) for n in net.getLayerNames()]
        graph={'layer_types':dict(Counter(l.type for l in layers)),
               'conv_weight_shapes':[list(l.blobs[0].shape) for l in layers if l.type=='Convolution' and l.blobs],
               'fc_weight_shapes':[list(l.blobs[0].shape) for l in layers if l.type=='InnerProduct' and l.blobs],
               'file_bytes':model.stat().st_size,'sha256':hashlib.sha256(model.read_bytes()).hexdigest()}
        for crop,xf,yf in [('full',1.,1.),('center_90x85',.9,.85),('center_80x70',.8,.7)]:
            inputs=[]
            for r in records:
                im=r['pixels'];h,w=im.shape[:2];mh,mw=int(h*(1-yf)/2),int(w*(1-xf)/2)
                im=cv2.cvtColor(cv2.resize(im[mh:h-mh,mw:w-mw],(100,100)),cv2.COLOR_BGR2GRAY)
                inputs.append(im.astype(np.float32)[...,None]/255.)
            inputs=np.asarray(inputs);t=time.perf_counter();outputs=[]
            for i in range(0,len(inputs),32):
                net.setInput(inputs[i:i+32]);outputs.extend(net.forward().reshape(-1).tolist())
            probs=np.asarray(outputs);assert len(probs)==len(records) and np.isfinite(probs).all()
            assert np.all((probs>=0)&(probs<=1))
            val=np.asarray([r['partition']=='validation' for r in records]);y=np.asarray([r['label']=='NORMAL_OPEN' for r in records],np.int32)
            threshold=float(max((metrics(y[val],probs[val],v)['macro_f1'],-abs(v-.5),v) for v in np.linspace(.01,.99,99))[2])
            c={'model':name,'crop':crop,'threshold_selected_on_validation':threshold,'graph':graph,
               'input':'GRAY float32 NHWC Nx100x100x1, divide 255; no CLAHE','elapsed_seconds_all_rois':time.perf_counter()-t,'splits':{}}
            for split in ['train','validation','test']:
                mask=np.asarray([r['partition']==split for r in records])
                c['splits'][split]={'default_0_5':metrics(y[mask],probs[mask],.5),'tuned':metrics(y[mask],probs[mask],threshold)}
            report['candidates'].append(c)
            for r,p in zip(records,probs):
                rows.append({'model':name,'crop':crop,'path':r['path'],'file_sha256':r['file_sha256'],'partition':r['partition'],'label':r['label'],'prob_open':float(p)})
            print(name,crop,'threshold',round(threshold,3),'val',c['splits']['validation']['tuned'],'test',c['splits']['test']['tuned'],flush=True)
    best=max(report['candidates'],key=lambda c:c['splits']['validation']['tuned']['macro_f1'])
    report['selected_by_validation']={k:best[k] for k in ['model','crop','threshold_selected_on_validation','splits']}
    (OUT/'evaluation_hippoyd.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    with (OUT/'predictions_hippoyd.csv').open('w',newline='',encoding='utf-8') as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)

if __name__=='__main__':main()
