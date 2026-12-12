"""Reproducible train/validation/test experiment. All preprocessing fits training only."""
import argparse,json,time,platform,warnings
import numpy as np
import pandas as pd
import sklearn
import joblib
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler,OneHotEncoder
from sklearn.ensemble import RandomForestClassifier,IsolationForest
from sklearn.tree import DecisionTreeClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.model_selection import train_test_split,GroupShuffleSplit
from sklearn.metrics import accuracy_score,precision_recall_fscore_support,confusion_matrix,classification_report
from .schema import ROOT,FEATURES
from .datasets import load_custom,load_nsl,load_cic,sha256

def metrics(y,pred):
    labels=sorted(set(y)|set(pred)); p,r,f,_=precision_recall_fscore_support(y,pred,average='macro',zero_division=0)
    abnormal=np.asarray(y)!='Normal'; predicted=np.asarray(pred)!='Normal'
    bp,br,bf,_=precision_recall_fscore_support(abnormal,predicted,average='binary',zero_division=0)
    normal=~abnormal
    return dict(accuracy=float(accuracy_score(y,pred)),precision_macro=float(p),recall_macro=float(r),f1_macro=float(f),
       anomaly_precision=float(bp),anomaly_recall=float(br),anomaly_f1=float(bf),
       false_positive_rate=float(predicted[normal].mean()) if normal.any() else None,
       labels=labels,confusion_matrix=confusion_matrix(y,pred,labels=labels).tolist(),
       per_class=classification_report(y,pred,output_dict=True,zero_division=0))

def preprocessor(features,categorical):
    numeric=[f for f in features if f not in categorical]
    return ColumnTransformer([
       ('num',Pipeline([('impute',SimpleImputer(strategy='median',add_indicator=True,keep_empty_features=True)),('scale',StandardScaler())]),numeric),
       ('cat',Pipeline([('impute',SimpleImputer(strategy='most_frequent')),('encode',OneHotEncoder(handle_unknown='ignore',sparse_output=False))]),categorical)
    ],verbose_feature_names_out=False)

def group_split(df,test_size):
    episodes=df[['episode_id','label']].drop_duplicates()
    if episodes.episode_id.duplicated().any(): raise ValueError('Each episode must have one scenario label')
    a,b=train_test_split(episodes,test_size=test_size,random_state=42,stratify=episodes.label)
    return df[df.episode_id.isin(a.episode_id)].copy(),df[df.episode_id.isin(b.episode_id)].copy()

