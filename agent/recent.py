"""Date-bounded literature sweep for the last year (arXiv + OpenAlex).

Live runs are explicit: `python -m agent.recent` refreshes recent_snapshot.json.
The review generator only reads the frozen snapshot, so reports stay reproducible.
"""
import argparse
import datetime as dt
import json
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote

from .search import HERE

FROM = "2025-12-30"
TO = "2026-12-30"
ARXIV_FROM = "202512300000"
ARXIV_TO = "202612302359"
SNAPSHOT = HERE / "recent_snapshot.json"
NS = {"a": "http://www.w3.org/2005/Atom", "o": "http://a9.com/-/spec/opensearch/1.1/"}

# Each query is (topic, short label, arXiv query body). The date window is appended.
ARXIV_QUERIES = [
    ("基线与非平稳", "PULSE 与相位演化", '(all:"non-stationary time series" OR all:"phase evolution" OR all:"phase amnesia" OR all:"ReVIN") AND (all:"forecasting" OR all:"PULSE")'),
    ("周期与季节建模", "周期/季节/循环模式", '(ti:"periodic" OR ti:"seasonal" OR ti:"cycle" OR ti:"phase") AND (ti:"forecasting" OR ti:"time series")'),
    ("输入干预与反事实", "反事实与测试时增强", '(all:"counterfactual" OR all:"test-time augmentation" OR all:"occlusion" OR all:"perturbation") AND (all:"forecasting" OR all:"time series")'),
    ("异常与鲁棒预测", "异常/传感器漂移/损坏输入", '(all:"anomaly" OR all:"outlier" OR all:"sensor drift" OR all:"corruption" OR all:"spurious") AND (all:"forecasting" OR all:"time series")'),
    ("缺失与替换", "插补/替换/历史窗口重构", '(all:"imputation" OR all:"replacement" OR all:"missing" OR all:"backfill") AND (all:"time series forecasting" OR all:"load forecasting")'),
    ("选择性与拒绝", "选择性预测/弃权/保形预测", '(all:"selective prediction" OR all:"abstention" OR all:"rejection" OR all:"conformal prediction") AND (all:"forecasting" OR all:"time series")'),
    ("反馈与校准", "延迟反馈/在线校准/遗憾", '(all:"delayed feedback" OR all:"online calibration" OR all:"error feedback" OR all:"pairwise loss" OR all:"regret") AND (all:"forecasting" OR all:"time series")'),
    ("测试时适应", "测试时适应/在线适应", '(all:"test-time adaptation" OR all:"test-time training" OR all:"online adaptation") AND (all:"forecasting" OR all:"time series")'),
    ("模型选择与组合", "动态集成/预测组合", '(all:"dynamic ensemble" OR all:"model selection" OR all:"forecast combination" OR all:"expert selection") AND (all:"time series forecasting" OR all:"forecasting")'),
    ("基础模型与智能体", "大模型/智能体预测", '(all:"foundation model" OR all:"large language model" OR all:"LLM agent") AND (all:"time series forecasting" OR all:"time series analysis")'),
    ("综述与基准", "综述/基准评测", '(ti:"survey" OR ti:"review" OR ti:"benchmark") AND (all:"time series forecasting" OR all:"non-stationary time series")'),
    ("长时序与多变量", "长时序/多变量预测", '(ti:"long-term" OR ti:"long-horizon" OR ti:"multivariate") AND (ti:"time series forecasting" OR ti:"forecasting")'),
    ("同相位替换", "同相位/中位数/相邻日替换", '(all:"same-phase" OR all:"same time of day" OR all:"seasonal median" OR all:"median replacement" OR all:"same-hour") AND (all:"forecasting" OR all:"time series")'),
    ("成对收益差", "反事实选择与成对误差差", '(all:"counterfactual" OR all:"input variant") AND (all:"forecast error" OR all:"prediction error") AND (all:"selection" OR all:"difference" OR all:"gain")'),
    ("PULSE 后续", "PULSE 与相位演化后续工作", '(all:"PULSE" OR all:"phase amnesia" OR all:"phase router") AND (all:"forecasting" OR all:"time series")'),
    ("ETTh1 干预", "ETTh1 与历史输入干预", '(all:"ETTh1" OR all:"ETTh2") AND (all:"anomaly" OR all:"corrupt" OR all:"perturb" OR all:"replacement" OR all:"imputation")'),
    ("拒绝选项", "预测拒绝与风险覆盖", '(all:"reject option" OR all:"selective forecasting" OR all:"risk-coverage") AND (all:"time series" OR all:"forecasting")'),
]

