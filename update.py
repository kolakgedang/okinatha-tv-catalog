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
 'aj':('UCNye-wNBqNL5ZzHSJj3l8Bg',r'^[\s🔴●🟢]*(?:watch\s+)?al jazeera english\s*[-–|:]?\s*(?:live|livestream)(?:\s*[-–|:].*)?$|24\s*/\s*7'),
 'dw':('UCknLrEdhRCp1aegoMqRaCZg',r'dw news livestream|24\s*/\s*7'),
 'cna':('UC83jt4dlz1Gjl58fzQrrKZg',r'24\s*/\s*7|24.hour'),
 'france24':('UCQfwfsi5VrQ8yKZ-UWmAEFg',r'24\s*/\s*7|france 24 english.*live'),
}

# Additional official broadcaster accounts. Handles are resolved by the official API,
# with a channel-title check; no search by display name or arbitrary uploader.
EXTRA_YT = {
 'cnnid': ('UCKII0Ml9S5wneKbHswmUrIQ', r'CNN\s+Indonesia', r'(?:live\s+streaming\s+24\s*jam\s+CNN\s+Indonesia|CNN\s+Indonesia\s*[-–|:]?\s*live\s*(?:streaming\s*)?24\s*jam)'),
 'cnbcid': ('UCGN9JsnkvK05v2lnTI_-uGA', r'CNBC\s+Indonesia', r'(?:live\s+streaming\s+24\s*jam\s+CNBC\s+Indonesia|CNBC\s+Indonesia\s*[-–|:]?\s*live\s*(?:streaming\s*)?(?:24\s*jam|24\s*/\s*7)?)'),
 'inews': ('@officialinews', r'(?:official\s+)?iNews(?:\s+official)?', r'(?:iNews(?:\s+TV)?\s*[-–|:]?\s*live\s*streaming\s*24\s*jam|live\s*streaming\s*iNews(?:\s+TV)?\s*24\s*jam|live\s*streaming\s*24\s*jam\s*iNews(?:\s+TV)?)'),
 'metro': ('@metrotvnews', r'Metro\s*TV', r'(?:Metro\s*TV\s*[-–|:]?\s*live\s*streaming(?:\s*24\s*jam)?|live\s*streaming\s*24\s*jam\s*Metro\s*TV)'),
 'garuda': ('UCmXp0n4Oq8DGzjRZj3EvG4Q', r'Garuda\s*TV', r'(?:Garuda\s*TV\s*[-–|:]?\s*live\s*(?:streaming\s*)?24\s*jam|live\s*streaming\s*(?:24\s*jam\s*Garuda\s*TV|Garuda\s*TV\s*24\s*jam))'),
 'ntv': ('UCAMpZJJNQPZ6q7ZYKJV1igQ', r'(?:Nusantara\s*TV|NTV)', r'(?:Nusantara\s*TV\s*[-–|:]?\s*live\s*(?:streaming\s*)?24\s*jam|live\s*streaming\s*(?:24\s*jam\s*Nusantara\s*TV|Nusantara\s*TV\s*24\s*jam))'),
 'bloomberg': ('UCIALMKvObZNtJ6AmdCLP7Lg', r'Bloomberg\s+Television', r'(?:Bloomberg\s+(?:Business\s+News|Television|TV)\s*[-–|:]?\s*live(?:\s*[-–|:]\s*24\s*/\s*7)?|live\s*[-–|:]?\s*Bloomberg\s+(?:Television|TV))'),
}
def full_tv_pattern(name):
    # Exact station name and explicit continuous stream; never match a show title.
    return rf'(?:{name}\s*[-–|:]?\s*live\s*(?:streaming\s*)?24\s*jam|live\s*streaming\s*(?:24\s*jam\s*{name}|{name}\s*24\s*jam)|{name}\s*[-–|:]?\s*live\s*TV)'
