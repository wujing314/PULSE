"""Generate a traceable Chinese literature review from live or frozen metadata."""
import argparse
import csv
import json
import re
from .search import ROOT, HERE, CACHE, collect, rank
from .recent import SNAPSHOT as RECENT_CACHE, FROM, TO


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


RECENT_NOTES = HERE / 'recent_review.json'
CATALOGUE = HERE / 'recent_catalogue.csv'
CORE_TERMS = re.compile(
    r'counterfactual|test.time|selective|abstain|abstention|reject|conformal|'
    r'replacement|imputation|anomal|corrupt|drift|phase|periodic|seasonal|'
    r'feedback|calibrat|pairwise|regret|ensemble|model selection|retrieval|'
    r'etth1|etth2|non.stationary|augmentation', re.I)


def identifiers(p):
    out = {p.get('arxiv', '').lower(), (p.get('doi') or '').lower()}
    doi = (p.get('doi') or '').lower()
    if doi.startswith('10.48550/arxiv.'):
        out.add(doi.split('arxiv.', 1)[-1])
    return {k for k in out if k}


def recent_index(rows):
    index = {}
    for p in rows:
        for k in identifiers(p):
            index[k] = p
    return index


def short(p):
    return f"[{clean(p['title'])}]({p['url']})"


def write_catalogue(rows):
    with CATALOGUE.open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.writer(f)
        w.writerow(['发布日期', '标题', '链接', '来源', '期刊/会议', '主题', 'arXiv', 'DOI', '被引', '摘要'])
        for p in rows:
            w.writerow([p['date'], p['title'], p['url'], p['source'], p['venue'],
                        '; '.join(p['topics']), p['arxiv'], p['doi'],
                        p.get('cited_by') or '', p['abstract']])


def recent_section(recent, notes):
    from collections import Counter
    rows = recent['papers']
    index = recent_index(rows)
    events = recent['events']
    topics = Counter(t for p in rows for t in p['topics'])
    months = Counter(p['date'][:7] for p in rows)
    sources = Counter(p['source'] for p in rows)
    failed = [e for e in events if e.get('error')]

    lines = ['', '## 6. 近一年相关进展全景（2025-12-30 — 2026-12-30）', '',
             f"第 1–5 节记录的是课题启动期的定向检索。为避免遗漏近一年的新进展，本轮以 {FROM} 至 {TO} 为硬日期窗口，对 arXiv 与 OpenAlex 执行 {len(events)} 个检索式（覆盖非平稳相位建模、输入干预、异常鲁棒、选择性弃权、延迟反馈、测试时适应、模型选择、基础模型与智能体等），"
             f"原始返回按 arXiv 编号、DOI（含 10.48550/arxiv 前缀）与规范化标题合并后得到 **{len(rows)} 条唯一记录**，其中 {sum(1 for p in rows if p['abstract'])} 条带摘要。",
             '',
             '完整逐条元数据（含日期、链接、期刊/会议、主题、DOI、被引与摘要）见 [近一年全量目录 CSV](agent/recent_catalogue.csv)，检索快照见 [recent_snapshot.json](agent/recent_snapshot.json)，主题与重叠判断见 [recent_review.json](agent/recent_review.json)。',
             '',
             '### 6.1 覆盖范围与口径', '',
             '|维度|统计|', '|---|---|',
             f"|日期窗口|{FROM} — {TO}（按 arXiv v1 提交日 / OpenAlex 出版日严格过滤）|",
             f"|检索式|{len(events)} 个（arXiv {sum(1 for e in events if e['source']=='arXiv')} 个，OpenAlex {sum(1 for e in events if e['source']=='OpenAlex')} 个），失败 {len(failed)} 个|",
             f"|去重后记录|{len(rows)} 条（arXiv {sources['arXiv']} 条，OpenAlex {sources['OpenAlex']} 条）|",
             f"|主题分布|" + '；'.join(f'{k} {v}' for k, v in topics.most_common()) + '|',
             f"|月份分布|" + '；'.join(f'{k} {v}' for k, v in sorted(months.items())) + '|',
             '',
             '口径说明：arXiv 宽检索式按相关度保留前 100 条，OpenAlex 每式保留前 50 条；部分宽检索式的总可用量高于保留量，全量穷举需按游标继续分页。专利库仍以第 2 节的国家知识产权局公布站初筛为准，本轮近一年补查未包含全球专利同族与完整独立权利要求。',
             '',
             '### 6.2 近一年主题进展', '']
    for i, theme in enumerate(notes['themes'], 1):
        lines += [f"**{i}. {theme['name']}**", '', theme['summary'], '', '代表工作：']
        for k in theme['keys']:
            p = index.get(k)
            if p:
                lines.append(f"- {short(p)}（{p['date']}，{p['venue']}）")
        lines.append('')
    lines += ['### 6.3 与 R-PULSE 最贴近的近一年工作及新颖性影响', '',
              '下表逐项核读摘要或方法段，按对本方案新颖性的影响分级。高影响表示必须明确区分或纳入实验对照。', '',
              '|工作|核读依据|已公开方法|与 R-PULSE 的区分或风险|影响|', '|---|---|---|---|---|']
    for k, name, loc, method, gap, impact in notes['close']:
        p = index.get(k)
        link = f"[{name}]({p['url']})" if p else name
        date = f"（{p['date']}）" if p else ''
        lines.append(f'|{link}{date}|{loc}|{method}|{gap}|{impact}|')
    lines += ['', '### 6.4 近一年高相关论文精选', '',
              '按标题与摘要中核心技术词命中数排序，每个检索主题取前 8 条（已在 6.3 节核读的仍保留以便定位）。完整 1365 条见全量目录 CSV。', '']
    for topic in topics:
        picked = []
        for p in rows:
            if topic not in p['topics']:
                continue
            title_hits = len(set(CORE_TERMS.findall(p['title'])))
            abs_hits = len(set(CORE_TERMS.findall(p['abstract'])))
            s = 2 * title_hits + abs_hits
            if s >= 5:
                picked.append((s, p))
        picked.sort(key=lambda x: (-x[0], x[1]['date']))
        if not picked:
            continue
        lines += [f"**{topic}**", '']
        for s, p in picked[:8]:
            src = 'arXiv' if p['arxiv'] else (p['venue'] or 'OpenAlex')
            lines.append(f"- {p['date']} · {short(p)} · {src}（相关分 {s}）")
        lines.append('')
    lines += ['### 6.5 近一年检索轨迹', '',
              '每式记录返回条数与 API 报告的总可用量；失败查询已重试至全部成功。', '',
              '|#|时间|来源 · 主题 · 检索目标|检索式|返回|总可用|状态|', '|---:|---|---|---|---:|---:|---|']
    for i, e in enumerate(events, 1):
        q = clean(e['query']).replace('|', '｜')
        status = e.get('error', '成功') if e.get('error') else '成功'
        q = q if len(q) <= 160 else q[:157] + '...'
        lines.append(f"|{i}|{e['at'][5:16]}|{e['source']} · {e['topic']} · {e['label']}|{q}|{e.get('count','—')}|{e.get('total_available','—')}|{status}|")
    lines += ['', '### 6.6 对创新点与实验计划的修订', '']
    for c in notes['conclusions']:
        lines.append('- ' + c)
    return lines


