import asyncio, io, struct, time, sys, os
import hid
from PIL import Image, ImageDraw, ImageFont, ImageOps
from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
from winrt.windows.storage.streams import DataReader

def packet(offset, data):
    p=bytearray(1024)
    struct.pack_into('<BBHHBBI',p,0,0x22,4,0,len(data)+8,0x25,0,offset)
    p[12:12+len(data)]=data
    struct.pack_into('<H',p,2,sum(struct.unpack('<512H',p)) & 65535)
    return bytes(p)

def connect():
    for d in hid.enumerate(0x3710,0x2507):
        if d['usage_page']==0xff12 and d['usage']==2:
            h=hid.device(); h.open_path(d['path']); h.set_nonblocking(1); return h
    raise RuntimeError('XPAD LCD not found')

def send(h,img,old=None):
    raw=bytearray()
    for r,g,b in img.convert('RGB').getdata():
        raw.extend(struct.pack('<H',((r&248)<<8)|((g&252)<<3)|(b>>3)))
    for i in range(0,len(raw),1012):
        chunk=raw[i:i+1012]
        if old is None or chunk!=old[i:i+1012]:
            if h.write(packet(i,chunk))!=1024: raise OSError('Incomplete HID write')
            time.sleep(.002)
            for _ in range(4):
                if not h.read(1024): break
    return raw

def font(n,bold=False,text=''):
    """Select Japanese-capable Windows fonts for Japanese song metadata."""
    from functools import lru_cache
    # Check code points numerically to avoid escaped Unicode-range bugs.
    needs_cjk=any(
        (0x3000 <= ord(ch) <= 0x30FF)
        or (0x3400 <= ord(ch) <= 0x9FFF)
        or (0xF900 <= ord(ch) <= 0xFAFF)
        or (0xAC00 <= ord(ch) <= 0xD7AF)
        for ch in text
    )
    folder=os.path.join(os.environ.get('WINDIR','C:/Windows'),'Fonts')
    if needs_cjk:
        candidates=(
            'YuGothB.ttc','yugothb.ttc','meiryob.ttc',
            'YuGothR.ttc','yugothr.ttc','meiryo.ttc',
            'msgothic.ttc','msmincho.ttc',
            'NotoSansCJK-Regular.ttc','NotoSansJP-Regular.ttf'
        ) if bold else (
            'YuGothR.ttc','yugothr.ttc','meiryo.ttc',
            'msgothic.ttc','msmincho.ttc',
            'YuGothB.ttc','yugothb.ttc','meiryob.ttc',
            'NotoSansCJK-Regular.ttc','NotoSansJP-Regular.ttf'
        )
        candidates+=('segoeui.ttf',)
    else:
        candidates=('segoeuib.ttf','segoeui.ttf') if bold else ('segoeui.ttf',)
    for name in candidates:
        try:
            return ImageFont.truetype(os.path.join(folder,name),n)
        except OSError:
            continue
    return ImageFont.load_default(size=n)

def render(title,artist,album,art,pos,duration,playing,volume_level=None):
    im=Image.new('RGB',(240,135),'#101010'); d=ImageDraw.Draw(im)
    if art: im.paste(ImageOps.fit(art.convert('RGB'),(100,100)),(7,17))
    else: d.rectangle((7,17,106,116),fill='#242424'); d.text((42,48),'♫',font=font(30),fill='#1ed760')
    def line(s,y,n,color,bold=False):
        s=s or ''; f=font(n,bold,text=s)
        if d.textlength(s,font=f)>120:
            while s and d.textlength(s+'…',font=f)>120: s=s[:-1]
            s+='…'
        d.text((114,y),s,font=f,fill=color)
    line('SPOTIFY' if playing else 'SPOTIFY · PAUSED',15,10,'#1ed760',True)
    line(title,35,16,'white',True); line(artist,57,12,'#dddddd'); line(album,75,11,'#999999')
    d.rectangle((114,96,233,99),fill='#444444')
    if duration>0 and pos>0: d.rectangle((114,96,114+int(119*min(1,pos/duration)),99),fill='#1ed760')
    fmt=lambda s:f'{int(max(0,s))//60}:{int(max(0,s))%60:02d}'
    line(fmt(pos)+' / '+fmt(duration),105,10,'#aaaaaa')
    if volume_level is not None:
        # Briefly overlay the Spotify mixer volume on the LCD.
        d.rectangle((104,89,239,134),fill='#1c1c1c')
        d.text((112,91),f'Spotify {volume_level}%',font=font(12,True),fill='#ffffff')
        d.rectangle((112,116,232,122),fill='#444444')
        if volume_level>0:
            d.rectangle((112,116,112+round(120*volume_level/100),122),fill='#1ed760')
    return im

async def artwork(ref):
    if not ref: return None
    stream=await ref.open_read_async(); reader=DataReader(stream)
    try:
        n=await reader.load_async(min(stream.size,10_000_000)); buf=bytearray(n); reader.read_bytes(buf)
        return Image.open(io.BytesIO(buf)).convert('RGB')
    finally: reader.close(); stream.close()

async def main():
    h=None; old=None; key=None; art=None; tick=0
    try:
        if '--test' in sys.argv:
            h=connect(); send(h,render('LCD test','XPAD Mini','USB connection',None,42,100,True)); print('Test frame sent. Check LCD.'); return
        manager=await Manager.request_async()
        while True:
            try:
                s=next((s for s in manager.get_sessions() if 'spotify' in s.source_app_user_model_id.lower()),None)
                if s:
                    p=await s.try_get_media_properties_async(); k=(p.title,p.artist,p.album_title)
                    if k!=key:
                        try: art=await artwork(p.thumbnail)
                        except Exception as e: print('Artwork unavailable:',e); art=None
                        key=k; print('Now playing:',*k)
                    t=s.get_timeline_properties(); playing=int(s.get_playback_info().playback_status)==4
                    pos=(t.position-t.start_time).total_seconds(); dur=(t.end_time-t.start_time).total_seconds()
                    if playing:
                        from datetime import datetime, timezone
                        pos+=max(0,(datetime.now(timezone.utc)-t.last_updated_time).total_seconds())
                    pos=min(pos,dur) if dur>0 else pos
                    img=render(*k,art,pos,dur,playing)
                else: img=render('No track','Open Spotify','',None,0,0,False); key=None
                if h is None: h=connect(); old=None
                old=send(h,img,None); tick+=1
            except Exception as e:
                print(type(e).__name__,e)
                if h: h.close(); h=None
                old=None; await asyncio.sleep(2)
            await asyncio.sleep(0.05)
    finally:
        if h: h.close()

if __name__=='__main__':
    try: asyncio.run(main())
    except KeyboardInterrupt: pass
