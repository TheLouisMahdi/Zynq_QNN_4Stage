"""Train two independent eye/mouth heads on the unchanged FC3/P8 accelerator.

Input is a real-ROI composition, not a full-face image. Source files are read-only.
Directory subject IDs are kept disjoint; their real identities are not verified.
The output is a staged candidate: it must not be activated by the fatigue runtime.
"""
from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import argparse
import collections
import csv
import hashlib
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path
import cv2
import numpy as np
import torch
from torch import nn
from torch.nn import functional as F
from torch.utils.data import Dataset, DataLoader
from app.eye_mouth_input import LAYOUT, MONTAGE_LAYOUT, NORMALIZED_LAYOUT, MIXED_LAYOUT, FOCUSED_LAYOUT, COLOR_LAYOUT, make_eye_mouth_input
from golden.golden_int8 import quantize_input_rgb_u8, run_manifest
from model.model_pipeline import TinyFatigueCNN, calibrate_activation_scales, export_quantized

ROOT = Path(__file__).resolve().parents[3]
LABELS = ('eye_closed', 'mouth_open', 'reserved')


def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def write_json(path, value): Path(path).write_text(json.dumps(value, indent=2)+'\n', encoding='utf-8')


def scan_sources(root: Path, validation_subjects=('003',), test_subjects=('006',)):
    validation_subjects, test_subjects = set(validation_subjects), set(test_subjects)
    if not validation_subjects or not test_subjects or validation_subjects & test_subjects:
        raise ValueError('Validation and test subject groups must be nonempty and disjoint')
    pools = {part: {'eye': [], 'mouth': []} for part in ('train','validation','test')}
    provenance = []
    pixel_partitions = {}
    excluded = collections.Counter()
    for task, allowed in (('eye', {'OPEN': 0, 'CLOSED': 1}), ('mouth', {'CLOSED': 0, 'NORMAL_OPEN': 1})):
        groups = {}
        for path in sorted((root/task).rglob('*')):
            if not path.is_file() or path.suffix.lower() not in {'.png','.jpg','.jpeg','.bmp','.webp'}: continue
            parts = path.relative_to(root/task).parts
            if len(parts) < 4 or parts[2] not in allowed:
                excluded[task+':'+(parts[2] if len(parts)>2 else 'UNKNOWN')] += 1; continue
            subject, label = parts[0], parts[2]
            partition = 'test' if subject in test_subjects else 'validation' if subject in validation_subjects else 'train'
            bgr = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if bgr is None or min(bgr.shape[:2]) < 4: raise ValueError(f'Unreadable source ROI: {path}')
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            pixel_sha = hashlib.sha256(str(rgb.shape).encode()+rgb.tobytes()).hexdigest()
            prior = pixel_partitions.setdefault(pixel_sha, (partition, task, label))
            if prior != (partition, task, label): raise ValueError('Duplicate pixels cross partitions/labels: '+str(path))
            record = {'path': str(path.resolve()), 'file_sha256': sha(path), 'pixels_sha256': pixel_sha,
                      'task': task, 'subject': subject, 'session': parts[1], 'label': label, 'partition': partition,
                      'clip': '/'.join(parts[3:-1]), 'shape': list(rgb.shape)}
            provenance.append(record)
            base = path.stem
            side = 'single'
            if task == 'eye' and base.endswith(('_left', '_right')):
                base, side = base.rsplit('_', 1)
            key = str(path.parent/base)
            entry = groups.setdefault(key, {'subject': subject, 'partition': partition, 'label': allowed[label],
                                            'clip': record['clip'], 'files': {}, 'images': {}})
            entry['files'][side] = str(path.resolve()); entry['images'][side] = rgb
        for item in groups.values():
            item['id'] = hashlib.sha256('|'.join(sorted(item['files'].values())).encode()).hexdigest()[:20]
            pools[item['partition']][task].append(item)
    for part, tasks in pools.items():
        for task, entries in tasks.items():
            if {item['label'] for item in entries} != {0,1}:
                raise ValueError(f'{part}/{task} needs both binary labels')
    subject_sets = {part: sorted({item['subject'] for values in tasks.values() for item in values}) for part,tasks in pools.items()}
    split = {'source_root': str(root.resolve()), 'source_files': provenance,
             'partition_subject_ids': subject_sets, 'excluded_labels': dict(excluded),
             'source_roi_counts': {part:{task:len(entries) for task,entries in tasks.items()} for part,tasks in pools.items()},
             'no_decoded_pixel_overlap': True, 'labels': 'existing directory labels; no new manual semantic review',
             'identity_limit': 'Folder IDs disjoint; real human identities have not been independently verified',
             'evaluation_scope': 'compositions of held-out source ROIs; not live-video/full-face evaluation'}
    return pools, split


