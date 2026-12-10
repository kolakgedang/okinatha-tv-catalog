import hashlib
import json
import time
import threading

PRIORITY = {'rcti','sctv','indosiar','transtv','trans7'}
COOLDOWN = 24 * 3600

def prepare(feeds, previous, path, get, parse,
            atlas_url, real_probe, now=None):

    now = int(time.time()) if now is None else now
    history = json.loads(path.read_text()) if path.exists() else {}
    lock = threading.Lock()

    discovered = dict(feeds)

    try:
        discovered['atlas_m3u'] = parse(
            get(atlas_url), 'atlas')
    except Exception as e:
        print('Atlas playlist:', type(e).__name__)

    def key(cid, url):
        return cid + ':' + hashlib.sha256(
            url.encode()).hexdigest()

    published = {
        s['url']
        for c in previous['channels']
        for s in c['sources']
    }

    approved = {}
    counts = {cid: 0 for cid in PRIORITY}

    for feed, items in discovered.items():
        for cid, url in set(items):
            k = key(cid, url)
            entry = history.setdefault(k, {
                'channel': cid,
                'failures': 0,
                'status': 'review_required',
                'feeds': []
            })

            entry['last_seen'] = now
            entry['feeds'] = sorted(set(
                entry['feeds'] + [feed]))

            if feed in ('atlas', 'nexonic'):
                approved.setdefault(url, set()).add(k)

            if cid in PRIORITY:
                counts[cid] += 1

    reviewed=set()
    for items in discovered.values():
        for cid,url in items:
            if cid not in PRIORITY:
                continue
            k=key(cid,url)
            if k in reviewed:
                continue
            reviewed.add(k)
            entry=history[k]
            if k in approved.get(url,set()):
                continue
            if entry.get('review_reported'):
                continue
            if entry.get('manual_observation'):
                print('Known manual failure:',cid,
                      entry['manual_observation'])
            else:
                print('Review candidate:',cid,
                      entry['feeds'],k[-12:])
            entry['review_reported']=True

    for cid, count in sorted(counts.items()):
        print('Priority discovery:', cid, count,
              'feed matches')

    def tracked_probe(url):
        keys = approved.get(url, set())

        with lock:
            quarantine = (
                bool(keys)
                and url not in published
                and all(
                    history[k]['channel'] in PRIORITY
                    and history[k]['failures'] >= 2
                    and now-history[k].get(
                        'last_checked', 0) < COOLDOWN
                    for k in keys
                )
            )

        if quarantine:
            print('IPTV quarantine:',
                  sorted(history[k]['channel'] for k in keys))
            return False

        ok = real_probe(url)

        with lock:
            for k in keys:
                entry = history[k]

                if entry.get('last_checked') != now:
                    entry['failures'] = (
                        0 if ok else entry['failures']+1
                    )

                entry['last_checked'] = now
                entry['status'] = 'pass' if ok else 'fail'

                if ok:
                    entry['last_success'] = now

        return ok

    def save():
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(
            history, indent=2, sort_keys=True)+'\n')
        tmp.replace(path)
        print('Source history saved:',
              len(history), 'records')

    return tracked_probe, save
