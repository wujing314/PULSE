# R-PULSE 课程报告

## 1. 论文总结

【困难/问题】非平稳时间序列的周期结构会随时间变化。直接归一化整个输入窗口容易丢失全局相位信息，形成相位遗忘；直接复制历史周期又无法描述未来相位演化，在异方差分布变化下还可能出现尺度坍缩。

【创新点】PULSE 构建相位锚点，将序列分解为确定性相位结构和随机残差，仅对残差进行可逆实例归一化；设计 Phase Router，通过双阶段交叉注意力生成未来相位锚点，再将预测残差逆归一化并与未来锚点相加；提出 Statistic-Aware Mixup，同步混合残差样本及其统计量，模拟未见分布并提升泛化能力。

【原文贡献】①通过物理启发框架将演化结构与随机残差解耦，缓解相位遗忘；②提出生成式相位演化机制，突破静态周期假设；③提出统计量感知混合增强策略，缓解异方差变化下的尺度坍缩；④以较低复杂度的 MLP 获得有竞争力的预测性能。

### 方法流程图及创新点位置

```mermaid
flowchart TD
    A[历史序列与时间戳] --> B[相位码本与时间编码]
    B --> C[相位锚点]
    A --> D[残差 = 输入 - 相位锚点]
    D --> E[RevIN 残差归一化]
    C --> F[Phase Router]
    E --> G[MLP Backbone]
    G --> F
    F --> H[未来相位锚点]
    G --> I[预测残差]
    H --> J[逆归一化与相加]
    I --> J
    K[创新点：Statistic-Aware Mixup] --> E
    L[课程拓展：反事实周期扰动与收益校准] --> J
```

## 2. 论文公式与程序代码行号对照

行号以 Fork 仓库中提交后的文件为准。代码修改后应重新核对行号。

| 公式 | 含义 | 文件 | 行号 |
|---|---|---|---|
| (1) | 周期相位索引 | `models/PULSE.py` | 109 |
| (2) | 相位锚点构造 | `models/PULSE.py` | 110 |
| (3) | 残差归一化和锚点相加 | `models/PULSE.py` | 15–28, 112–118 |
| (4) | 双阶段交叉注意力 | `models/PULSE.py` | 125–138 |
| (5) | 未来相位锚点投影 | `models/PULSE.py` | 141–149 |
| (6) | 预测重建 | `models/PULSE.py` | 152–159 |
| (7) | 统计量感知 Mixup | `models/PULSE.py` | 168–178 |
| (8) | 混合统计量下的预测重建 | `models/PULSE.py` | 184–186 |
| (9) | 频域辅助损失 | `exp/exp_main.py` | 223–231 |

## 3. 安装、数据集与运行

### 3.1 环境安装

```bash
conda create -n rpulse python=3.10 -y
conda activate rpulse
python -m pip install -r requirements.txt
python -m pip install einops scipy tqdm seaborn
```

主要依赖包括 PyTorch、NumPy、pandas、scikit-learn、Matplotlib 和 einops。GPU 版 PyTorch 应按照本机 CUDA 版本从 PyTorch 官网安装。

### 3.2 数据集准备

下载 ETTh1.csv，放置到：

```text
all_datasets/ETTh1.csv
```

文件需要保留日期列和七个数值变量。正式实验应固定训练、验证、测试划分，并仅使用训练段拟合标准化参数。

### 3.3 原始 PULSE 运行命令

```bash
python -u run.py --is_training 1 --root_path ./all_datasets/ --data_path ETTh1.csv --model_id ETTh1_96_96 --model PULSE --data ETTh1 --features M --seq_len 96 --pred_len 96 --enc_in 7 --time_dim 1 --dsa 1 --dsb 1 --ksize 5 --d_model 16 --inv_len 96 --patch_size 24 --rec_lambda 0 --auxi_lambda 1 --train_epochs 30 --patience 5 --gpu 0 --freq h --itr 1 --batch_size 256 --learning_rate 0.005 --num_workers 0
```

显存不足时将 `batch_size` 改为 64 或 32，并在所有对照实验中保持一致。

## 4. 测试与运行结果截图

### 已完成的实测

ETTh1 多变量 96→96，种子 2024，PULSE 于第 25 轮早停，最终测试 MSE 0.361485、MAE 0.390020。收益选择在原始测试集的 MAE 为 0.391816，在第 3 天全通道加两个标准差的模拟偏移下为 0.552380，未超过该场景的最大敏感度策略（0.422092）。详见[实验条件与复跑命令](docs/weekly/2026-12-21/README.md)、[训练日志](docs/weekly/2026-12-21/training.log)和[对照指标](docs/weekly/2026-12-21/metrics.csv)。

### 待补的截图

本节必须放置真实运行截图，建议保存到 `docs/screenshots/`，并在此插入：

```markdown
![环境与GPU检测](docs/screenshots/01-environment.png)
![数据集加载和训练日志](docs/screenshots/02-training.png)
![预测曲线](docs/screenshots/03-prediction.png)
![对比和消融实验](docs/screenshots/04-ablation.png)
```

截图至少应显示运行命令、数据集、模型、训练轮次、MSE、MAE 和输出文件路径。未完成完整训练前，不要把前向探针结果写成精度提升结论。

## 5. 论文公式对应代码注释

在 `models/PULSE.py` 和 `exp/exp_main.py` 中，公式对应语句旁添加注释。例如：

```python
# Equation (3): only the residual is normalized, while the deterministic
# phase anchor is retained and added back to preserve global phase information.
residual_x = x - phase_anchor_x
residual_x_norm, (mean, var) = self.revin(residual_x, return_stats=True)
```

```python
# Equation (4): cross-attention routes historical anchors and backbone
# predictions to estimate the future phase evolution.
router_buffer, _ = self.router_sender(feat_x, feat_y, feat_y, attn_mask=None)
```

## 6. 课程拓展与实验计划

见 [Agent 检索方法](agent/README.md) 和 [相关进展综述](相关进展综述.md)。早期定向检索已确认 ForecastCF 存在输入扰动、Arbitrated Ensemble 用元学习估计模型误差；专利初筛的分页范围、失败查询和比对位置见综述第 2 节。

近一年补查（2025-12-30—2026-12-30，33 个日期限定检索式、1365 条去重记录）进一步发现：EFC 已公开用延迟到达的预测误差做事后校正，元学习选择性预测与结构感知图弃权已公开风险阈值拒绝机制，CSP/CEP 与匹配日历控制已利用同季节样本与日历相位，FLAIR 证明同相位秩 1 朴素基线具有很强的竞争力（详见综述第 6 节与 [全量目录](agent/recent_catalogue.csv)）。因此本项目的差异收窄为：固定同一冻结预测器，将历史窗口按同相位构造多个逐日替换候选，用未来标签完全到达后的成对误差差值监督选择，并在全部候选估计收益为负时保留原预测。单篇文献或专利同时公开全部四步尚未被发现，但发明专利级新颖性仍需完整独立权利要求与同族查新确认。

拟增加反事实周期替换、历史预测收益校准与拒绝替换模块。最终实验除原始 PULSE、无选择的周期替换、可靠性评分模型和完整 R-PULSE 外，还应纳入 EFC、CAG-TTA、同季节朴素/FLAIR 与经典线性基线，并报告 MSE、MAE、参数量、推理时间、误替换率及异常窗口表现。
