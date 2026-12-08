"""Scheduled catalog aggregator. No video hosting, bypass, or account credentials."""
import concurrent.futures, copy, json, os, pathlib, re, subprocess, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
ROOT=pathlib.Path(__file__).resolve().parent
FEEDS={
 'atlas':'https://broadcastatlas.com/official.m3u',
 'nexonic':'https://nexonic-technologies.github.io/nexonic-iptv/playlists/verified.m3u',
 'iptvorg':'https://iptv-org.github.io/iptv/countries/id.m3u',
}
# Explicit station/feed IDs only. Never match a similarly named channel by substring.
IDS={
 'rcti':['RCTI.id'],'sctv':['SCTV.id'],'indosiar':['Indosiar.id'],'mnctv':['MNCTV.id'],'gtv':['GTV.id'],'antv':['ANTV.id'],'rtv':['RTV.id'],'mdtv':['MDTV.id'],'moji':['Moji.id'],'vtv':['VTV.id'],'tvri':['TVRI.id','TVRINasional.id'],'tvriworld':['TVRIWorld.id'],'transtv':['TransTV.id'],'trans7':['Trans7.id'],'kompas':['KompasTV.id'],'metro':['MetroTV.id'],'tvone':['tvOne.id'],'inews':['iNews.id'],'cnnid':['CNNIndonesia.id'],'cnbcid':['CNBCIndonesia.id'],'garuda':['GarudaTV.id'],'ntv':['NusantaraTV.id'],'cnn':['CNNInternational.us'],'fox':['FoxNewsChannel.us'],'foxbusiness':['FoxBusinessNetwork.us'],'bbc':['BBCNews.uk'],'aj':['AlJazeeraEnglish.qa'],'cna':['CNA.sg'],'dw':['DWEnglish.de','DWNews.de'],'nhk':['NHKWorldJapan.jp'],'sky':['SkyNews.uk'],'euronews':['EuronewsEnglish.fr'],'abc':['ABCNewsLive.us'],'cbs':['CBSNews.us'],'nbc':['NBCNewsNOW.us'],'bloomberg':['BloombergTV.us'],'trt':['TRTWorld.tr'],'livenow':['LiveNOWfromFOX.us'],'france24':['France24English.fr'],'tvrisport':['TVRISport.id'],'tvrijateng':['TVRIJawaTengah.id'],'tvrijatim':['TVRIJawaTimur.id'],'tvrijakarta':['TVRIJakarta.id'],'tvriyogya':['TVRIYogyakarta.id'],'tvribali':['TVRIBali.id'],'ewtn':['EWTN.us'],'tvmu':['tvMu.id']}
# Feed variants describing quality only are equivalent; regional/language feeds are not.
IDS['dw'].append('DW.de@English')
LOOKUP={v.lower():k for k,vals in IDS.items() for v in vals}
def station_id(raw):
    return LOOKUP.get(re.sub(r'@(?:SD|HD|FHD|UHD|4K|8K)$','',raw.strip(),flags=re.I).lower())

# Verified broadcaster channel IDs; strict title selection avoids substituting clips/events for the TV feed.
YT={
 'kompas':('UC5BMIWZe9isJXLZZWPWvBlg',r'24\s*jam'),
 'tvone':('UCER4rvDnRBPr_ncYW4UCZjg',r'24\s*jam'),
 'aj':('UCNye-wNBqNL5ZzHSJj3l8Bg',r'^(?:watch\s+)?al jazeera english\s*[-–|:]?\s*(?:live|livestream)(?:\s*[-–|:].*)?$|24\s*/\s*7'),
 'dw':('UCknLrEdhRCp1aegoMqRaCZg',r'dw news livestream|24\s*/\s*7'),
 'cna':('UC83jt4dlz1Gjl58fzQrrKZg',r'24\s*/\s*7|24.hour'),
 'france24':('UCQfwfsi5VrQ8yKZ-UWmAEFg',r'24\s*/\s*7|france 24 english.*live'),
}
KEY=os.environ.get('YOUTUBE_API_KEY','').strip()
MAX=8*1024*1024

def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'OkinathaCatalog/0.3'})
    with urllib.request.urlopen(req,timeout=20) as r:
        if urllib.parse.urlsplit(r.geturl()).scheme!='https': raise ValueError('non-HTTPS redirect')
        raw=r.read(MAX+1)
    if len(raw)>MAX: raise ValueError('oversize')
    return raw.decode('utf-8-sig')