# OpenAlex covers journal/conference records that never appear on arXiv.
OPENALEX_QUERIES = [
    ("基线与非平稳", "非平稳时间序列预测", "non-stationary time series forecasting"),
    ("输入干预与反事实", "时间序列反事实预测", "counterfactual time series forecasting"),
    ("输入干预与反事实", "测试时增强与时间序列", "test-time augmentation time series forecasting"),
    ("异常与鲁棒预测", "异常值与鲁棒负荷预测", "anomaly robust time series load forecasting"),
    ("缺失与替换", "历史窗口插补与预测", "imputation missing values time series forecasting"),
    ("选择性与拒绝", "时间序列选择性预测与弃权", "selective prediction abstention time series forecasting"),
    ("选择性与拒绝", "时间序列保形预测", "conformal prediction time series forecasting"),
    ("反馈与校准", "预测误差反馈与在线校准", "forecast error feedback online calibration time series"),
    ("测试时适应", "时间序列测试时适应", "test-time adaptation time series forecasting"),
    ("周期与季节建模", "周期季节深度学习预测", "periodic seasonal deep learning time series forecasting"),
    ("模型选择与组合", "动态集成与模型选择", "dynamic ensemble model selection time series forecasting"),
    ("基础模型与智能体", "大模型与智能体时序预测", "large language model agent time series forecasting"),
    ("PULSE 后续", "PULSE 相位演化", "PULSE generative phase evolution non-stationary forecasting"),
    ("同相位替换", "同相位中位数替换", "seasonal median replacement anomaly time series forecasting"),
    ("成对收益差", "成对预测误差差选择", "pairwise forecast error difference input selection"),
    ("拒绝选项", "预测拒绝选项", "reject option selective forecasting time series"),
]


def norm(title):
    return re.sub(r"[\W_]+", "", title.casefold())


def clean(text):
    return " ".join((text or "").split())


def abstract_from_inverted(index):
    if not index:
        return ""
    positions = {}
    for word, slots in index.items():
        for slot in slots:
            positions[slot] = word
    return clean(" ".join(positions[i] for i in sorted(positions)))


def arxiv_fetch(query, max_results=100):
    import requests

    body = f"({query}) AND submittedDate:[{ARXIV_FROM} TO {ARXIV_TO}]"
    resp = requests.get(
        "https://export.arxiv.org/api/query",
        params={"search_query": body, "start": 0, "max_results": max_results,
                "sortBy": "relevance", "sortOrder": "descending"},
        timeout=45,
    )
    resp.raise_for_status()
    root = ET.fromstring(resp.content)
    total = int(root.findtext("o:totalResults", default="0", namespaces=NS))
    rows = []
    for entry in root.findall("a:entry", NS):
        title = clean(entry.findtext("a:title", default="", namespaces=NS))
        if not title or title == "Error":
            continue
        url = entry.findtext("a:id", default="", namespaces=NS).replace("http://", "https://")
        aid = url.rsplit("/abs/", 1)[-1].split("v")[0]
        published = entry.findtext("a:published", default="", namespaces=NS)[:10]
        rows.append(dict(
            title=title,
            date=published,
            year=published[:4],
            url="https://arxiv.org/abs/" + aid,
            arxiv=aid,
            doi="",
            source="arXiv",
            abstract=clean(entry.findtext("a:summary", default="", namespaces=NS)),
            authors=", ".join(a.findtext("a:name", default="", namespaces=NS)
                              for a in entry.findall("a:author", NS)[:4]),
            cited_by=None,
            venue="arXiv preprint",
        ))
    return total, rows