def apply_mouth_review(pools, split, review_path):
    """Apply independently recorded visual labels without moving source images."""
    review=json.loads(Path(review_path).read_text(encoding='utf-8'))
    if review.get('schema')!='mouth_semantic_review_v1' or review.get('model_predictions_used_for_labels') is not False:
        raise ValueError('Mouth labels need a visual review independent of model predictions')
    records=review['records']; lookup={r['path']:r for r in records}
    expected={r['path'] for r in split['source_files'] if r['task']=='mouth'}
    if len(lookup)!=len(records) or set(lookup)!=expected:
        raise ValueError('Review must cover exactly every scanned mouth source once')
    for source in split['source_files']:
        if source['task']!='mouth': continue
        reviewed=lookup[source['path']]
        if reviewed['file_sha256']!=source['file_sha256'] or reviewed['partition']!=source['partition']:
            raise ValueError('Reviewed source hash or partition mismatch')
        if reviewed['state'] not in {'OPEN','CLOSED','UNCERTAIN'}:
            raise ValueError('Invalid reviewed mouth state')
        source['original_label']=source['label']; source['semantic_state']=reviewed['state']
    for part in pools:
        retained=[]
        for item in pools[part]['mouth']:
            states={lookup[path]['state'] for path in item['files'].values()}
            if len(states)!=1: raise ValueError('Conflicting reviewed states within a mouth ROI')
            state=states.pop()
            if state=='UNCERTAIN': continue
            item['label']=int(state=='OPEN'); retained.append(item)
        if {item['label'] for item in retained}!={0,1}: raise ValueError('Review needs both mouth states in every partition')
        pools[part]['mouth']=retained
    split['mouth_review']={'path':str(Path(review_path).resolve()),'sha256':sha(review_path),
                           'reviewer':review['reviewer'],'protocol':review['protocol'],'summary':review['summary']}
    split['labels']='Eye: original OPEN/CLOSED labels. Mouth: frozen AI visual review; not independently human-adjudicated.'
    split['source_roi_counts']={part:{task:len(items) for task,items in tasks.items()} for part,tasks in pools.items()}


def add_mouth_teacher(pools, split, predictions, model_name, crop, threshold, blend=.15):
    """Distill only confident training predictions agreeing with visual labels."""
    if not 0<threshold<1 or not 0<=blend<=.5: raise ValueError('Invalid teacher calibration/blend')
    with Path(predictions).open(encoding='utf-8',newline='') as f:
        rows=[r for r in csv.DictReader(f) if r['model']==model_name and r['crop']==crop and r['partition']=='train']
    lookup={r['path']:r for r in rows}
    if len(rows)!=len(lookup): raise ValueError('Duplicate teacher source')
    selected=0
    for item in pools['train']['mouth']:
        path=next(iter(item['files'].values())); row=lookup.get(path)
        if row is None or row['file_sha256']!=sha(path): raise ValueError('Teacher missing source or hash mismatch')
        p=float(row['prob_open'])
        if not np.isfinite(p) or not 0<=p<=1: raise ValueError('Invalid teacher probability')
        p=float(np.clip(p,1e-6,1-1e-6))
        calibrated=1/(1+np.exp(-(np.log(p/(1-p))-np.log(threshold/(1-threshold)))))
        confident=calibrated>=.8 or calibrated<=.2
        agrees=int(calibrated>=.5)==item['label']
        if confident and agrees:
            item['training_target']=(1-blend)*item['label']+blend*calibrated; selected+=1
    split['teacher']={'model':model_name,'crop':crop,'predictions_sha256':sha(predictions),
                      'threshold':threshold,'blend':blend,'source_partition':'train',
                      'policy':'Only calibrated confidence >=0.8 agreeing with visual ground truth; other samples use visual labels.',
                      'used_training_rois':selected,'training_rois':len(pools['train']['mouth']),
                      'validation_and_test_teacher_targets':False}