def run(kind,path,test_path=None,test_file=None):
    loader={'custom':load_custom,'nsl_kdd':load_nsl,'cicids2017':load_cic}[kind]
    df,features,cat=loader(path); before=len(df)
    # Conflicting labels for an identical feature vector are removed rather than silently arbitrated.
    hashes=pd.util.hash_pandas_object(df[features],index=False)
    conflicts=df.assign(_hash=hashes).groupby('_hash').label.nunique()
    df=df.loc[~hashes.isin(conflicts[conflicts>1].index)].drop_duplicates(subset=(['timestamp','device_id','episode_id']+features if kind=='custom' else features)).copy()
    cleaning={'input_rows':before,'unique_unambiguous_rows':len(df),'removed_duplicates_or_conflicts':before-len(df)}
    if kind=='nsl_kdd':
        if not test_path: raise ValueError('NSL-KDD requires the official KDDTest+.txt')
        test,_,_=loader(test_path)
        train,val=train_test_split(df,test_size=.2,random_state=42,stratify=df.label)
        split='Official KDDTrain+ training source; 20% validation; official KDDTest+ held out'
    elif kind=='custom':
        if 'episode_id' not in df: raise ValueError('Custom training requires episode_id to prevent episode leakage')
        trainval,test=group_split(df,.2); train,val=group_split(trainval,.25)
        split='60/20/20, stratified disjoint scenario episodes, seed 42'
    else:
        if not test_file: raise ValueError('CICIDS2017 requires --test-file matching a held-out source file')
        mask=df.source_file.str.contains(test_file,regex=False)
        if not mask.any() or mask.all():raise ValueError('Held-out file must identify some, but not all, records')
        test=df[mask].copy(); train,val=train_test_split(df[~mask],test_size=.2,random_state=42,stratify=df[~mask].label)
        split='Held-out capture file '+test_file+'; remaining capture(s) split 80/20 train/validation'
    # Test overlapping feature vectors removed and counted, even for official NSL test source.
    used=set(pd.util.hash_pandas_object(pd.concat([train,val])[features],index=False))
    test_hash=pd.util.hash_pandas_object(test[features],index=False)
    cleaning['test_feature_vector_overlap']=int(test_hash.isin(used).sum())
    if kind=='custom':
        cleaning['test_overlap_removed']=0
        cleaning['overlap_policy']='Distinct timestamped independent episodes retained; repeated all-zero outage vectors are valid measurements of the same deterministic state.'
    else:
        cleaning['test_overlap_removed']=int(test_hash.isin(used).sum()); test=test.loc[~test_hash.isin(used)].copy()
    if len(test)==0 or train.label.nunique()<2: raise ValueError('Insufficient train/test classes or rows')
    for name,part in [('train',train),('validation',val),('test',test)]:
        if part.label.nunique()<2:raise ValueError(f'{name} must contain normal and abnormal records')
    report=dict(dataset=kind,split=split,seed=42,features=features,categorical_features=cat,cleaning=cleaning,
        source_type='synthetic scenarios' if kind=='custom' else 'public benchmark mirror',
        counts={k:len(v) for k,v in [('train',train),('validation',val),('test',test)]},
        class_counts={k:v.label.value_counts().to_dict() for k,v in [('train',train),('validation',val),('test',test)]},
        runtime={'python':platform.python_version(),'sklearn':sklearn.__version__,'numpy':np.__version__,'pandas':pd.__version__},models={})
    estimators={'random_forest':RandomForestClassifier(n_estimators=100,min_samples_leaf=2,class_weight='balanced',random_state=42,n_jobs=2),
        'decision_tree':DecisionTreeClassifier(max_depth=12,min_samples_leaf=4,class_weight='balanced',random_state=42),
        'knn':KNeighborsClassifier(n_neighbors=5,n_jobs=2)}
    fitted={}
    for name,est in estimators.items():
        print(kind,name,'training',len(train),flush=True)
        pipe=Pipeline([('preprocess',preprocessor(features,cat)),('model',est)])
        start=time.perf_counter();pipe.fit(train[features],train.label);fit_s=time.perf_counter()-start
        vp=pipe.predict(val[features]);start=time.perf_counter();pred=pipe.predict(test[features]);inference_s=time.perf_counter()-start
        report['models'][name]={'validation':metrics(val.label,vp),'test':metrics(test.label,pred),
            'fit_seconds':fit_s,'test_inference_seconds':inference_s,'milliseconds_per_record_batch':inference_s*1000/len(test)}
        fitted[name]=pipe
    # Primary RF remains deployed per specification; best comparison selected on validation only.
    report['best_validation_model']=max(estimators,key=lambda n:report['models'][n]['validation']['f1_macro'])
    report['deployed_model']='random_forest'
    rf=fitted['random_forest'];names=rf.named_steps['preprocess'].get_feature_names_out()
    report['feature_importance']=sorted([{'feature':str(k),'importance':float(v)} for k,v in zip(names,rf.named_steps['model'].feature_importances_)],key=lambda x:-x['importance'])
    # Fit a normal-only novelty model with validation-calibrated 95th-percentile score threshold.
    pre=preprocessor(features,cat);normal=train[train.label.eq('Normal')]
    xn=pre.fit_transform(normal[features]);iso=IsolationForest(n_estimators=100,random_state=42,n_jobs=2).fit(xn)
    scores=-iso.score_samples(pre.transform(val[val.label.eq('Normal')][features]));threshold=float(np.quantile(scores,.95))
    yp=np.where(-iso.score_samples(pre.transform(test[features]))>threshold,'Abnormal Traffic','Normal')
    binary=np.where(test.label.eq('Normal'),'Normal','Abnormal Traffic')
    report['isolation_forest']={'threshold':threshold,'calibration':'95th percentile of normal validation novelty scores','test':metrics(binary,yp)}
    if kind=='custom':
        rule=(test.device_reachability_status.eq(0)|test.round_trip_time_ms.gt(100)|test.packet_loss_rate_percent.gt(5)|test.jitter_average_ms.gt(20)|test.interface_utilization_percent.gt(85))
        report['fixed_threshold_baseline']={'rules':'unreachable OR RTT >100ms OR loss >5% OR jitter >20ms OR utilization >85%', 'test':metrics(binary,np.where(rule,'Abnormal Traffic','Normal'))}
    out=ROOT/'results'/kind;out.mkdir(parents=True,exist_ok=True)
    report['source_hashes']={str(p.relative_to(ROOT) if p.is_relative_to(ROOT) else p):sha256(p) for p in ([path] if path.is_file() else sorted(path.rglob('*.csv'))) }
    if test_path:report['source_hashes'][str(test_path)]=sha256(test_path)
    (out/'metrics.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    preds=test[[c for c in ['timestamp','device_id','episode_id','source_file','original_label','label'] if c in test]].copy()
    preds['prediction']=rf.predict(test[features]);preds.to_csv(out/'test_predictions.csv',index=False)
    model_dir=ROOT/'models';model_dir.mkdir(exist_ok=True)
    joblib.dump({'pipeline':rf,'features':features,'kind':kind,'runtime':report['runtime'],
        'normal_ranges':{c:[float(normal[c].quantile(.05)),float(normal[c].quantile(.95))] for c in features if c not in cat},
        'isolation_preprocess':pre,'isolation_model':iso,'isolation_threshold':threshold},model_dir/f'{kind}.joblib',compress=3)
    plot(report,out)
    print(json.dumps({'dataset':kind,'counts':report['counts'],'RF':report['models']['random_forest']['test']['f1_macro']}),flush=True)
    return report

def plot(report,out):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    r=report['models']['random_forest']['test'];cm=np.array(r['confusion_matrix']); labels=r['labels']
    fig,ax=plt.subplots(figsize=(9,7));im=ax.imshow(cm,cmap='Blues');fig.colorbar(im,ax=ax)
    ax.set(xticks=range(len(labels)),yticks=range(len(labels)),xticklabels=labels,yticklabels=labels,xlabel='Predicted',ylabel='Actual',title=f"{report['dataset']} Random Forest held-out test")
    plt.setp(ax.get_xticklabels(),rotation=35,ha='right')
    for i in range(len(labels)):
        for j in range(len(labels)):ax.text(j,i,str(cm[i,j]),ha='center',va='center',color='white' if cm[i,j]>cm.max()/2 else 'black')
    fig.tight_layout();fig.savefig(out/'confusion_matrix.png',dpi=160);plt.close(fig)
    top=report['feature_importance'][:12][::-1];fig,ax=plt.subplots(figsize=(9,5))
    ax.barh([x['feature'] for x in top],[x['importance'] for x in top],color='#087f8c')
    ax.set_title('Global Random Forest impurity importance');fig.tight_layout();fig.savefig(out/'feature_importance.png',dpi=160);plt.close(fig)

def main():
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('dataset',choices=['custom','nsl_kdd','cicids2017']);p.add_argument('--path',type=Path,required=True)
    p.add_argument('--test-path',type=Path);p.add_argument('--test-file');args=p.parse_args()
    run(args.dataset,args.path.resolve(),args.test_path.resolve() if args.test_path else None,args.test_file)
if __name__=='__main__':main()
