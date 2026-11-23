import pandas as pd,numpy as np,glob,json
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
fs=sorted(glob.glob('gt_*.csv'))
d=pd.concat([pd.read_csv(f).assign(year=int(f[3:7])) for f in fs]).reset_index(drop=True)
X=d[['AT','AP','AH','AFDP','GTEP','TIT','TAT','TEY','CDP']].values;y=d['NOX'].values;yr=d.year.values
tr=np.where(yr==2011)[0];n=len(tr);fit=tr[:int(.7*n)];cal=tr[int(.7*n):];te=np.where(yr>=2012)[0]
alpha=.1;out={}
def run(name,m):
    m.fit(X[fit],y[fit]);sc=np.abs(y[cal]-m.predict(X[cal]))
    q=np.quantile(sc,np.ceil((len(sc)+1)*(1-alpha))/len(sc))
    p=m.predict(X[te]);e=np.abs(y[te]-p);r={'rmse_cal':float(np.sqrt(np.mean(sc**2))),'rmse_test':float(np.sqrt(np.mean((y[te]-p)**2)))}
    cov=(e<=q);r['fixed']={'cov':float(cov.mean()),'width':float(2*q),'by_year':{int(k):float(cov[yr[te]==k].mean()) for k in range(2012,2016)}}
    res={}
    for g in [0.001,0.005,0.02]:
        a=alpha;cs=[];ws=[]
        scores=list(sc);hist=scores[:]
        covs=[];wid=[]
        for i,ei in enumerate(e):
            a_c=min(max(a,0),1)
            qq=np.inf if a_c<=0 else (0 if a_c>=1 else np.quantile(hist,min(1,np.ceil((len(hist)+1)*(1-a_c))/len(hist))))
            c=ei<=qq;covs.append(c);wid.append(2*qq if np.isfinite(qq) else np.nan)
            a=a+g*(alpha-(0 if c else 1));hist.append(ei)
        covs=np.array(covs);wid=np.array(wid)
        res[str(g)]={'cov':float(covs.mean()),'width':float(np.nanmedian(wid)),'by_year':{int(k):float(covs[yr[te]==k].mean()) for k in range(2012,2016)}}
    r['aci']=res;out[name]=r
run('ridge',make_pipeline(StandardScaler(),Ridge(1.0)))
run('gbr',GradientBoostingRegressor(random_state=0,n_estimators=200,max_depth=3))
out['n']={'fit':len(fit),'cal':len(cal),'test':len(te)}
json.dump(out,open('res.json','w'),indent=1);print(json.dumps(out,indent=1))
