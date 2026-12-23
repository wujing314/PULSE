# PULSE 课程报告（阶段稿）

[ICML 2026 论文集](https://proceedings.mlr.press/v306/liu26dn.html) · [原文与公式](https://arxiv.org/html/2605.16793v1) · [基准代码](https://github.com/Gemost/PULSE/tree/b26449764b72bfc6aa0d5b961d702f0b59da3848)

## 论文总结与原文贡献

在非平稳时间序列预测中，历史与未来的周期结构可能发生变化。直接对整个窗口归一化容易削弱全局相位信息，沿用历史周期又难以反映未来变化。作者把这种全局时间背景的丢失称为“相位遗忘”。PULSE 将确定性结构与随机残差分开，仅对残差归一化，再由相位路由器生成未来锚点，重建预测。

以下保留原文引言列出的四项贡献，按原顺序中文转述。

1. **物理启发框架**。用三个假设描述非平稳性，把演化结构与随机残差分离，缓解相位遗忘。
2. **生成式相位演化**。Phase Router 主动预测确定性结构的变化，放宽周期固定假设。
3. **流形感知泛化**。统计量感知混合增强（SAM）同步混合样本和残差统计量，模拟未见分布，缓解异方差变化下的尺度坍缩。
4. **轻量模型的预测表现**。作者报告，简单 MLP 配合该可插拔框架，在多项基准上达到领先或有竞争力的表现。此项为原文结论。

## 课程拓展与流程

异常日可能影响未来相位估计。拟把96小时历史分成四天，逐日用同小时历史中位数替换，记录预测敏感度。影响大也可能意味着信息有用。因此计划在训练集内部按时间滚动，用已揭晓窗口的实际误差变化标注替换是否有益，学习从敏感度到替换收益的映射。推理只使用历史信息，仅在估计有益时融合替换预测。当前只实现敏感度探针，收益估计与融合待开发、查新和验证。

~~~mermaid
flowchart TD
 X[历史观测与时间戳] --> A[历史相位锚点]
 A --> B[残差归一化并加回锚点]
 B --> C[训练时使用 SAM]
 C --> D[MLP 初步预测]
 D --> E[相位路由器]
 A --> E
 E --> F[未来锚点]
 F --> G[残差逆归一化并加回锚点]
 D --> G
 X --> H[拓展一 已实现 逐日替换后复用同一模型]
 H --> I[拓展一 已实现 预测敏感度]
 G --> I
 I --> J[拓展二 待开发 历史收益校准]
 J --> K[拓展三 待开发 选择性融合]
 G --> K
 H --> K
 classDef done fill:#bdebd3,color:#111
 classDef plan fill:#ffdfac,color:#111
 class H,I done
 class J,K plan
~~~

## 主文公式与代码

行号按上方基准版本，附带源码的注释不改变行号。M 为 [models/PULSE.py](models/PULSE.py)，T 为 [exp/exp_main.py](exp/exp_main.py)。

|公式|计算|文件及行号|
|---|---|---|
|1|历史相位索引|M 109|
|2|码本查表与时间编码|M 110、162|
|3|残差标准化后加回锚点|M 15–28、112–118|
|4|两次交叉注意力|M 125–138|
|5|投影与未来时间编码|M 141–149、163|
|6|预测重建|M 30–38、152–159|
|7|训练样本混合及配套统计量、标签|M 168–178，T 206–209|
|8|混合统计量逆归一化|M 147–159、184–186|
|9|频域损失，默认 FFT 后取模求均值|T 223–231|

## 部署与运行

先在 GitHub Fork 原仓库，克隆自己的 Fork。进入仓库根目录，将附带文件按同名路径合并，仅在基准版本一致时直接使用注释文件。在 README.md 首行添加 [课程报告](report.md) 并展示摘要。以下为建议新环境，完整训练尚未验证。

~~~bash
conda create -n pulse-course python=3.10 -y
conda activate pulse-course
python -m pip install -r requirements.txt einops
~~~

PyTorch 负责建模，NumPy 与 pandas 负责数据处理，scikit-learn 负责标准化，Matplotlib 负责绘图，einops 支持张量变换。根据硬件选装适配的 PyTorch。下载 [ETTh1.csv](https://github.com/zhouhaoyi/ETDataset/blob/main/ETT-small/ETTh1.csv)，保存到 all_datasets/ETTh1.csv，保留日期列及七个变量。先运行探针，再单独启动训练。

~~~bash
python probe.py
python -u run.py --is_training 1 --root_path ./all_datasets/ --data_path ETTh1.csv --model_id ETTh1_96_96 --model PULSE --data ETTh1 --features M --seq_len 96 --pred_len 96 --enc_in 7 --time_dim 1 --dsa 1 --dsb 1 --ksize 5 --d_model 16 --inv_len 96 --patch_size 24 --rec_lambda 0 --auxi_lambda 1 --train_epochs 30 --patience 5 --gpu 0 --freq h --itr 1 --batch_size 256 --learning_rate 0.005 --num_workers 0
~~~

## 测试记录

[测试脚本](probe.py) · [实测日志](test.log)。CPU，PyTorch 2.10.0+cu126，种子42，未训练模型。取前192行在片段内标准化，构造5个重叠窗口，使用简化小时编码。输出形状 (5,96,7)，全部为有限值。依次替换第1至4天，输出平均绝对变化为 0.133607、0.058434、0.096781、0.127403。脚本使用 torch.median，偶数个值取较小的中间值。片段标准化只用于接口检查，不用于精度评估。

完整训练入口因当前环境缺少 scikit-learn 中断。待补训练、测试终端原始截图与预测图。正式实验仅用训练段拟合标准化参数，固定数据切分和种子，对比原模型、无条件替换、敏感度选择和收益校准选择，分别报告正常及异常窗口的 MAE、MSE 和推理时间。
