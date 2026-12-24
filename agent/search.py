"""Bounded research loop. Network access only on explicit live runs."""
import datetime as dt
import json
import re
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / 'agent'
CACHE = HERE / 'snapshot.json'


def key(title):
    return re.sub(r'[\W_]+', '', title.casefold())


def joint(title):
    return bool(re.search('counterfactual|perturbation|replacement|augmentation|occlusion',title,re.I)
                and re.search('selection|gain|loss|risk|weighting|error',title,re.I))


def collect(plan, previous=None):
    import requests
    from bs4 import BeautifulSoup
    from time import sleep

    papers, events = [], []
    def retrieve(source, q):
        event = dict(source=source, query=q, at=dt.datetime.now().astimezone().isoformat(timespec='seconds'))
        events.append(event)
        try:
            if source == 'arXiv':
                url = 'https://arxiv.org/abs/' + q
                resp = requests.get(url, timeout=12)
                resp.raise_for_status()
                soup = BeautifulSoup(resp.content, 'html.parser')
                title = soup.select_one('meta[name=citation_title]')['content']
                year = soup.select_one('meta[name=citation_date]')['content'][:4]
                rows = [(title, year, url)]
            else:
                resp = requests.get('https://api.crossref.org/works', params={
                    'query.title': q, 'rows': 12, 'select': 'title,DOI,published,type'}, timeout=15)
                resp.raise_for_status()
                rows = [(' '.join(i['title'][0].split()), str(i['published']['date-parts'][0][0]),
                         'https://doi.org/' + quote(i['DOI'], safe='/:-._'))
                        for i in resp.json()['message']['items'] if i.get('title') and i.get('published')
                        and i['type'] in ('journal-article','proceedings-article','posted-content','book-chapter')]
            event['count'] = len(rows)
            return rows
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as error:
            event['error'] = str(getattr(getattr(error,'response',None),'status_code',type(error).__name__))
            return []

    def record(rows, topic):
        for title, year, url in rows:
            papers.append(dict(title=title, year=year, url=url, topic=topic, event=len(events)))

    if previous:
        papers.extend(previous['papers'])
        events.extend(previous['events'])
    for seed in ([] if previous else plan['seed']):
        record(retrieve('arXiv',seed),'种子')
        sleep(3.1)
    for topic, query, alternative, pattern in ([] if previous else plan['topics']):
        for q in [query, alternative]:
            rows = retrieve('Crossref',q)
            record(rows,topic)
            hits = {key(t) for t,_,_ in rows if re.search(pattern,t,re.I) and re.search('forecast|time.series',t,re.I)}
            events[-1]['hits'] = len(hits)
            if len(hits) >= 3 or events[-1].get('error') == '429':
                break
            sleep(1)
        sleep(1)
    if not any(joint(p['title']) for p in papers):
        record(retrieve('Crossref','test time augmentation selection for time series forecasting'),'追查增强选择')
        events[-1]['reason'] = '没有标题同时出现干预词与收益或选择词，追加测试时增强检索'
    return dict(plan=plan, events=events, papers=papers)


def rank(rows, plan):
    seen, groups = {}, {}
    for p in rows:
        name = key(p['title'])
        url = p['url'].casefold()
        group = seen.get(name) or seen.get(url) or name
        seen[name] = seen[url] = group
        groups.setdefault(group, dict(p, events=[]))['events'].append(p['event'])
    for p in groups.values():
        title = p['title'].lower()
        p['tags'] = [topic for topic,_,_,rx in plan['topics'][:3] if re.search(rx,title)]
        p['score'] = 2*len(p['tags']) + int('forecast' in title) + int(bool(re.search('time.series',title)))
    return sorted(groups.values(),key=lambda p:(-p['score'],p['title']))


if __name__ == '__main__':
    data = collect(json.loads((HERE/'plan.json').read_text(encoding='utf8')))
    print([(e.get('count'),e.get('error')) for e in data['events']])
    if not any(e.get('count') for e in data['events'] if e['source']=='Crossref'):
        raise SystemExit('Crossref unavailable. Existing snapshot preserved.')
    CACHE.write_text(json.dumps(data, ensure_ascii=False, indent=2),encoding='utf8')