for _cid,_account,_title,_station in [
    ('rcti','UCE9-bV_MCGgLnH7v4HSApDg',r'(?:Official\s+RCTI|RCTI\s+Official)',r'RCTI'),
    ('sctv','@sctv_',r'SCTV(?:\s+.*)?',r'SCTV'),
    ('indosiar','UCYqOeAXJm8yV9sJ8Ud3cR7A',r'Indosiar',r'Indosiar'),
    ('mnctv','UC34xi8JB1AKSotPUKHywbaA',r'MNCTV\s+Official',r'MNC\s*TV'),
    ('gtv','@officialgtvid',r'(?:GTV\s+Official|Official\s*GTV(?:\s*ID)?)',r'GTV'),
    ('antv','UCD647QRWm5P34V34Aljt1cw',r'ANTV\s+Official',r'ANTV'),
    ('rtv','UCsV-avwwNbEYj1n-50Yc3Ww',r'Rajawali\s+Televisi\s*[-–|:]?\s*Langit\s*RTV',r'RTV'),
    ('transtv','@TRANSTVofficial',r'Trans\s*TV\s+Official',r'Trans\s*TV'),
    ('trans7','UC24_Z2L-8Ki183AI9zJJzNQ',r'Trans\s*7\s+Official',r'Trans\s*7'),
]:
    EXTRA_YT[_cid]=(_account,_title,full_tv_pattern(_station))

EXTRA_YT.update({'sctv': ('UC_vsErcsq56hOscPHkG-aVw', '(?:Surya Citra Televisi [(]SCTV[)]|SCTV|SCTV Official)', '(?:SCTV\\s*[-–|:]?\\s*live\\s*(?:streaming\\s*)?24\\s*jam|live\\s*streaming\\s*(?:24\\s*jam\\s*SCTV|SCTV\\s*24\\s*jam)|SCTV\\s*[-–|:]?\\s*live\\s*TV)'), 'antv': ('UCD647QRWm5P34V34Aljt1cw', '(?:ANTV Official|Official ANTV|ANTV)', '(?:ANTV\\s*[-–|:]?\\s*live\\s*(?:streaming\\s*)?24\\s*jam|live\\s*streaming\\s*(?:24\\s*jam\\s*ANTV|ANTV\\s*24\\s*jam)|ANTV\\s*[-–|:]?\\s*live\\s*TV)'), 'bbc': ('UC16niRr50-MSBwiO3YDb3RA', 'BBC News', '(?:Watch )?BBC News(?: Live)?'), 'tvriworld': ('UCR2p5aYh29pVfgh2xvtq8Nw', 'TVRI World', '(?:Live Streaming TVRI World|TVRI World Live(?: Streaming)?)')})
IDS['btv']=['BTV.id']
LOOKUP['btv.id']='btv'
EXTRA_YT['btv']=(
    'UCo6NXGgBiaXcvdF2vHXGB4A',
    r'BTV',
    r'(?:LIVE STREAMING BTV|BTV LIVE STREAMING)'
)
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

def region_ok(source, country='ID'):
    r=source.get('regionRestriction', {})
    return ('allowed' not in r or country in r['allowed']) and country not in r.get('blocked', [])

def youtube_source(v):
    source={'type':'youtube','url':'https://www.youtube.com/watch?v='+v['id'],'origin':'YouTube Data API'}
    r=v.get('contentDetails', {}).get('regionRestriction', {})
    if r: source['regionRestriction']=r
    return source

def rank_youtube(items):
    usable=[s for s in items if region_ok(s)]
    usable.sort(key=lambda s: bool(s.get('regionRestriction')))
    return usable[:3]+[s for s in items if not region_ok(s)][:3]

def youtube_live(channel,pattern):
    found=api('search',part='snippet',channelId=channel,type='video',eventType='live',videoEmbeddable='true',maxResults=10).get('items',[])
    ids=[i.get('id',{}).get('videoId','') for i in found if i.get('snippet',{}).get('channelId')==channel and re.search(pattern,i.get('snippet',{}).get('title',''),re.I)]
    ids=[v for v in ids if re.fullmatch(r'[A-Za-z0-9_-]{11}',v)]
    if not ids:return []
    out=[]
    for v in api('videos',part='snippet,status,liveStreamingDetails,contentDetails',id=','.join(ids)).get('items',[]):
        s=v.get('snippet',{}); st=v.get('status',{}); live=v.get('liveStreamingDetails',{})
        if v.get('id') in ids and s.get('channelId')==channel and s.get('liveBroadcastContent')=='live' and st.get('embeddable') is True and st.get('privacyStatus')=='public' and live.get('actualStartTime') and not live.get('actualEndTime'):
            out.append(youtube_source(v))
    return rank_youtube(out)

def resolve_account(account, expected_title):
    # Explicit account only. Reject unexpected title rather than risk mixing channels.
    selector={'forHandle':account} if account.startswith('@') else {'id':account}
    items=api('channels',part='snippet',**selector).get('items',[])
    if len(items)!=1: raise ValueError('account not found or ambiguous')
    item=items[0]; cid=item.get('id',''); title=item.get('snippet',{}).get('title','').strip()
    if not re.fullmatch(r'UC[A-Za-z0-9_-]{22}',cid) or not re.fullmatch(expected_title,title,re.I):
        raise ValueError('account identity mismatch')
    if not account.startswith('@') and cid!=account: raise ValueError('account ID mismatch')
    return cid