def openalex_fetch(search, per_page=50):
    import requests

    url = "https://api.openalex.org/works"
    params = {
        "filter": f"from_publication_date:{FROM},to_publication_date:{TO},title_and_abstract.search:{search}",
        "per-page": per_page,
        "sort": "relevance_score:desc",
        "select": "id,doi,title,publication_date,type,abstract_inverted_index,primary_location,cited_by_count,authorships",
    }
    resp = requests.get(url, params=params, timeout=45,
                        headers={"User-Agent": "R-PULSE-Research/1.0 (mailto:research@example.org)"})
    resp.raise_for_status()
    total = resp.json()["meta"]["count"]
    rows = []
    for item in resp.json()["results"]:
        title = clean(item.get("title") or "")
        if not title:
            continue
        date = (item.get("publication_date") or "")[:10]
        doi = (item.get("doi") or "").removeprefix("https://doi.org/")
        loc = item.get("primary_location") or {}
        src = loc.get("source") or {}
        authors = ", ".join((a.get("author") or {}).get("display_name", "")
                            for a in (item.get("authorships") or [])[:4])
        rows.append(dict(
            title=title,
            date=date,
            year=date[:4],
            url="https://doi.org/" + quote(doi, safe="/:-._") if doi else (item.get("id") or ""),
            arxiv="",
            doi=doi,
            source="OpenAlex",
            abstract=abstract_from_inverted(item.get("abstract_inverted_index")),
            authors=authors,
            cited_by=item.get("cited_by_count"),
            venue=clean(src.get("display_name") or "") or item.get("type", ""),
        ))
    return total, rows


def collect(previous=None):
    papers, events = [], []
    if previous:
        papers.extend(previous["papers"])
        events.extend(previous["events"])

    def run(topic, label, source, query, fn, *args):
        at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        event = dict(source=source, topic=topic, label=label, query=query, at=at)
        events.append(event)
        for attempt in range(3):
            try:
                total, rows = fn(*args)
                event["count"] = len(rows)
                event["total_available"] = total
                event.pop("error", None)
                for row in rows:
                    row["topic"] = topic
                    row["event"] = len(events)
                    papers.append(row)
                break
            except Exception as error:
                event["error"] = f"{type(error).__name__}: {str(error)[:140]}"
                time.sleep(2 * (attempt + 1))
        time.sleep(3.2 if source == "arXiv" else 1.5)

    for topic, label, body in ARXIV_QUERIES:
        run(topic, label, "arXiv", body, arxiv_fetch, body)
    for topic, label, search in OPENALEX_QUERIES:
        run(topic, label, "OpenAlex", search, openalex_fetch, search)

    return dict(window=[FROM, TO], generated_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"),
                events=events, papers=dedup(papers))


def dedup_key(p):
    if p.get("arxiv"):
        return p["arxiv"].lower()
    doi = (p.get("doi") or "").casefold()
    if doi.startswith("10.48550/arxiv."):
        return doi.split("arxiv.", 1)[-1]
    return ("doi:" + doi) if doi else norm(p["title"])


def dedup(papers):
    """Merge by arXiv id, DOI, or normalized title; keep the richest abstract."""
    merged = {}
    for p in papers:
        if not (FROM <= p["date"] <= TO):
            continue
        k = dedup_key(p)
        evs = p.get("events", [p.get("event", 0)])
        tops = p.get("topics", [p.get("topic", "")])
        old = merged.get(k)
        if old is None:
            merged[k] = dict(p, events=list(evs), topics=list(tops))
        else:
            for e in evs:
                if e not in old["events"]:
                    old["events"].append(e)
            for t in tops:
                if t not in old["topics"]:
                    old["topics"].append(t)
            if len(p["abstract"]) > len(old["abstract"]):
                old["abstract"] = p["abstract"]
            if not old["doi"] and p["doi"]:
                old["doi"] = p["doi"]
            if not old["arxiv"] and p["arxiv"]:
                old["arxiv"] = p["arxiv"]
                old["url"] = p["url"]
            if old["venue"] == "arXiv preprint" and p["venue"] not in ("", "arXiv preprint"):
                old["venue"] = p["venue"]
    return sorted(merged.values(), key=lambda p: (p["date"], p["title"]), reverse=True)


