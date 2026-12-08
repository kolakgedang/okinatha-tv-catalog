import json, unittest
from unittest.mock import patch
from update import parse_m3u, merge, safe_hls, youtube_live, ROOT
class Tests(unittest.TestCase):
    def test_filter(self):
        raw='''#EXTM3U
#EXTINF:-1 tvg-id="TVRI.id",TVRI
https://tv.example/a.m3u8
#EXTINF:-1 tvg-id="TVRI.id" x-tier="community",TVRI
https://tv.example/b.m3u8
#EXTINF:-1 tvg-id="TVRI.id",TVRI
#EXTVLCOPT:http-referrer=https://x.example
https://tv.example/c.m3u8
#EXTINF:-1 tvg-id="TVRIWorld.id",TVRI World
https://tv.example/world.m3u8
'''
        self.assertEqual(parse_m3u(raw,'nexonic'),[('tvri','https://tv.example/a.m3u8'),('tvriworld','https://tv.example/world.m3u8')])
        self.assertFalse(safe_hls('https://tv.example/a.m3u8?token=x'))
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
