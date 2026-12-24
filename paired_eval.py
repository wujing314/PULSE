"""Frozen PULSE, four leave-one-day-out interventions, calibration on validation only."""
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import torch
from sklearn.linear_model import Ridge
from torch.utils.data import DataLoader
from models.PULSE import Model
from data_provider.data_loader import Dataset_ETT_hour


def replace_day(x, k):
    days = x.chunk(4, 1)
    reference = torch.stack([d for j,d in enumerate(days) if j != k]).median(0).values
    z = x.clone()
    z[:, k*24:(k+1)*24] = reference
    return z


@torch.inference_mode()
def evaluate(model, split, shifted=False):
    dataset = Dataset_ETT_hour('all_datasets',flag=split,size=[96,0,96],
                               features='M',data_path='ETTh1.csv',timeenc=1,time_dim=1)
    rows = []
    for x,y,tx,ty,idx in DataLoader(dataset,batch_size=128):
        x,y,tx,ty = [v.float().cuda() for v in (x,y,tx,ty)]
        if shifted:
            x[:,48:72] += 2.0
        idx = idx.cuda()
        variants = [x]+[replace_day(x,k) for k in range(4)]
        pred = torch.stack([model(v,idx,tx,ty) for v in variants],1)
        sensitivity = (pred[:,1:]-pred[:,:1]).abs().mean((2,3))
        distance = (torch.stack(variants[1:],1)-x[:,None]).abs().mean((2,3))*4
        day = torch.eye(4,device=x.device).expand(len(x),-1,-1)
        features = torch.cat([sensitivity[...,None],distance[...,None],day],2)
        error = pred-y[:,None]
        rows.append([a.cpu().numpy() for a in (features,error.abs().mean((2,3)),error.square().mean((2,3)))])
    return [np.concatenate(col) for col in zip(*rows)]


def select(gains):
    return np.where(gains.max(1)>0,1+gains.argmax(1),0)


def main():
    checkpoint, = Path('outputs/weekly-run/checkpoints').glob('*/checkpoint.pth')
    cfg = SimpleNamespace(seq_len=96,pred_len=96,enc_in=7,d_model=16,inv_len=96,
                          patch_size=24,time_dim=1,dsa=1,dsb=1,ksize=5)
    model = Model(cfg)
    model.load_state_dict(torch.load(checkpoint,map_location='cpu',weights_only=True))
    model.cuda().eval()
    f,mae,_ = evaluate(model,'val')
    reg = Ridge(alpha=1.).fit(f.reshape(-1,6),(mae[:,:1]-mae[:,1:]).ravel())
    print('scenario,policy,windows,mse,mae,replaced,harmful')
    for shifted in [False,True]:
        f,mae,mse = evaluate(model,'test',shifted)
        gains = reg.predict(f.reshape(-1,6)).reshape(-1,4)
        assert np.isfinite(gains).all() and np.isfinite(mse).all()
        i = np.arange(len(f))
        for name,k in [('baseline',i*0),('last_day',i*0+4),
                       ('sensitivity',1+f[:,:,0].argmax(1)),('gain',select(gains))]:
            print('offset' if shifted else 'clean',name,len(i),round(float(mse[i,k].mean()),7),
                  round(float(mae[i,k].mean()),7),int((k>0).sum()),int((mae[i,k]>mae[:,0]).sum()),sep=',')


if __name__ == '__main__':
    main()