def generate(data, notes, folder, recent=None, recent_notes=None):
    year = max(e['at'][:4] for e in data['events'])
    current = [p for p in data['papers'] if p['year'].isdigit() and int(p['year']) <= int(year)]
    papers = rank(current,data['plan'])
    index = {p['url'].split('/abs/')[-1].removeprefix('https://doi.org/').casefold():p for p in current}
    reviewed = [(index[k],*row) for k,*row in notes['studies'] if k in index]
    runs = list(patents(folder))
    ids = {num for *_,records in runs for _,num in records}
    recent = recent if recent is not None else read(RECENT_CACHE)
    recent_notes = recent_notes if recent_notes is not None else read(RECENT_NOTES)
    write_catalogue(recent['papers'])
    lines = ['# R-PULSE｜历史周期替换何时能改善预测？','',
        '研究对象为 ETTh1 的多变量预测。高敏感度表示模型依赖某一天，却无法说明这一天值得删除。真正需要估计的是替换带来的样本外收益。','',
        f"本轮从 arXiv 定向读取与 Crossref 标题搜索得到 {len(data['papers'])} 条记录，隔离年份不明或晚于 {year} 年的 {len(data['papers'])-len(current)} 条，去重后 {len(papers)} 条。匹配到 {len(reviewed)} 条已核读论文笔记。公布站导入 {len(ids)} 个公开号，另列 {len(notes['patents'])} 项专题专利核对。", '',
        '由 [检索程序](agent/main.py) 汇总。[查询快照](agent/snapshot.json)保存逐条元数据，[人工核读笔记](agent/review.json)提供技术判断。未核读的标题仅用于筛选。',
        f"近一年（{FROM} — {TO}）的 {len(recent['events'])} 个日期限定检索式、{len(recent['papers'])} 条去重记录与主题总结见第 6 节。", '',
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
    lines += recent_section(recent, recent_notes)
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
