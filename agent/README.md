# R-PULSE 文献检索 Agent

从仓库根目录执行，推荐 Python 3.10 及以上。演示时先离线复现提交版本，联网刷新会更新 snapshot.json 和根目录综述。需要保留修改时先提交，核读意见写在 review.json。

~~~bash
python -m agent.main --offline
python -m unittest agent.test_agent -v
python -m pip install -r agent/requirements.txt
python -m agent.main
~~~

这是一个规则驱动的检索循环，无需模型密钥。plan.json 指定 arXiv 编号、主题、查询及备选词。search.py 读取种子论文元数据，查询 Crossref，根据命中数决定是否换词。若没有标题同时覆盖干预与收益选择，就追加测试时增强检索。每一轮的时间、状态和结果保存在 [snapshot.json](snapshot.json)，event 从 1 起计。按规范化标题或 DOI 合并，记录来源轮次，按主题排序。接口失败记录错误，Crossref 全部失败时保留原快照。

main.py 将元数据与 [核读卡片](review.json) 按 arXiv 编号或 DOI 联结，导入公布站 Markdown，生成[综述](../相关进展综述.md)。专题专利和技术论证来自预先核读的资料与项目专用模板。新增论文先进入候选队列，需阅读后再补卡片。标题命中分不代表技术覆盖程度。

近一年补查由 `recent.py` 负责：以 `2025-12-30` 至 `2026-12-30` 为硬日期窗口，按 17 个 arXiv 检索式和 16 个 OpenAlex 检索式抓取元数据，按 arXiv 编号、DOI（含 10.48550/arxiv 前缀）和规范化标题去重，结果固化在 [recent_snapshot.json](recent_snapshot.json)。`--extend` 仅运行新增检索式，`--retry-failed` 只补跑失败查询，`--dedup-only` 离线重新合并，`--offline` 只读不联网。人工核读的主题归纳与重叠判断写在 [recent_review.json](recent_review.json)，全量 1365 条记录导出到 [recent_catalogue.csv](recent_catalogue.csv)；main.py 据此生成综述第 6 节，离线复现结果完全一致。

专利数据通过[国家知识产权局公布站](https://epub.cnipa.gov.cn/)高级检索单独取得。查询字段为发明摘要，检索式、日期和分页见 [两次导出](patents/)。补查时将同结构 SEARCH-*.md 放入 patents/，核实后更新 review.json 中的失败记录及权利要求定位，再离线生成。程序不自动刷新专利库。未进行全球专利穷举，也未作授权判断。

答辩可依次展示检索计划、快照中触发追加检索的 reason、综述中两类重叠技术、放弃单一敏感度指标的原因，以及后续证伪实验。