def clean_live_title(title):
    return title.strip().lstrip('🔴●🟢⚫️ ').strip()

def expanded_live(channel,pattern,known_sources=()):
    # Search the broadcaster's public live videos and recheck old IDs as a backup.
    # Both paths must pass exact title, identity, public/live/embeddable verification.
    found=api('search',part='snippet',channelId=channel,type='video',eventType='live',videoEmbeddable='true',maxResults=25).get('items',[])
    ids=[i.get('id',{}).get('videoId','') for i in found if i.get('snippet',{}).get('channelId')==channel and re.fullmatch(pattern,clean_live_title(i.get('snippet',{}).get('title','')),re.I)]
    for source in known_sources:
        if source.get('type')!='youtube': continue
        u=urllib.parse.urlsplit(source.get('url',''))
        if u.hostname=='www.youtube.com' and u.path=='/watch':
            ids.extend(urllib.parse.parse_qs(u.query).get('v',[]))
    ids=list(dict.fromkeys(v for v in ids if re.fullmatch(r'[A-Za-z0-9_-]{11}',v)))[:50]
    if not ids:return []
    out=[]
    for v in api('videos',part='snippet,status,liveStreamingDetails,contentDetails',id=','.join(ids)).get('items',[]):
        sn=v.get('snippet',{}); st=v.get('status',{}); live=v.get('liveStreamingDetails',{})
        if (v.get('id') in ids and sn.get('channelId')==channel and re.fullmatch(pattern,clean_live_title(sn.get('title','')),re.I)
            and sn.get('liveBroadcastContent')=='live' and st.get('embeddable') is True and st.get('privacyStatus')=='public' and live.get('actualStartTime') and not live.get('actualEndTime')):
            out.append(youtube_source(v))
    return rank_youtube(out)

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
        print('IPTV candidate:',cid,origin,'PASS' if ok else 'FAIL')
        if ok:verified.setdefault(cid,[]).append({'type':'hls','url':url,'origin':origin})
    for c in data['channels']:
        cid=c['id']; old=prev.get(cid,{}).get('sources',[])
        static=c['sources']; native=verified.get(cid,[])
        # Preserve last published discovery if BOTH official feeds failed; do not call it fresh.
        if not any(k in feeds for k in ('atlas','nexonic')):native=[s for s in old if s.get('origin','').startswith(('atlas','nexonic'))]
        old_regional=prev.get(cid,{}).get('regional_sources',[])
        youtube=yt_updates.get(cid,[s for s in old+old_regional if s.get('origin')=='YouTube Data API'] or [s for s in static if s['type']=='youtube'])
        regional=[s for s in youtube if not region_ok(s)]
        if regional: c['regional_sources']=regional
        youtube=[s for s in youtube if region_ok(s)]
        tail=[s for s in static if s['type']!='youtube']
        combined=[];seen=set()
        for s in native+youtube+tail:
            if s['url'] not in seen:combined.append(s);seen.add(s['url'])
        c['sources']=combined[:12]
    return data, len(verified), sum(len(v) for v in verified.values())

def search_due(index, hour):
    return index % 4 == hour // 6

def known_video_ids(sources):
    ids=[]
    for source in sources:
        if source.get('type')!='youtube':
            continue
        u=urllib.parse.urlsplit(source.get('url',''))
        if u.hostname=='www.youtube.com' and u.path=='/watch':
            ids.extend(urllib.parse.parse_qs(u.query).get('v',[]))
    return list(dict.fromkeys(v for v in ids if re.fullmatch(r'[A-Za-z0-9_-]{11}',v)))[:50]

def recheck_known(channel,pattern,sources,strict=False):
    ids=known_video_ids(sources)
    if not ids:
        return []
    out=[]
    for v in api('videos',part='snippet,status,liveStreamingDetails,contentDetails',id=','.join(ids)).get('items',[]):
        sn=v.get('snippet',{})
        st=v.get('status',{})
        live=v.get('liveStreamingDetails',{})
        title=clean_live_title(sn.get('title',''))
        match=re.fullmatch if strict else re.search
        if (v.get('id') in ids
            and sn.get('channelId')==channel
            and match(pattern,title,re.I)
            and sn.get('liveBroadcastContent')=='live'
            and st.get('embeddable') is True
            and st.get('privacyStatus')=='public'
            and live.get('actualStartTime')
            and not live.get('actualEndTime')):
            out.append(youtube_source(v))
    return rank_youtube(out)