def safe_hls(url):
    try:
        p=urllib.parse.urlsplit(url)
        return p.scheme=='https' and p.hostname and not p.username and not p.password and not p.fragment and p.path.lower().endswith('.m3u8') and not p.query and not re.fullmatch(r'[\d.]+|.*:.*',p.hostname) and not p.hostname.endswith(('.local','.internal')) and p.hostname!='localhost'
    except ValueError: return False

def parse_m3u(raw,feed):
    if not raw.lstrip().startswith('#EXTM3U'): raise ValueError('not M3U')
    # The verified feed's official entries omit x-tier; all community entries are explicitly labelled.
    nexonic_verified = bool(re.search(r'x-nexonic-playlist="Nexonic Verified[^"]*"', raw.lstrip().splitlines()[0]))
    out=[]; attrs=None; blocked=False
    for line in raw.splitlines():
        line=line.strip()
        if line.startswith('#EXTINF:'):
            attrs=dict(re.findall(r'([\w-]+)="([^"]*)"',line));blocked=False
        elif line.startswith(('#EXTVLCOPT','#KODIPROP','#EXTHTTP')): blocked=True
        elif line and not line.startswith('#'):
            if attrs is not None and not blocked:
                cid=station_id(attrs.get('tvg-id',''))
                tier=attrs.get('x-tier','').lower()
                # Missing tier is official only in the documented Nexonic Verified feed.
                allowed_tier = tier=='official' or (nexonic_verified and 'x-tier' not in attrs)
                if cid and safe_hls(line) and (feed!='nexonic' or allowed_tier):
                    out.append((cid,line))
            attrs=None
    return out

def atlas_candidates():
    # Search by name, then resolve the returned slug; verify the exact station/feed ID on detail.
    # At most 2 requests per target to stay within the documented 120/minute budget.
    names={c['id']:c['name'] for c in json.loads((ROOT/'base.json').read_text())['channels']}
    def norm(text): return re.sub(r'[^a-z0-9]','',text.lower())
    def one(item):
        cid, aliases=item
        name=names.get(cid)
        if not name:return set(), 'missing', 0
        search='https://broadcastatlas.com/api/v1/channels?'+urllib.parse.urlencode({'q':name,'type':'television','official':'1','limit':20})
        try:
            doc=json.loads(get(search))
            if not isinstance(doc,dict) or not isinstance(doc.get('channels'),list): raise ValueError('invalid channel list')
            matches=[x for x in doc['channels'] if isinstance(x,dict) and x.get('official') is True and norm(x.get('name') or '')==norm(name) and isinstance(x.get('id'),str)]
            if len(matches)!=1:return set(), 'no exact match', 0
            detail=json.loads(get('https://broadcastatlas.com/api/v1/channels/'+urllib.parse.quote(matches[0]['id'],safe='')))
            if not isinstance(detail,dict): raise ValueError('invalid channel detail')
            if station_id(detail.get('iptv_org_id') or '')!=cid or detail.get('type')!='television' or detail.get('official') is not True:return set(),'identity or official mismatch',0
            streams=(detail.get('where_to_watch') or {}).get('streams',[])
            results={(cid,st['url']) for st in streams if st.get('official') is True and st.get('media_type')=='hls' and st.get('geo_blocked') is not True and safe_hls(st.get('url',''))}
            return results,'detail verified',0
        except urllib.error.HTTPError as e:
            return set(), 'HTTP '+str(e.code),1
        except Exception as e:
            return set(), type(e).__name__,1
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as ex:
        rows=list(ex.map(one, IDS.items()))
    from collections import Counter
    print('Atlas API outcomes:', dict(Counter(status for _,status,_ in rows)))
    if not any(err==0 and status!='missing' for _,status,err in rows):raise ValueError('Atlas API unavailable')
    return sorted(set().union(*(r for r,_,_ in rows)))

def probe(url):
    # Read real video packets, not only HTTP 200. No secrets passed to media subprocess.
    try:
        cmd=['ffprobe','-v','error','-rw_timeout','6000000','-protocol_whitelist','http,https,tcp,tls,crypto','-select_streams','v:0','-read_intervals','%+2','-show_entries','packet=size','-of','csv=p=0',url]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=18,env={k:v for k,v in os.environ.items() if k in ('PATH','LANG','LC_ALL','HOME')})
        return r.returncode==0 and any(x.strip().isdigit() and int(x.strip())>0 for x in r.stdout.splitlines())
    except (OSError,subprocess.TimeoutExpired): return False

def api(resource,**params):
    return json.loads(get('https://www.googleapis.com/youtube/v3/'+resource+'?'+urllib.parse.urlencode({**params,'key':KEY})))