def retry_failed(data):
    """Re-run only queries that errored, keeping successful query events intact."""
    specs = {(src, lbl, q): (topic, fn, args)
             for topic, lbl, q, src, fn, args in [
                 (t, l, b, "arXiv", arxiv_fetch, (b,)) for t, l, b in ARXIV_QUERIES
             ] + [
                 (t, l, s, "OpenAlex", openalex_fetch, (s,)) for t, l, s in OPENALEX_QUERIES
             ]}
    extra = []
    for idx, event in enumerate(data["events"]):
        if not event.get("error"):
            continue
        spec = specs.get((event["source"], event["label"], event["query"]))
        if not spec:
            continue
        topic, fn, args = spec
        for attempt in range(3):
            try:
                total, rows = fn(*args)
                event["count"] = len(rows)
                event["total_available"] = total
                event.pop("error", None)
                for row in rows:
                    row["topic"] = topic
                    row["event"] = idx + 1
                    extra.append(row)
                break
            except Exception as error:
                event["error"] = f"{type(error).__name__}: {str(error)[:140]}"
                time.sleep(2 * (attempt + 1))
        time.sleep(1.5)
    data["papers"] = dedup(data["papers"] + extra)
    data["generated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    return data


def extend(data):
    """Run only query specs not present in the snapshot, keeping prior events intact."""
    known = {(e["source"], e["label"], e["query"]) for e in data["events"]}
    extra = []
    for topic, label, body in ARXIV_QUERIES:
        if ("arXiv", label, body) in known:
            continue
        event = dict(source="arXiv", topic=topic, label=label, query=body,
                     at=dt.datetime.now().astimezone().isoformat(timespec="seconds"))
        data["events"].append(event)
        for attempt in range(3):
            try:
                total, rows = arxiv_fetch(body)
                event["count"] = len(rows)
                event["total_available"] = total
                event.pop("error", None)
                for row in rows:
                    row["topic"] = topic
                    row["event"] = len(data["events"])
                    extra.append(row)
                break
            except Exception as error:
                event["error"] = f"{type(error).__name__}: {str(error)[:140]}"
                time.sleep(2 * (attempt + 1))
        time.sleep(3.2)
    for topic, label, search in OPENALEX_QUERIES:
        if ("OpenAlex", label, search) in known:
            continue
        event = dict(source="OpenAlex", topic=topic, label=label, query=search,
                     at=dt.datetime.now().astimezone().isoformat(timespec="seconds"))
        data["events"].append(event)
        for attempt in range(3):
            try:
                total, rows = openalex_fetch(search)
                event["count"] = len(rows)
                event["total_available"] = total
                event.pop("error", None)
                for row in rows:
                    row["topic"] = topic
                    row["event"] = len(data["events"])
                    extra.append(row)
                break
            except Exception as error:
                event["error"] = f"{type(error).__name__}: {str(error)[:140]}"
                time.sleep(2 * (attempt + 1))
        time.sleep(1.5)
    data["papers"] = dedup(data["papers"] + extra)
    data["generated_at"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    return data


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--extend", action="store_true")
    parser.add_argument("--dedup-only", action="store_true")
    args = parser.parse_args()
    if args.offline or args.dedup_only:
        data = json.loads(SNAPSHOT.read_text(encoding="utf8"))
        if args.dedup_only:
            data["papers"] = dedup(data["papers"])
            SNAPSHOT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    elif args.extend:
        data = extend(json.loads(SNAPSHOT.read_text(encoding="utf8")))
        SNAPSHOT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    elif args.retry_failed:
        data = retry_failed(json.loads(SNAPSHOT.read_text(encoding="utf8")))
        SNAPSHOT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    else:
        data = collect()
        if not any(e.get("count") for e in data["events"] if e["source"] == "arXiv"):
            raise SystemExit("arXiv unavailable; existing snapshot preserved.")
        SNAPSHOT.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8")
    print("Recent sweep:", len(data["papers"]), "unique records in", data["window"],
          "from", len(data["events"]), "queries")
    for e in data["events"]:
        if e.get("error"):
            print("  FAILED:", e["source"], e["label"], e["error"])


if __name__ == "__main__":
    main()