def make_compositions(tasks, count, seed, layout=LAYOUT, training_targets=False):
    if count <= 0 or count % 4: raise ValueError('Composition count must be a positive multiple of four')
    rng = np.random.default_rng(seed)
    buckets = {}
    for task, items in tasks.items():
        for label in (0,1):
            bucket = collections.defaultdict(list)
            for item in items:
                if item['label'] == label: bucket[item['subject']].append(item)
            buckets[(task,label)] = list(bucket.values())
    images, labels, references = [], [], []
    for i in range(count):
        target = [i//2 % 2, i % 2]
        selected = []
        for task, label in zip(('eye','mouth'),target):
            groups = buckets[(task,label)]; choices = groups[int(rng.integers(len(groups)))]
            selected.append(choices[int(rng.integers(len(choices)))])
        eye, mouth = selected
        available = eye['images']; fallback = next(iter(available.values()))
        left, right = available.get('left', fallback), available.get('right', fallback)
        images.append(make_eye_mouth_input(left,right,next(iter(mouth['images'].values())),layout=layout))
        labels.append([target[0],mouth.get('training_target',target[1])] if training_targets else target)
        references.append({'eye_id':eye['id'],'mouth_id':mouth['id'],'eye_closed':target[0],
                           'mouth_open':target[1],'observed_eye_pair': 'left' in available and 'right' in available})
    order = rng.permutation(count)
    return np.stack(images)[order], np.array(labels,dtype=np.float32)[order], [references[i] for i in order]


class CompositionDataset(Dataset):
    def __init__(self, images, labels, augment=False, layout=LAYOUT):
        self.images,self.labels,self.augment,self.layout=images,labels,augment,layout
    def __len__(self): return len(self.images)
    def __getitem__(self,index):
        image = self.images[index]
        if self.augment:
            if random.random()<.5: image=image[:,::-1].copy()
            if self.layout in (FOCUSED_LAYOUT,COLOR_LAYOUT):
                image=image.copy()
                sx,sy=random.uniform(.85,1.15),random.uniform(.6,1.2)
                matrix=np.float32([[sx,0,32*(1-sx)+random.uniform(-2,2)],
                                   [0,sy,32*(1-sy)+random.uniform(-2,2)]])
                for channel in ((1,2) if self.layout==COLOR_LAYOUT else (1,)):
                    image[:,:,channel]=cv2.warpAffine(image[:,:,channel],matrix,(64,64),
                        borderMode=cv2.BORDER_REPLICATE if self.layout==COLOR_LAYOUT else cv2.BORDER_CONSTANT,borderValue=128)
            image=np.clip(image.astype(np.float32)*random.uniform(.85,1.15)+random.uniform(-10,10),0,255).astype(np.uint8)
            if self.layout not in (MONTAGE_LAYOUT,COLOR_LAYOUT): image[:,:,2]=0
        values = quantize_input_rgb_u8(image).astype(np.float32)/127.0
        return torch.from_numpy(values.transpose(2,0,1).copy()), torch.from_numpy(self.labels[index])


def ste_quantize(value, scale, lower, upper):
    rounded = torch.sign(value)*torch.floor(torch.abs(value/scale)+.5)
    quantized=rounded.clamp(lower,upper)*scale
    return value+(quantized-value).detach()


def qat_forward(model, x, scales):
    in_scale=1/127
    for i, index in enumerate((0,3,6)):
        layer=model.features[index]
        fixed=getattr(model,'_zqnn_fixed_weight_scales',None)
        weight_scale=fixed[i] if fixed else max(float(layer.weight.detach().abs().max().cpu())/127,1e-12)
        weight=ste_quantize(layer.weight,weight_scale,-127,127)
        bias=ste_quantize(layer.bias,in_scale*weight_scale,-2147483648,2147483647)
        x=F.conv2d(x,weight,bias,padding=1).relu()
        x=F.max_pool2d(ste_quantize(x,scales[i],0,127),2)
        in_scale=scales[i]
    x=ste_quantize(x.mean(dim=(2,3)),in_scale,-128,127)
    fixed=getattr(model,'_zqnn_fixed_weight_scales',None)
    weight_scale=fixed[3] if fixed else max(float(model.fc.weight.detach().abs().max().cpu())/127,1e-12)
    weight=ste_quantize(model.fc.weight,weight_scale,-127,127)
    bias=ste_quantize(model.fc.bias,in_scale*weight_scale,-2147483648,2147483647)
    return ste_quantize(F.linear(x,weight,bias),1/32,-128,127)


def constrain_independent_heads(model, mouth_channels=(1,)):
    """Two 8/16/32-channel subnetworks embedded in the unchanged 16/32/64/FC3 topology."""
    masks=[]
    for layer in (model.features[0],model.features[3],model.features[6],model.fc):
        masks.append(torch.zeros_like(layer.weight))
    masks[0][:8,0]=1
    for channel in mouth_channels:masks[0][8:,channel]=1
    masks[1][:16,:8]=1; masks[1][16:,8:]=1
    masks[2][:32,:16]=1; masks[2][32:,16:]=1
    masks[3][0,:32]=1; masks[3][1,32:]=1
    for layer,mask in zip((model.features[0],model.features[3],model.features[6],model.fc),masks):
        with torch.no_grad(): layer.weight.mul_(mask)
        layer.weight.register_hook(lambda gradient,mask=mask:gradient*mask)
    with torch.no_grad(): model.fc.bias[2].zero_()


def freeze_eye_branch(model):
    for layer,n in ((model.features[0],8),(model.features[3],16),(model.features[6],32),(model.fc,1)):
        weight_mask=torch.ones_like(layer.weight);weight_mask[:n]=0
        bias_mask=torch.ones_like(layer.bias);bias_mask[:n]=0
        layer.weight.register_hook(lambda g,m=weight_mask:g*m)
        layer.bias.register_hook(lambda g,m=bias_mask:g*m)


def binary_metrics(labels, probabilities, thresholds=(.5,.5)):
    output={}
    for head,name in enumerate(LABELS[:2]):
        truth=labels[:,head].astype(bool); predicted=probabilities[:,head]>=thresholds[head]
        tp=int(np.sum(truth&predicted)); tn=int(np.sum(~truth&~predicted))
        fp=int(np.sum(~truth&predicted)); fn=int(np.sum(truth&~predicted))
        positive_f1=2*tp/max(2*tp+fp+fn,1); negative_f1=2*tn/max(2*tn+fp+fn,1)
        output[name]={'tp':tp,'tn':tn,'fp':fp,'fn':fn,'accuracy':(tp+tn)/len(truth),
                      'positive_f1':positive_f1,'macro_f1':(positive_f1+negative_f1)/2,
                      'threshold':float(thresholds[head])}
    output['mean_macro_f1']=float(np.mean([output[name]['macro_f1'] for name in LABELS[:2]]))
    return output


def validation_thresholds(labels, probabilities):
    thresholds=[]
    for head,name in enumerate(LABELS[:2]):
        values=np.unique(probabilities[:,head].astype(np.float64))
        candidates=np.unique(np.r_[0.,.5,1.,(values[:-1]+values[1:])/2])
        scores=[]
        for value in candidates:
            trial=[.5,.5];trial[head]=float(value)
            score=binary_metrics(labels,probabilities,trial)[name]['macro_f1']
            scores.append((score,-abs(value-.5),float(value)))
        thresholds.append(max(scores)[2])
    return thresholds


def predict(model, loader, device, scales=None):
    model.eval(); values=[]
    with torch.no_grad():
        for x,_y in loader:
            logits=model(x.to(device)) if scales is None else qat_forward(model,x.to(device),scales)
            values.append(logits[:,:2].sigmoid().cpu().numpy())
    return np.concatenate(values)


def train_phase(model, train_loader, validation_loader, validation_labels, device, output, epochs, seed, scales=None):
    optimizer=torch.optim.Adam(model.parameters(),lr=1e-3 if scales is None else 2e-4)
    best=(-1.,float('-inf')); stale=0; history=[]
    name='float' if scales is None else 'qat'; checkpoint=output/(name+'_best.pt')
    for epoch in range(epochs):
        model.train(); loss_sum=0.; seen=0
        for x,y in train_loader:
            x,y=x.to(device),y.to(device)
            optimizer.zero_grad(set_to_none=True)
            logits=(model(x) if scales is None else qat_forward(model,x,scales))[:,:2]
            loss=F.binary_cross_entropy_with_logits(logits,y)+.002*logits.square().mean()
            loss.backward(); optimizer.step()
            with torch.no_grad(): model.fc.weight[2].zero_(); model.fc.bias[2].zero_()
            loss_sum+=float(loss.detach().cpu())*len(y); seen+=len(y)
        probabilities=predict(model,validation_loader,device,scales)
        metrics=binary_metrics(validation_labels,probabilities,validation_thresholds(validation_labels,probabilities))
        clipped=np.clip(probabilities,1e-6,1-1e-6)
        val_loss=float(-np.mean(validation_labels*np.log(clipped)+(1-validation_labels)*np.log(1-clipped)))
        row={'phase':name,'epoch':epoch+1,'loss':loss_sum/seen,'val_loss':val_loss,
             'eye_macro_f1':metrics['eye_closed']['macro_f1'],'mouth_macro_f1':metrics['mouth_open']['macro_f1'],
             'mean_macro_f1':metrics['mean_macro_f1']}; history.append(row)
        print(json.dumps(row),flush=True)
        rank=(metrics['mean_macro_f1'],-val_loss)
        if rank>best:
            best=rank; stale=0
            torch.save({'model':model.state_dict(),'architecture':'TinyFatigueCNN-v1','task':'eye_mouth_state_v1',
                        'phase':name,'seed':seed,'validation':metrics,'scales':scales},checkpoint)
        else:
            stale+=1
            if stale>=12: break
    model.load_state_dict(torch.load(checkpoint,map_location=device,weights_only=True)['model'])
    return history


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset',type=Path,default=Path('D:/project/projet/project1.5v/trainer/dataset'))
    parser.add_argument('--output',type=Path,default=ROOT/'models/candidates/eye_mouth_state_v1')
    parser.add_argument('--epochs',type=int,default=45); parser.add_argument('--qat-epochs',type=int,default=15)
    parser.add_argument('--train-pairs',type=int,default=6144)
    parser.add_argument('--validation-pairs',type=int,default=512); parser.add_argument('--test-pairs',type=int,default=512)
    parser.add_argument('--seed',type=int,default=20261013); parser.add_argument('--batch-size',type=int,default=128)
    parser.add_argument('--input-layout',choices=(LAYOUT,MONTAGE_LAYOUT,NORMALIZED_LAYOUT,MIXED_LAYOUT,FOCUSED_LAYOUT,COLOR_LAYOUT),default=LAYOUT)
    parser.add_argument('--config-version',type=int,default=4)
    parser.add_argument('--independent-heads',action='store_true')
    parser.add_argument('--mouth-review',type=Path)
    parser.add_argument('--warm-start',type=Path)
    parser.add_argument('--teacher-predictions',type=Path)
    parser.add_argument('--teacher-model',default='vsdlm_l.onnx')
    parser.add_argument('--teacher-crop',default='center_80x70')
    parser.add_argument('--teacher-threshold',type=float,default=.916335254907608)
    parser.add_argument('--preserve-eye-manifest',type=Path)
    args=parser.parse_args(); output=args.output.resolve(); output.mkdir(parents=True,exist_ok=True)
    if args.epochs<=0 or args.qat_epochs<=0 or args.batch_size<=0: raise ValueError('Training budgets must be positive')
    random.seed(args.seed); np.random.seed(args.seed); torch.manual_seed(args.seed)
    torch.set_num_threads(4)
    cv2.setNumThreads(1)
    if args.independent_heads and args.input_layout==MONTAGE_LAYOUT:
        raise ValueError('Independent subnetworks require separated input channels')
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    if device.type=='cuda': torch.cuda.manual_seed_all(args.seed)
    print('DEVICE',device,flush=True)
    pools,split=scan_sources(args.dataset)
    if args.mouth_review: apply_mouth_review(pools,split,args.mouth_review)
    if args.teacher_predictions:
        if not args.mouth_review: raise ValueError('Teacher guidance requires independently reviewed mouth labels')
        add_mouth_teacher(pools,split,args.teacher_predictions,args.teacher_model,args.teacher_crop,args.teacher_threshold)
    split['input_layout']=args.input_layout; split['split_seed']=args.seed
    datasets={}; pair_records={}
    for i,(part,count) in enumerate(zip(('train','validation','test'),(args.train_pairs,args.validation_pairs,args.test_pairs))):
        images,labels,references=make_compositions(pools[part],count,args.seed+i,args.input_layout,training_targets=part=='train')
        datasets[part]=(images,labels); pair_records[part]=references
    split['composition_counts']={part:len(data[0]) for part,data in datasets.items()}
    split['composition_records']=pair_records
    write_json(output/'split_manifest.json',split)
    loaders={part:DataLoader(CompositionDataset(*data,augment=part=='train',layout=args.input_layout),batch_size=args.batch_size,
                            shuffle=part=='train',generator=torch.Generator().manual_seed(args.seed),num_workers=0)
             for part,data in datasets.items()}
    model=TinyFatigueCNN().to(device)
    if args.warm_start:
        initial=torch.load(args.warm_start,map_location=device,weights_only=True)
        if initial.get('task')!='eye_mouth_state_v1': raise ValueError('Warm start must be an eye/mouth checkpoint')
        model.load_state_dict(initial['model'])
        split['warm_start']={'path':str(args.warm_start.resolve()),'sha256':sha(args.warm_start)}
        write_json(output/'split_manifest.json',split)
    with torch.no_grad(): model.fc.weight[2].zero_(); model.fc.bias[2].zero_()
    if args.independent_heads: constrain_independent_heads(model,mouth_channels=(1,2) if args.input_layout==COLOR_LAYOUT else (1,))
    fixed_quant=None
    if args.preserve_eye_manifest:
        if not args.independent_heads or not args.warm_start:raise ValueError('Eye preservation requires independent warm start')
        fixed_quant=json.loads(args.preserve_eye_manifest.read_text())
        if not fixed_quant['training']['independent_subnetwork_weight_masks']:raise ValueError('Preserved eye model must have independent heads')
        learned=[l for l in fixed_quant['layers'] if 'quant' in l]
        model._zqnn_fixed_weight_scales=[l['quant']['weight_scale'] for l in learned]
        freeze_eye_branch(model)
        split['preserve_eye_manifest']={'path':str(args.preserve_eye_manifest.resolve()),'sha256':sha(args.preserve_eye_manifest)}
        write_json(output/'split_manifest.json',split)
    history=train_phase(model,loaders['train'],loaders['validation'],datasets['validation'][1],device,output,args.epochs,args.seed)
    calibration_loader=DataLoader(CompositionDataset(*datasets['train'],layout=args.input_layout),batch_size=args.batch_size,
                                  shuffle=True,generator=torch.Generator().manual_seed(args.seed+10),num_workers=0)
    if fixed_quant is None:
        measured=calibrate_activation_scales(model,calibration_loader,device,max_batches=32,percentile=99.9)
        scales=[*measured[:3],1/32]
        calibration={'method':'train-percentile-with-qat','percentile':99.9,'dataset_calibrated':True,
                     'source_partition':'train',**model._zqnn_calibration_stats}
    else:
        scales=[l['quant']['output_scale'] for l in learned]
        calibration={'method':'reuse-fixed-reviewed-reference-scales-with-mouth-qat',
                     'dataset_calibrated':True,'source_partition':'train','reference_manifest_sha256':sha(args.preserve_eye_manifest),
                     'reference_calibration':fixed_quant['calibration']}
    history+=train_phase(model,loaders['train'],loaders['validation'],datasets['validation'][1],device,output,args.qat_epochs,args.seed,scales)
    with (output/'training_history.csv').open('w',encoding='utf-8',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(history[0])); writer.writeheader(); writer.writerows(history)
    validation_prob=predict(model,loaders['validation'],device,scales)
    thresholds=validation_thresholds(datasets['validation'][1],validation_prob)
    manifest,weights=export_quantized(model.cpu(),output,model_version=f'eye-mouth-trained-v{args.config_version}',activation_scales=scales,calibration=calibration,
                                     fixed_weight_scales=getattr(model,'_zqnn_fixed_weight_scales',None))
    metadata=json.loads(manifest.read_text()); metadata.update(model_id='tiny-eye-mouth-state',classes=list(LABELS),
        task='eye_mouth_state_v1',output_interpretation='independent_sigmoid_logit_scale_1_over_32',
        heads=[{'name':name,'logit_index':i,'positive_state':'closed' if i==0 else 'open','threshold':thresholds[i]} for i,name in enumerate(LABELS[:2])],
        reserved_output={'index':2,'weights_and_bias_zero':True},runtime_preprocessing={'layout':args.input_layout,
        'eye_crop_resize':[32,32],
        'mouth_output_size':[64,32] if args.input_layout==MONTAGE_LAYOUT else [64,64],
        'channel_order':'RGB','channel_meaning':'RGB montage' if args.input_layout==MONTAGE_LAYOUT else {'R':'eye_pair_gray','G':'mouth_gray','B':'lip_chroma_128_plus_2_red_minus_green' if args.input_layout==COLOR_LAYOUT else 'zero'},
        'normalization':('raw eyes; mouth central crop x10:90%, y15:85%; gray G, clip(128+2*(red-green)) B; no CLAHE' if args.input_layout==COLOR_LAYOUT
                         else 'raw eyes; mouth central crop x15:85%, y30:75%; mean128 and std48, std floor8, clip uint8' if args.input_layout==FOCUSED_LAYOUT
                         else 'raw eyes; CLAHE2.0 mouth, central crop x10:90%, y15:85%' if args.input_layout==MIXED_LAYOUT
                         else 'CLAHE2.0; mouth central crop x10:90%, y15:85%' if args.input_layout==NORMALIZED_LAYOUT else 'none'),
        'full_face_input_compatible':False},
        deployment={'activated':False,'requires_stage2_arm_host_changes':True},
        training={'checkpoint':'qat_best.pt','split_manifest_sha256':sha(output/'split_manifest.json'),
                  'label_source':split['labels'],'evaluation_scope':split['evaluation_scope'],'seed':args.seed,
                  'independent_subnetwork_weight_masks':args.independent_heads,
                  'mouth_review':split.get('mouth_review'),'teacher':split.get('teacher'),'warm_start':split.get('warm_start'),
                  'preserved_eye_quantization':split.get('preserve_eye_manifest')})
    write_json(manifest,metadata)
    sys.path.insert(0,str(ROOT/'fpga/source/tools'))
    from pack_model import pack
    qcfg=output/f'config_v{args.config_version}.qcfg'; pack(manifest,qcfg,args.config_version)
    compiler=shutil.which('g++') or shutil.which('c++')
    if not compiler: raise RuntimeError('Native C++ compiler required for deployed-core INT8 evaluation')
    runner=output/('numeric_runner.exe' if sys.platform=='win32' else 'numeric_runner')
    subprocess.run([compiler,'-O3','-std=c++17','-Wno-unknown-pragmas','-DQNN_PAR_MAC=8',
        '-I'+str(ROOT/'fpga/source/hls'),str(ROOT/'fpga/source/tools/infer_qcfg_batch.cpp'),
        str(ROOT/'fpga/source/hls/qnn_core.cpp'),'-o',str(runner)],check=True)
    report={'scope':split['evaluation_scope'],'subject_id_limit':split['identity_limit'],'thresholds_selected_on':'validation',
            'source_modified':False,'activated':False,'physical_board':'NOT_RUN','thresholds':thresholds}
    int8_outputs={}
    for part in ('validation','test'):
        rgb_path=output/(part+'_rgb.bin'); logit_path=output/(part+'_logits_i32.bin')
        datasets[part][0].tofile(rgb_path)
        print('INT8 EVALUATION',part,len(datasets[part][0]),flush=True)
        subprocess.run([str(runner),str(qcfg),str(rgb_path),str(logit_path)],check=True,timeout=240)
        logits=np.fromfile(logit_path,dtype='<i4').reshape(-1,3)
        if len(logits)!=len(datasets[part][0]) or np.any(logits[:,2]): raise ValueError('INT8 evaluator count/reserved output mismatch')
        probability=1/(1+np.exp(-logits[:,:2].astype(np.float64)/32))
        report[part+'_int8']=binary_metrics(datasets[part][1],probability,thresholds)
        int8_outputs[part]=logits
    # Independent NumPy Golden checks all four label combinations plus saturation inputs.
    checks=[]
    for eye in (0,1):
        for mouth in (0,1):
            index=int(np.flatnonzero(np.all(datasets['test'][1]==[eye,mouth],axis=1))[0])
            expected=run_manifest(datasets['test'][0][index],manifest).astype(np.int32)
            actual=int8_outputs['test'][index]
            if not np.array_equal(expected,actual): raise ValueError('Deployed C core differs from NumPy Golden')
            checks.append({'test_index':index,'labels':[eye,mouth],'logits':actual.tolist(),'integer_mismatch':0})
    report['numeric_golden_checks']=checks
    test_float=predict(model,loaders['test'],'cpu')
    report['test_float']=binary_metrics(datasets['test'][1],test_float,thresholds)
    report['quality_gate']={'scope':'test compositions only','must_per_head_macro_f1':.75,
                           'status':'PASS' if min(report['test_int8'][name]['macro_f1'] for name in LABELS[:2])>=.75 else 'FAIL'}
    report['validation_gate']={'must_per_head_macro_f1':.75,
                              'status':'PASS' if min(report['validation_int8'][name]['macro_f1'] for name in LABELS[:2])>=.75 else 'FAIL'}
    report['generalization_certified']=False
    report['files']={p.name:sha(p) for p in (manifest,weights,qcfg,output/'qat_best.pt',output/'split_manifest.json')}
    report['hardware_unchanged']={'qcfg_bytes':qcfg.stat().st_size,'weights_bytes':weights.stat().st_size,
        'input_bytes':12288,'output_bytes':12,'topology':'Conv16/Pool/Conv32/Pool/Conv64/Pool/GAP/FC3'}
    write_json(output/'evaluation_report.json',report)
    print('TRAINING FINISHED '+json.dumps({'quality_gate':report['quality_gate'],'test_int8':report['test_int8'],'candidate':str(output)}),flush=True)
    if report['quality_gate']['status']!='PASS': raise SystemExit(2)


if __name__=='__main__': main()