def api_error(e):
    code=getattr(e,'code',None)
    reason=''
    if code and hasattr(e,'read'):
        try:
            body=json.loads(e.read())
            reason=body['error']['errors'][0]['reason']
            if not re.fullmatch(r'[A-Za-z0-9_]+',reason):
                reason=''
        except Exception:
            pass
    return ' '.join(str(x) for x in (type(e).__name__,code,reason) if x)

EXTRA_YT['cnnheadlines']=(
    'UCupvZG-5ko_eiXAupbDfxWw',
    'CNN',
    r'CNN\s+Headlines\s*:\s*24\s*/\s*7\s+Live\s+News'
)

def main():
    base=json.loads((ROOT/'base.json').read_text()); previous=json.loads((ROOT/'channels.json').read_text()); feeds={}
    for k,u in FEEDS.items():
        try:
            feeds[k]=atlas_candidates() if k=='atlas' else parse_m3u(get(u),k); print(k, len(feeds[k]),'matched candidates')
        except Exception as e:print(k,'unavailable:',type(e).__name__)
    yt={}
    if KEY:
        old_by={c['id']:c['sources']+c.get('regional_sources',[]) for c in previous['channels']}
        base_by={c['id']:c['sources'] for c in base['channels']}
        targets=[(cid,a,None,p,False) for cid,(a,p) in YT.items()]
        targets.extend((cid,a,t,p,True) for cid,(a,t,p) in EXTRA_YT.items())
        hour=datetime.now(timezone.utc).hour
        searches=0
        ordered=list(enumerate(targets))
        shift=datetime.now(timezone.utc).date().toordinal()%len(ordered)
        for index,(cid,account,title,pattern,strict) in ordered[shift:]+ordered[:shift]:
            known=old_by.get(cid,[])+base_by.get(cid,[])
            if cid=='cnnheadlines':
                known=known+[{
                    'type':'youtube',
                    'url':'https://www.youtube.com/watch?v=GotlA1KKWoo'
                }]
            if cid=='inews':
                known=known+[{
                    'type':'youtube',
                    'url':'https://www.youtube.com/watch?v=EvW79xg88xc'
                }]
            due=search_due(index,hour)
            if not known_video_ids(known) and not due:
                print(cid,'search deferred')
                continue
            try:
                channel=resolve_account(account,title) if strict else account
                checked=recheck_known(channel,pattern,known,strict)
                if known_video_ids(known):
                    yt[cid]=checked
                if any(region_ok(x) for x in checked):
                    yt[cid]=checked
                    mode='cached video rechecked'
                elif due and searches<6:
                    searches+=1
                    fresh=expanded_live(channel,pattern,known) if strict else youtube_live(channel,pattern)
                    unique={x['url']:x for x in checked+fresh}
                    yt[cid]=rank_youtube(list(unique.values()))
                    mode='new search'
                else:
                    if known_video_ids(known):
                        yt[cid]=checked
                    mode='search deferred'
                result=yt.get(cid,[])
                print(cid,sum(region_ok(x) for x in result),'eligible live videos',sum(not region_ok(x) for x in result),'regional only',mode)
            except Exception as e:
                print(cid,'YouTube refresh failed:',api_error(e))
        print('YouTube new searches:',searches,'/ 6')
    else:print('YouTube API key absent; keeping existing YouTube candidates')
    if not any(k in feeds for k in ('atlas','nexonic')) and not yt:raise SystemExit('No official feed or YouTube refresh succeeded; existing catalog retained')
    from source_health import prepare
    tracked_probe,save_health=prepare(
        feeds,previous,ROOT/'source_health.json',
        get,parse_m3u,FEEDS['atlas'],probe)
    data,n,count=merge(base,previous,feeds,yt,tracked_probe)
    save_health()
    data['updated_at']=datetime.now(timezone.utc).isoformat();data['runner_verified_channels']=n;data['runner_verified_sources']=count
    # Atomic replacement, and keep original station IDs / portal options.
    assert len(data['channels'])==len(base['channels']) and all(c['sources'] for c in data['channels'])
    tmp=ROOT/'channels.tmp';tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n');tmp.replace(ROOT/'channels.json')
    print('Runner video checks passed:',n,'channels /',count,'sources; device playback not guaranteed')
if __name__=='__main__':main()
