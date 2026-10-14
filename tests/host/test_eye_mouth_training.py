
from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]
import tempfile
import unittest
import csv
import hashlib
import json
from pathlib import Path
import cv2
import numpy as np
from app.eye_mouth_input import LAYOUT, MONTAGE_LAYOUT, MIXED_LAYOUT, FOCUSED_LAYOUT, COLOR_LAYOUT, make_eye_mouth_input
from model.eye_mouth_pipeline import scan_sources, make_compositions, binary_metrics, CompositionDataset, constrain_independent_heads, apply_mouth_review, add_mouth_teacher, validation_thresholds, freeze_eye_branch
from model.model_pipeline import TinyFatigueCNN, export_quantized
import torch


class EyeMouthTrainingTests(unittest.TestCase):
    def test_encoded_channels_keep_independent_eye_and_mouth_signals(self):
        left=np.zeros((32,32,3),dtype=np.uint8)
        right=np.full((32,32,3),255,dtype=np.uint8)
        mouth=np.zeros((96,96,3),dtype=np.uint8); mouth[:,:,2]=255  # RGB blue.
        result=make_eye_mouth_input(left,right,mouth)
        self.assertEqual(result.shape,(64,64,3))
        self.assertTrue(result.flags.c_contiguous)
        self.assertTrue(np.all(result[:,:32,0]==0) and np.all(result[:,32:,0]==255))
        self.assertTrue(np.all(result[:,:,1]==29))
        self.assertFalse(np.any(result[:,:,2]))

    def test_earlier_montage_contract_is_explicit_and_preserves_rgb(self):
        eye=np.full((32,32),80,dtype=np.uint8)
        mouth=np.zeros((96,96,3),dtype=np.uint8); mouth[:,:,0]=255
        result=make_eye_mouth_input(eye,eye,mouth,layout=MONTAGE_LAYOUT)
        self.assertTrue(np.all(result[:32]==80))
        self.assertTrue(np.all(result[32:,:,0]==255))
        self.assertFalse(np.any(result[32:,:,1:]))

    def test_bad_roi_or_unknown_layout_is_rejected(self):
        eye=np.ones((32,32),dtype=np.uint8)
        with self.assertRaises(ValueError): make_eye_mouth_input(eye.astype(np.uint16),eye,eye)
        with self.assertRaises(ValueError): make_eye_mouth_input(eye,eye,eye,layout='unknown')

    def fixture(self,folder):
        root=Path(folder)
        rng=np.random.default_rng(123)
        for subject in ('001','003','006'):
            for task,labels in (('eye',('OPEN','CLOSED')),('mouth',('CLOSED','NORMAL_OPEN'))):
                for label in labels:
                    path=root/task/subject/'session'/label/'clip'/'sample.png'
                    path.parent.mkdir(parents=True)
                    image=rng.integers(0,256,size=(32,32,3),dtype=np.uint8)
                    self.assertTrue(cv2.imwrite(str(path),image))
        return root

    def test_subject_groups_and_each_source_stay_in_one_partition(self):
        with tempfile.TemporaryDirectory() as folder:
            pools,split=scan_sources(self.fixture(folder))
            self.assertEqual(split['partition_subject_ids'],{'train':['001'],'validation':['003'],'test':['006']})
            self.assertTrue(split['no_decoded_pixel_overlap'])
            first=make_compositions(pools['train'],16,11)
            second=make_compositions(pools['train'],16,11)
            self.assertTrue(np.array_equal(first[0],second[0]))
            self.assertEqual(set(map(tuple,first[1])),{(0.,0.),(0.,1.),(1.,0.),(1.,1.)})
            self.assertFalse(np.any(first[0][:,:,:,2]))

    def test_cloned_source_pixels_cannot_cross_subject_partitions(self):
        with tempfile.TemporaryDirectory() as folder:
            root=self.fixture(folder)
            src=root/'eye/001/session/OPEN/clip/sample.png'
            dst=root/'eye/006/session/OPEN/clip/sample.png'
            dst.write_bytes(src.read_bytes())
            with self.assertRaisesRegex(ValueError,'Duplicate pixels cross'):
                scan_sources(root)

    def reviewed_fixture(self,folder):
        pools,split=scan_sources(self.fixture(folder))
        records=[{'path':r['path'],'file_sha256':r['file_sha256'],'partition':r['partition'],
                  'state':'OPEN' if r['label']=='NORMAL_OPEN' else 'CLOSED'}
                 for r in split['source_files'] if r['task']=='mouth']
        review={'schema':'mouth_semantic_review_v1','model_predictions_used_for_labels':False,
                'reviewer':'test fixture','protocol':'test fixture','summary':{},'records':records}
        path=Path(folder)/'review.json';path.write_text(json.dumps(review))
        return pools,split,review,path

    def test_review_corrects_semantics_without_modifying_sources_or_split(self):
        with tempfile.TemporaryDirectory() as folder:
            pools,split,review,path=self.reviewed_fixture(folder)
            for r in review['records']:
                if r['partition']=='train':r['state']='CLOSED' if r['state']=='OPEN' else 'OPEN'
            path.write_text(json.dumps(review)); old={i['id']:i['label'] for i in pools['train']['mouth']}
            apply_mouth_review(pools,split,path)
            self.assertTrue(all(i['label']==1-old[i['id']] for i in pools['train']['mouth']))
            self.assertTrue(all(hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['file_sha256'] for r in review['records']))
            self.assertEqual(split['partition_subject_ids']['validation'],['003'])

    def test_review_refuses_changed_image_or_missing_review(self):
        with tempfile.TemporaryDirectory() as folder:
            pools,split,review,path=self.reviewed_fixture(folder)
            review['records'][0]['file_sha256']='0'*64;path.write_text(json.dumps(review))
            with self.assertRaisesRegex(ValueError,'hash or partition'):apply_mouth_review(pools,split,path)
            review['records'].pop();path.write_text(json.dumps(review))
            with self.assertRaisesRegex(ValueError,'exactly every'):apply_mouth_review(pools,split,path)

    def test_review_cannot_claim_model_predictions_as_independent_ground_truth(self):
        with tempfile.TemporaryDirectory() as folder:
            pools,split,review,path=self.reviewed_fixture(folder)
            review['model_predictions_used_for_labels']=True;path.write_text(json.dumps(review))
            with self.assertRaisesRegex(ValueError,'independent of model'):apply_mouth_review(pools,split,path)

    def test_teacher_uses_only_confident_agreeing_train_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            pools,split,review,path=self.reviewed_fixture(folder);apply_mouth_review(pools,split,path)
            rows=[{'path':r['path'],'file_sha256':r['file_sha256'],'partition':r['partition'],
                   'model':'teacher','crop':'full','prob_open':.95 if r['state']=='OPEN' else .05} for r in review['records']]
            # Held-out scores must never become training targets, even if nonsensical.
            for r in rows:
                if r['partition']!='train':r['prob_open']='not-a-probability'
            closed=next(r for r in rows if r['partition']=='train' and r['prob_open']==.05)
            closed['prob_open']=.99  # Confident disagreement must not overwrite visual truth.
            csv_path=Path(folder)/'teacher.csv'
            with csv_path.open('w',newline='') as f:
                writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
            add_mouth_teacher(pools,split,csv_path,'teacher','full',.5)
            self.assertEqual(split['teacher']['used_training_rois'],1)
            for part in ('validation','test'):
                self.assertFalse(any('training_target' in item for item in pools[part]['mouth']))
            images,labels,_=make_compositions(pools['train'],16,123,training_targets=True)
            self.assertTrue(np.any((labels[:,1]>0)&(labels[:,1]<1)))
            self.assertTrue(np.all(labels[labels[:,1]>.5,1]>.9))

    def test_binary_heads_can_both_be_positive(self):
        labels=np.array([[0,0],[0,1],[1,0],[1,1]])
        probabilities=labels*.8+.1
        metrics=binary_metrics(labels,probabilities)
        self.assertEqual(metrics['mean_macro_f1'],1.)
        self.assertEqual(metrics['mouth_open']['tp'],2)
        self.assertEqual(metrics['eye_closed']['tp'],2)

    def test_augmentation_preserves_zero_third_input_channel(self):
        images=np.zeros((1,64,64,3),dtype=np.uint8); images[:,:,:,0:2]=120
        ds=CompositionDataset(images,np.array([[0.,1.]],dtype=np.float32),augment=True,layout=LAYOUT)
        for _ in range(8):
            x,_label=ds[0]
            self.assertTrue(np.all(x.numpy()[2]==-1.))

    def test_masked_network_heads_do_not_depend_on_the_other_input_channel(self):
        torch.manual_seed(4); model=TinyFatigueCNN().eval(); constrain_independent_heads(model)
        x=torch.rand(1,3,64,64)*2-1
        with torch.no_grad():
            initial=model(x)
            mouth_changed=x.clone(); mouth_changed[:,1]=-1
            eye_changed=x.clone(); eye_changed[:,0]=1
            self.assertTrue(torch.equal(initial[:,0],model(mouth_changed)[:,0]))
            self.assertTrue(torch.equal(initial[:,1],model(eye_changed)[:,1]))
            self.assertFalse(torch.any(initial[:,2]))

    def test_mixed_normalization_changes_mouth_without_altering_eye_plane(self):
        rng=np.random.default_rng(88)
        eye=rng.integers(0,256,(32,32,3),dtype=np.uint8)
        mouth=rng.integers(0,256,(96,96,3),dtype=np.uint8)
        raw=make_eye_mouth_input(eye,eye,mouth,LAYOUT)
        normalized=make_eye_mouth_input(eye,eye,mouth,MIXED_LAYOUT)
        self.assertTrue(np.array_equal(raw[:,:,0],normalized[:,:,0]))
        self.assertFalse(np.array_equal(raw[:,:,1],normalized[:,:,1]))
        self.assertFalse(np.any(normalized[:,:,2]))

    def test_focused_input_preserves_eye_and_removes_uniform_mouth_brightness_offset(self):
        rng=np.random.default_rng(61)
        eye=rng.integers(0,256,(32,32,3),dtype=np.uint8)
        mouth=rng.integers(60,160,(96,96),dtype=np.uint8)
        first=make_eye_mouth_input(eye,eye,mouth,FOCUSED_LAYOUT)
        brighter=make_eye_mouth_input(eye,eye,mouth+30,FOCUSED_LAYOUT)
        raw=make_eye_mouth_input(eye,eye,mouth,LAYOUT)
        self.assertTrue(np.array_equal(first[:,:,0],raw[:,:,0]))
        # Area resize rounds uint8 pixels; a uniform shift can differ by one
        # resized level, amplified slightly by contrast normalization.
        difference=np.abs(first[:,:,1].astype(int)-brighter[:,:,1].astype(int))
        self.assertLessEqual(int(difference.max()),3)
        self.assertLess(float(difference.mean()),.2)
        self.assertFalse(np.any(first[:,:,2]))
        uniform=make_eye_mouth_input(eye,eye,np.zeros((96,96),np.uint8),FOCUSED_LAYOUT)
        self.assertTrue(np.all(uniform[:,:,1]==128))

    def test_validation_threshold_can_calibrate_scores_outside_arbitrary_point_two_to_point_eight(self):
        labels=np.array([[0,0],[0,0],[1,1],[1,1]],np.float32)
        probabilities=np.array([[.9,.02],[.91,.03],[.95,.05],[.96,.06]])
        thresholds=validation_thresholds(labels,probabilities)
        self.assertGreater(thresholds[0],.8)
        self.assertLess(thresholds[1],.2)
        self.assertEqual(binary_metrics(labels,probabilities,thresholds)['mean_macro_f1'],1.)

    def test_mouth_optimizer_step_cannot_change_frozen_eye_weights_and_bias(self):
        torch.manual_seed(8);model=TinyFatigueCNN();constrain_independent_heads(model);freeze_eye_branch(model)
        layers=[(model.features[0],8),(model.features[3],16),(model.features[6],32),(model.fc,1)]
        old=[(l.weight[:n].detach().clone(),l.bias[:n].detach().clone()) for l,n in layers]
        mouth_old=model.fc.weight[1].detach().clone()
        optimizer=torch.optim.Adam(model.parameters(),lr=.01)
        model(torch.rand(3,3,64,64)).sum().backward();optimizer.step()
        for (l,n),(w,b) in zip(layers,old):
            self.assertTrue(torch.equal(w,l.weight[:n]))
            self.assertTrue(torch.equal(b,l.bias[:n]))
        self.assertFalse(torch.equal(mouth_old,model.fc.weight[1]))

    def test_fixed_weight_scales_prevent_mouth_growth_requantizing_eye_weights(self):
        torch.manual_seed(9);model=TinyFatigueCNN();constrain_independent_heads(model)
        scales=[.01,.01,.01,.01]
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder);m1,w1=export_quantized(model,path/'before',fixed_weight_scales=scales)
            before=w1.read_bytes(); metadata=json.loads(m1.read_text())
            with torch.no_grad():model.features[0].weight[8:,1].mul_(100)
            m2,w2=export_quantized(model,path/'after',fixed_weight_scales=scales)
            after=w2.read_bytes();conv=metadata['layers'][0]
            # Serialized OHWI starts with all channels of the eye filters.
            size=conv['weight']['size']//2;start=conv['weight']['offset']
            self.assertEqual(before[start:start+size],after[start:start+size])
            self.assertNotEqual(before,after)
            self.assertEqual(json.loads(m2.read_text())['layers'][0]['quant']['weight_scale'],.01)

    def test_lip_color_feature_does_not_alter_eye_and_reaches_mouth_branch_only(self):
        eye=np.full((32,32,3),80,np.uint8)
        mouth=np.zeros((96,96,3),np.uint8);mouth[:]=[200,50,40]
        image=make_eye_mouth_input(eye,eye,mouth,COLOR_LAYOUT)
        self.assertTrue(np.all(image[:,:,0]==80))
        self.assertTrue(np.all(image[:,:,1]==94))
        self.assertTrue(np.all(image[:,:,2]==255))
        model=TinyFatigueCNN().eval();constrain_independent_heads(model,(1,2))
        x=torch.rand(1,3,64,64)*2-1;changed=x.clone();changed[:,2]=1
        with torch.no_grad():
            self.assertTrue(torch.equal(model(x)[:,0],model(changed)[:,0]))
        ds=CompositionDataset(image[None],np.array([[0.,1.]],np.float32),True,COLOR_LAYOUT)
        values,_=ds[0];self.assertTrue(torch.any(values[2]>0))


if __name__=='__main__': unittest.main()