def youtube_live(channel,pattern):
    found=api('search',part='snippet',channelId=channel,type='video',eventType='live',videoEmbeddable='true',maxResults=10).get('items',[])
    ids=[i.get('id',{}).get('videoId','') for i in found if i.get('snippet',{}).get('channelId')==channel and re.search(pattern,i.get('snippet',{}).get('title',''),re.I)]
    ids=[v for v in ids if re.fullmatch(r'[A-Za-z0-9_-]{11}',v)]
    if not ids:return []
    out=[]
    for v in api('videos',part='snippet,status,liveStreamingDetails',id=','.join(ids)).get('items',[]):
        s=v.get('snippet',{}); st=v.get('status',{}); live=v.get('liveStreamingDetails',{})
        if v.get('id') in ids and s.get('channelId')==channel and s.get('liveBroadcastContent')=='live' and st.get('embeddable') is True and st.get('privacyStatus')=='public' and live.get('actualStartTime') and not live.get('actualEndTime'):
            out.append({'type':'youtube','url':'https://www.youtube.com/watch?v='+v['id'],'origin':'YouTube Data API'})
    return out[:3]

def merge(base,previous,feeds,yt_updates,probe_fn):
    data=copy.deepcopy(base); prev={c['id']:c for c in previous['channels']}; pool={}
    official=set(feeds.get('atlas',[]))|set(feeds.get('nexonic',[]))
    community=set(feeds.get('iptvorg',[])) # corroboration only, never independent admission
    for cid,url in sorted(official):
        origin='+'.join(k for k in ('atlas','nexonic') if (cid,url) in feeds.get(k,[]))
        pool.setdefault(cid,[]).append((url,origin+('+iptvorg' if (cid,url) in community else '')))
    candidates=[(cid,u,o) for cid,items in pool.items() for u,o in sorted(items,key=lambda x:(-x[1].count('+'),x[0]))[:3]]
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
        good=list(ex.map(lambda item:probe_fn(item[1]),candidates))
    verified={}
    for (cid,url,origin),ok in zip(candidates,good):
        if ok:verified.setdefault(cid,[]).append({'type':'hls','url':url,'origin':origin})
    for c in data['channels']:
        cid=c['id']; old=prev.get(cid,{}).get('sources',[])
        static=c['sources']; native=verified.get(cid,[])
        # Preserve last published discovery if BOTH official feeds failed; do not call it fresh.
        if not any(k in feeds for k in ('atlas','nexonic')):native=[s for s in old if s.get('origin','').startswith(('atlas','nexonic'))]
        youtube=yt_updates.get(cid,[s for s in old if s.get('origin')=='YouTube Data API'] or [s for s in static if s['type']=='youtube'])
        tail=[s for s in static if s['type']!='youtube']
        combined=[];seen=set()
        for s in native+youtube+tail:
            if s['url'] not in seen:combined.append(s);seen.add(s['url'])
        c['sources']=combined[:12]
    return data, len(verified), sum(len(v) for v in verified.values())

def main():
    base=json.loads((ROOT/'base.json').read_text()); previous=json.loads((ROOT/'channels.json').read_text()); feeds={}
    for k,u in FEEDS.items():
        try:
            feeds[k]=atlas_candidates() if k=='atlas' else parse_m3u(get(u),k); print(k, len(feeds[k]),'matched candidates')
        except Exception as e:print(k,'unavailable:',type(e).__name__)
    yt={}
    if KEY:
        for cid,(channel,pattern) in YT.items():
            try:yt[cid]=youtube_live(channel,pattern);print(cid,len(yt[cid]),'eligible live videos')
            except Exception as e: print(cid,'YouTube refresh failed:',type(e).__name__)
    else:print('YouTube API key absent; keeping existing YouTube candidates')
    if not any(k in feeds for k in ('atlas','nexonic')) and not yt:raise SystemExit('No official feed or YouTube refresh succeeded; existing catalog retained')
    data,n,count=merge(base,previous,feeds,yt,probe)
    data['updated_at']=datetime.now(timezone.utc).isoformat();data['runner_verified_channels']=n;data['runner_verified_sources']=count
    # Atomic replacement, and keep original station IDs / portal options.
    assert len(data['channels'])==len(base['channels']) and all(c['sources'] for c in data['channels'])
    tmp=ROOT/'channels.tmp';tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n');tmp.replace(ROOT/'channels.json')
    print('Runner video checks passed:',n,'channels /',count,'sources; device playback not guaranteed')
if __name__=='__main__':main()
