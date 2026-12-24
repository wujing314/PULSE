"""Generate a traceable Chinese literature review from live or frozen metadata."""
import argparse
import json
import re
from .search import ROOT, HERE, CACHE, collect, rank


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def patents(folder):
    for path in sorted(folder.glob("SEARCH-*.md")):
        body = path.read_text(encoding="utf-8-sig")
        def field(label):
            match = re.search(r"^\| "+label+r" \| (.*?) \|",body,re.M)
            return match[1] if match else "未知"
        records = re.findall(r"^### \d+\. \[\[.*?\] (.*?)\]\(http[s]?://epub.cnipa.gov.cn/patent/(CN\d+[A-Z]\d?)\)",body,re.M)
        yield path, field("摘要/简要说明"),field("已翻页数"),field("共 N 页"),records


def clean(t):
    return re.sub('<[^>]*>', '',t).replace('|','｜').replace('[','［').replace(']','］')


def generate(data, notes, folder):
    year = max(e['at'][:4] for e in data['events'])
    current = [p for p in data['papers'] if p['year'].isdigit() and int(p['year']) <= int(year)]
    papers = rank(current,data['plan'])
    index = {p['url'].split('/abs/')[-1].removeprefix('https://doi.org/').casefold():p for p in current}
    reviewed = [(index[k],*row) for k,*row in notes['studies'] if k in index]
    runs = list(patents(folder))
    ids = {num for *_,records in runs for _,num in records}
    lines = ['# R-PULSE｜历史周期替换何时能改善预测？','',
        '研究对象为 ETTh1 的多变量预测。高敏感度表示模型依赖某一天，却无法说明这一天值得删除。真正需要估计的是替换带来的样本外收益。','',
        f"本轮从 arXiv 定向读取与 Crossref 标题搜索得到 {len(data['papers'])} 条记录，隔离年份不明或晚于 {year} 年的 {len(data['papers'])-len(current)} 条，去重后 {len(papers)} 条。匹配到 {len(reviewed)} 条已核读论文笔记。公布站导入 {len(ids)} 个公开号，另列 {len(notes['patents'])} 项专题专利核对。", '',
        '由 [检索程序](agent/main.py) 汇总。[查询快照](agent/snapshot.json)保存逐条元数据，[人工核读笔记](agent/review.json)提供技术判断。未核读的标题仅用于筛选。','',
        '## 1. 从已有研究收窄候选创新点','',
        '|工作|核读依据|已公开方法|需要区分的细节|','|---|---|---|---|']
    for p,name,loc,method,gap in reviewed:
        lines.append(f"|[{name}]({p['url']})|{loc}|{method}|{gap}|")
    if len(reviewed)<len(notes['studies']):
        lines.extend(['','部分核读来源本轮未返回，须复核检索范围。'])
    lines += ['', '## 2. 中国发明专利初筛','',
        '公布站查询限定发明摘要。以下页数和条数按返回文件统计，不将超时视为无匹配。','']
    for path,q,pages,total,records in runs:
        lines.append(f"- [{q}]({path.relative_to(ROOT).as_posix()})，已翻 {pages}/{total} 页，导出 {len(records)} 条。")
        for title,num in records:
            lines.append(f"  - [{num} · {title}](https://patents.google.com/patent/{num}/zh)")
    for query in notes['failed']:
        lines.append(f"- 2026-12-24 公布站高级查询页超时，待补查「{query}」。")
    lines += ['', '2026-12-24 通过 Google Patents 公开文本补检两组超时主题并核读下表段落。补检与公布站分页覆盖范围不同。','',
              '|公开号与关键词|核读位置|已公开手段|重叠与差异|','|---|---|---|---|']
    for num,q,loc,method,gap in notes['patents']:
        lines.append(f'|[{num}](https://patents.google.com/patent/{num}/zh) · {q}|{loc}|{method}|{gap}|')
    lines += ['', '## 3. 下一轮候选方案与证伪实验','',
        '初始方案只按扰动幅度选日。若一次替换使误差从 0.2 变成 0.5，即使输出变化很大，收益仍为 −0.3（示意）。因此把比较单位改为同一窗口内的成对预测。','',
        '1. **同相位替换**。将 96 小时拆成四天。每次只替换一天，用其余三天同小时、同通道的中位数作参照，排除被替换日。冻结 PULSE 权重，原输入与四个变体共推理五次。现有 probe.py 包含被替换日，正式实验需修正。',
        '2. **延迟标注**。按时间划分基模训练、校准、验证、测试四段。只在未来 96 小时标签全部到达后计算每一天的收益 Δ = MAE(原预测, 真值) − MAE(替换预测, 真值)。窗口不得跨段。以当时可见的预测变化、周期偏差、替换位置为输入拟合收益。',
        '3. **拒绝替换**。用验证段确定收益阈值。测试时仅当最大估计收益高于非负阈值才采用对应预测，否则保留原预测。禁止用测试真值挑选日期。','',
        '对照原模型、固定替换、最大敏感度选择、收益选择。保持权重和窗口一致，分别在干净输入、单日传感器偏移、真实负荷突变下统计 MAE、MSE、误替换率和推理时间。若最大敏感度法表现相当，或误替换明显增加，就需重新评估收益校准的价值。','',
        '目前的核读片段不足以确认有单篇文献同时公开全部步骤，也不足以认定专利新颖性或创造性。首要反例是把各输入变体看作多个专家，再用已有误差选择器加权。应补查同模型测试时增强选择、成对损失差学习、预测拒绝机制、专利同族及完整独立权利要求。','',
        '## 4. 自动检索轨迹','',
        '每个主题先查一轮，若同时含主题词和预测或时序词的不同标题少于 3 个，再换同义检索式。Crossref 每式取前 12 条后按文献类型过滤。','',
        '|轮次|时间|来源与检索式|保留记录|主题命中或状态|','|---|---|---|---:|---|']
    for i,e in enumerate(data['events'],1):
        lines.append(f"|{i}|{e['at']}|{e['source']} · {e['query']}|{e.get('count','—')}|{e.get('error',e.get('hits','定向读取'))}|")
    lines.extend(['']+[e['reason'] for e in data['events'] if 'reason' in e])
    for p in data['papers']:
        if p not in current:
            lines.append(f"- 暂不纳入：[{clean(p['title'])}]({p['url']})（{p['year']}），需核实首次公开时间。")
    lines += ['', '## 5. 待核读队列','',
              '按标题中命中的主题数 × 2，再为 forecast 和 time series 各加 1 分。分数只决定阅读顺序。','',
              '|分数|标题|年份|检索轮次|','|---:|---|---|---|']
    for p in papers:
        if any(p['title']==entry[0]['title'] for entry in reviewed):
            continue
        lines.append(f"|{p['score']}|[{clean(p['title'])}]({p['url']})|{p['year']}|{','.join(map(str,p['events']))}|")
    return '\n'.join(lines)+'\n'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--offline',action='store_true')
    args = parser.parse_args()
    data = read(CACHE) if args.offline else collect(read(HERE/'plan.json'))
    if not any(e.get('count') for e in data['events'] if e['source']=='Crossref'):
        raise SystemExit('Crossref unavailable. Use --offline. Previous files retained.')
    contents = generate(data,read(HERE/'review.json'),HERE/'patents')
    if not args.offline:
        CACHE.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    (ROOT/'相关进展综述.md').write_text(contents,encoding='utf8')
    print('Generated review:',len(data['papers']),'records')


if __name__ == '__main__':
    main()
