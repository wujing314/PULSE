import torch, numpy as np
from types import SimpleNamespace
from models.PULSE import Model
torch.manual_seed(42)
torch.set_num_threads(2)
cfg=SimpleNamespace(seq_len=96,pred_len=96,enc_in=7,d_model=16,inv_len=96,patch_size=24,time_dim=1,dsa=1,dsb=1,ksize=5)
m=Model(cfg).eval()
a=np.loadtxt("all_datasets/ETTh1.csv",delimiter=",",skiprows=1,usecols=range(1,8),max_rows=192)
x=torch.tensor((a-a.mean(0))/a.std(0),dtype=torch.float32).unfold(0,96,24).transpose(1,2).contiguous()
i=torch.arange(len(x))*24%96
t=((torch.arange(96)%24)/23.-.5)[None,:,None].expand(len(x),-1,-1)
with torch.no_grad():
    y=m(x,i,t,t)
    assert y.shape==x.shape and torch.isfinite(y).all()
    print("ETTh1 | CPU | torch",torch.__version__,"| untrained | shape",tuple(y.shape),"| finite PASS")
    for k in range(4):
        z=x.clone()
        z[:,k*24:k*24+24]=torch.stack(x.chunk(4,1)).median(0).values
        print("day",k+1,"mean absolute output change",round((m(z,i,t,t)-y).abs().mean().item(),6))
