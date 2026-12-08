import json, unittest
from unittest.mock import patch
from update import parse_m3u, merge, safe_hls, youtube_live, atlas_candidates, station_id, ROOT
class Tests(unittest.TestCase):
    def test_filter(self):
        raw='''#EXTM3U
#EXTINF:-1 tvg-id="TVRI.id@SD" x-tier="official",TVRI
https://tv.example/a.m3u8
#EXTINF:-1 tvg-id="TVRI.id" x-tier="community",TVRI
https://tv.example/b.m3u8
#EXTINF:-1 tvg-id="TVRI.id@SD" x-tier="official",TVRI
#EXTVLCOPT:http-referrer=https://x.example
https://tv.example/c.m3u8
#EXTINF:-1 tvg-id="TVRI.id@HD",TVRI
https://tv.example/unknown.m3u8
#EXTINF:-1 tvg-id="TVRI.id@Regional" x-tier="official",TVRI
https://tv.example/regional.m3u8
#EXTINF:-1 tvg-id="TVRIWorld.id@HD" x-tier="official",TVRI World
https://tv.example/world.m3u8
'''
        self.assertEqual(parse_m3u(raw,'nexonic'),[('tvri','https://tv.example/a.m3u8'),('tvriworld','https://tv.example/world.m3u8')])
        self.assertFalse(safe_hls('https://tv.example/a.m3u8?token=x'))
    def test_feed_ids(self):
        self.assertEqual(station_id('ANTV.id@SD'),'antv')
        self.assertEqual(station_id('TVRIWorld.id@HD'),'tvriworld')
        self.assertIsNone(station_id('TVRI.id@Regional'))
        self.assertEqual(station_id('DW.de@English'),'dw')
    def test_atlas_api(self):
        doc={'type':'television','official':True,'iptv_org_id':'TVRI.id@HD','where_to_watch':{'streams':[
            {'url':'https://tv.example/ok.m3u8','official':True,'media_type':'hls','geo_blocked':False},
            {'url':'https://tv.example/blocked.m3u8','official':True,'media_type':'hls','geo_blocked':True},
            {'url':'https://tv.example/no.m3u8','official':False,'media_type':'hls'}]}}
        result={'channels':[{'id':'tvri-nasional-test','name':'TVRI Nasional','official':True}]}
        other={'channels':[{'id':'tvri-world-test','name':'TVRI World','official':True}]}
        with patch('update.IDS',{'tvri':['TVRI.id'],'tvriworld':['TVRIWorld.id']}), patch('update.get',side_effect=lambda url: json.dumps(other if 'q=TVRI+World' in url else result if '?' in url else doc)):
            self.assertEqual(atlas_candidates(),[('tvri','https://tv.example/ok.m3u8')])
    def test_nexonic_verified_tier(self):
        raw='#EXTM3U x-nexonic-playlist="Nexonic Verified (working in the last 48 h)"\n#EXTINF:-1 tvg-id="TVRI.id@HD",TVRI\nhttps://tv.example/official.m3u8\n#EXTINF:-1 tvg-id="TVRI.id@SD" x-tier="community",TVRI\nhttps://tv.example/community.m3u8\n#EXTINF:-1 tvg-id="TVRI.id@SD" x-tier="unknown",TVRI\nhttps://tv.example/unknown.m3u8\n'
        self.assertEqual(parse_m3u(raw,'nexonic'),[('tvri','https://tv.example/official.m3u8')])
        self.assertEqual(parse_m3u(raw.replace('Nexonic Verified (working in the last 48 h)','Unknown'),'nexonic'),[])
    def test_merge(self):
        base=json.loads((ROOT/'base.json').read_text()); a='https://tv.example/a.m3u8'; b='https://tv.example/b.m3u8'; c='https://tv.example/c.m3u8'
        d,n,count=merge(base,base,{'atlas':[('tvri',a),('tvri',b)],'iptvorg':[('fox',c),('tvri',a)]},{'kompas':[]},lambda url:url==a)
        by={x['id']:x for x in d['channels']};self.assertEqual((n,count),(1,1));self.assertEqual(by['tvri']['sources'][0]['url'],a);self.assertNotIn(b,[x['url'] for x in by['tvri']['sources']]);self.assertNotIn(c,[x['url'] for x in by['fox']['sources']]);self.assertFalse(any(x['type']=='youtube' for x in by['kompas']['sources']));self.assertEqual(len(by),50)
    def test_youtube(self):
        channel='official-channel'; live_id='abcdefghijk'; clip_id='12345678901'
        search={'items':[{'id':{'videoId':live_id},'snippet':{'channelId':channel,'title':'TV LIVE 24 JAM'}},{'id':{'videoId':clip_id},'snippet':{'channelId':channel,'title':'Breaking news event'}}]}
        videos={'items':[{'id':live_id,'snippet':{'channelId':channel,'liveBroadcastContent':'live'},'status':{'embeddable':True,'privacyStatus':'public'},'liveStreamingDetails':{'actualStartTime':'2026-12-08T01:00:00Z'}}]}
        with patch('update.api',side_effect=[search,videos]):
            self.assertEqual(youtube_live(channel,r'24 jam')[0]['url'],'https://www.youtube.com/watch?v='+live_id)
        videos['items'][0]['liveStreamingDetails']['actualEndTime']='2026-12-08T02:00:00Z'
        with patch('update.api',side_effect=[search,videos]):self.assertEqual(youtube_live(channel,r'24 jam'),[])
    def test_outage(self):
        base=json.loads((ROOT/'base.json').read_text());url='https://tv.example/a.m3u8';d,_,_=merge(base,base,{'atlas':[('tvri',url)]},{},lambda _:True)
        restored,_,_=merge(base,d,{}, {},lambda _:False)
        self.assertEqual(next(c for c in restored['channels'] if c['id']=='tvri')['sources'][0]['url'],url)
if __name__=='__main__':unittest.main()
