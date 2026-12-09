import asyncio, threading, queue, sys, os, logging, ctypes, subprocess, time
from pathlib import Path
import tkinter as tk
from tkinter import ttk
import pystray
from PIL import Image, ImageDraw
import display
import startup as startup_task
import raw_mute
from ctypes import wintypes as W

ROOT=Path(__file__).resolve().parent
STARTUP=Path(os.environ['APPDATA'])/'Microsoft/Windows/Start Menu/Programs/Startup/XPAD Spotify.vbs'
logging.basicConfig(filename=str(ROOT/'xpad.log'),level=logging.INFO,format='%(asctime)s %(message)s')
mutex=ctypes.windll.kernel32.CreateMutexW(None,False,'Local\\XPADSpotifyCompanion')
if ctypes.windll.kernel32.GetLastError()==183:
    sys.exit(0)
commands=queue.Queue(); updates=queue.Queue(); enabled=threading.Event(); enabled.set(); stopping=threading.Event()

media_commands=queue.Queue(); spotify_active=threading.Event()
volume_target_available=threading.Event()
volume_feedback={'level': None, 'until': 0.0}
# WH_KEYBOARD_LL: route standard transport and volume keys to Spotify.
# Other keys pass through unchanged.
def keyboard_hook():
    u=ctypes.WinDLL('user32',use_last_error=True)
    k=ctypes.WinDLL('kernel32',use_last_error=True)
    LRESULT=ctypes.c_ssize_t
    PROC=ctypes.WINFUNCTYPE(LRESULT,ctypes.c_int,W.WPARAM,W.LPARAM)
    class Key(ctypes.Structure):
        _fields_=[('vkCode',W.DWORD),('scanCode',W.DWORD),('flags',W.DWORD),('time',W.DWORD),('extra',ctypes.c_size_t)]
    u.SetWindowsHookExW.argtypes=[ctypes.c_int,PROC,W.HINSTANCE,W.DWORD]; u.SetWindowsHookExW.restype=W.HANDLE
    u.CallNextHookEx.argtypes=[W.HANDLE,ctypes.c_int,W.WPARAM,W.LPARAM]; u.CallNextHookEx.restype=LRESULT
    u.UnhookWindowsHookEx.argtypes=[W.HANDLE]; u.UnhookWindowsHookEx.restype=W.BOOL
    u.PeekMessageW.argtypes=[ctypes.POINTER(W.MSG),W.HWND,W.UINT,W.UINT,W.UINT]; u.PeekMessageW.restype=W.BOOL
    k.GetModuleHandleW.argtypes=[W.LPCWSTR]; k.GetModuleHandleW.restype=W.HMODULE
    held=set(); mapping={0xB0:'next',0xB1:'previous',0xB3:'toggle'}; volume_keys={0xAF:1,0xAE:-1}
    @PROC
    def callback(code,msg,data):
        if code==0:
            key=ctypes.cast(data,ctypes.POINTER(Key)).contents.vkCode
            # Some XPAD knob presses emit HID consumer Mute as WM_APPCOMMAND,
            # which does not pass through WH_KEYBOARD_LL. A normal keyboard
            # mapping (F12 or F13) is reliably visible to this hook instead.
            if key in (0x7B,0x7C):  # F12 / F13: Spotify-only mute toggle
                active=enabled.is_set() and spotify_active.is_set() and volume_target_available.is_set() and not stopping.is_set()
                if msg in (0x101,0x105) and key in held:
                    held.discard(key)
                    return 1
                if msg in (0x100,0x104) and active:
                    if key not in held:
                        held.add(key)
                        logging.info('KNOB_MUTE_KEY_DOWN vk=0x%02X',key)
                        media_commands.put(('mute',None))
                    return 1
            if key==0xAD:  # VK_VOLUME_MUTE, mapped to knob press in Bibimbap
                active=enabled.is_set() and spotify_active.is_set() and volume_target_available.is_set() and not stopping.is_set()
                if msg in (0x100,0x104):
                    logging.info('MUTE_KEY_DOWN active=%s held=%s',active,key in held)
                    if active:
                        if key not in held:
                            held.add(key)
                            media_commands.put(('mute',None))
                        return 1
                if msg in (0x101,0x105):
                    logging.info('MUTE_KEY_UP held=%s',key in held)
                    if key in held:
                        held.discard(key)
                        return 1
            if key in volume_keys:
                active=enabled.is_set() and spotify_active.is_set() and volume_target_available.is_set() and not stopping.is_set()
                if msg in (0x100,0x104) and active:
                    media_commands.put(('volume',volume_keys[key]))
                    held.add(key)
                    return 1
                if msg in (0x101,0x105) and key in held:
                    held.discard(key)
                    return 1
            if key in mapping:
                if msg in (0x101,0x105) and key in held:
                    held.discard(key); return 1
                if msg in (0x100,0x104) and enabled.is_set() and spotify_active.is_set() and not stopping.is_set():
                    if key not in held:
                        held.add(key); media_commands.put(mapping[key])
                    return 1
        return u.CallNextHookEx(None,code,msg,data)
    hook=u.SetWindowsHookExW(13,callback,k.GetModuleHandleW(None),0)
    if not hook:
        logging.error('Media key hook failed: %s',ctypes.get_last_error()); return
    try:
        msg=W.MSG()
        while not stopping.is_set():
            while u.PeekMessageW(ctypes.byref(msg),None,0,0,1):
                u.TranslateMessage(ctypes.byref(msg)); u.DispatchMessageW(ctypes.byref(msg))
            stopping.wait(.01)
    finally: u.UnhookWindowsHookEx(hook)

def discard_media():
    spotify_active.clear()
    volume_target_available.clear()
    while True:
        try: media_commands.get_nowait()
        except queue.Empty: break

def spotify_audio_sessions():
    """Return only Windows mixer sessions belonging to Spotify.exe."""
    from pycaw.pycaw import AudioUtilities
    result=[]
    for audio in AudioUtilities.GetAllSessions():
        try:
            if audio.Process and audio.Process.name().lower() == 'spotify.exe':
                result.append(audio.SimpleAudioVolume)
        except Exception:
            continue
    return result

# Remember the previous Spotify mixer gain so knob-press mute works through
# the same SetMasterVolume path already used successfully by knob rotation.
spotify_mute_state={'muted':False,'previous_level':None}

def toggle_spotify_mute():
    sessions=spotify_audio_sessions()
    if not sessions:
        volume_target_available.clear()
        spotify_mute_state.update(muted=False,previous_level=None)
        return
    if spotify_mute_state['muted']:
        level=spotify_mute_state['previous_level']
        if level is None: level=0.5
        for session in sessions:
            session.SetMasterVolume(level,None)
        spotify_mute_state.update(muted=False,previous_level=None)
        logging.info('Spotify unmuted; restored volume %.0f%%',level*100)
    else:
        level=float(sessions[0].GetMasterVolume())
        for session in sessions:
            session.SetMasterVolume(0.0,None)
        spotify_mute_state.update(muted=True,previous_level=level)
        logging.info('Spotify muted; saved volume %.0f%%',level*100)
        level=0.0
    volume_feedback.update(level=round(level*100),until=time.monotonic()+1.8)

def adjust_spotify_volume(direction):
    sessions=spotify_audio_sessions()
    if not sessions:
        volume_target_available.clear()
        return
    # Turning the knob while muted restores sound at a new level.
    reference=(spotify_mute_state['previous_level']
               if spotify_mute_state['muted'] and spotify_mute_state['previous_level'] is not None
               else sessions[0].GetMasterVolume())
    level=max(0.0,min(1.0,reference+direction*0.02))
    spotify_mute_state.update(muted=False,previous_level=None)
    for session in sessions:
        session.SetMasterVolume(level,None)
    volume_feedback.update(level=round(level*100),until=time.monotonic()+1.8)

async def media_worker():
    # Core Audio's COM interfaces are used only on this dedicated thread.
    from comtypes import CoInitialize, CoUninitialize
    CoInitialize()
    last_probe=0.0
    try:
        await _media_worker_loop()
    finally:
        volume_target_available.clear()
        CoUninitialize()

async def _media_worker_loop():
    last_probe=0.0
    while not stopping.is_set():
        try:
            manager=await display.Manager.request_async()
            while not stopping.is_set():
                session=next((x for x in manager.get_sessions() if 'spotify' in x.source_app_user_model_id.lower()),None) if enabled.is_set() else None
                if session is None: discard_media()
                else:
                    spotify_active.set()
                    if time.monotonic()-last_probe>=0.8:
                        try:
                            if spotify_audio_sessions(): volume_target_available.set()
                            else: volume_target_available.clear()
                        except Exception:
                            volume_target_available.clear()
                            logging.exception('Volume mixer probe failed')
                        last_probe=time.monotonic()
                    while enabled.is_set() and not stopping.is_set():
                        try: cmd=media_commands.get_nowait()
                        except queue.Empty: break
                        try:
                            if isinstance(cmd,tuple):
                                if cmd[0]=='volume':
                                    adjust_spotify_volume(cmd[1]); continue
                                if cmd[0]=='mute':
                                    toggle_spotify_mute(); continue
                            method={'next':session.try_skip_next_async,'previous':session.try_skip_previous_async,'toggle':session.try_toggle_play_pause_async}[cmd]
                            if not await method(): logging.warning('Spotify rejected %s',cmd)
                        except Exception: logging.exception('Spotify media command failed')
                await asyncio.sleep(.15)
        except Exception:
            discard_media(); logging.exception('Media session error'); await asyncio.sleep(1)
    discard_media()

async def worker():
    while not stopping.is_set():
        if not enabled.is_set():
            updates.put('Paused — USB released'); await asyncio.sleep(.25); continue
        h=None
        try:
            manager=await display.Manager.request_async(); key=None; art=None
            while enabled.is_set() and not stopping.is_set():
                s=next((s for s in manager.get_sessions() if 'spotify' in s.source_app_user_model_id.lower()),None)
                if s:
                    p=await s.try_get_media_properties_async(); k=(p.title,p.artist,p.album_title)
                    if not p.title or int(s.get_playback_info().playback_status) in (0,1):
                        key=None; art=None
                        if h is not None:
                            h.close(); h=None
                        updates.put('Waiting for Spotify track — USB released')
                        await asyncio.sleep(1)
                        continue
                    if k!=key:
                        try: art=await display.artwork(p.thumbnail)
                        except Exception: art=None
                        key=k
                    t=s.get_timeline_properties(); playing=int(s.get_playback_info().playback_status)==4
                    pos=(t.position-t.start_time).total_seconds(); dur=(t.end_time-t.start_time).total_seconds()
                    if playing:
                        from datetime import datetime, timezone
                        pos+=max(0,(datetime.now(timezone.utc)-t.last_updated_time).total_seconds())
                    level=volume_feedback['level'] if time.monotonic()<volume_feedback['until'] else None
                    img=display.render(*k,art,min(pos,dur) if dur>0 else pos,dur,playing,volume_level=level)
                    status='Displaying: '+p.title
                else:
                    key=None; art=None
                    if h is not None:
                        h.close(); h=None
                    updates.put('Waiting for Spotify — USB released')
                    await asyncio.sleep(1)
                    continue
                if not enabled.is_set() or stopping.is_set(): break
                if h is None: h=display.connect()
                display.send(h,img,None); updates.put(status)
                await asyncio.sleep(.05)
        except Exception as e:
            logging.exception('Display error'); updates.put('Connection error: '+str(e))
        finally:
            if h is not None:
                try: h.close()
                except Exception: logging.exception('USB close failed')
        if enabled.is_set() and not stopping.is_set(): await asyncio.sleep(1)
    updates.put('Stopped')

def run_worker(): asyncio.run(worker())
thread=threading.Thread(target=run_worker,daemon=True); thread.start()
threading.Thread(target=keyboard_hook,daemon=True).start()
def raw_mute_press():
    # Detection does not suppress Windows' own master mute processing.
    if enabled.is_set() and spotify_active.is_set() and volume_target_available.is_set() and not stopping.is_set():
        media_commands.put(('mute',None))
raw_helper={'process':None}
def run_raw_mute():
    # Separate process owns Raw Input consumer-control registration.
    # Main GUI libraries must not be able to re-register this usage.
    import subprocess
    try:
        proc=subprocess.Popen(
            [sys.executable,'-u',str(ROOT/'raw_mute.py')],
            cwd=str(ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True, bufsize=1,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        raw_helper['process']=proc
        logging.info('XPAD_RAW_HELPER_STARTED pid=%s',proc.pid)
        for line in proc.stdout:
            message=line.strip()
            if message=='XPAD_MUTE':
                logging.info('XPAD_RAW_HELPER_MUTE_RECEIVED')
                raw_mute_press()
            elif message:
                logging.info('XPAD_RAW_HELPER: %s',message)
            if stopping.is_set(): break
        logging.warning('XPAD_RAW_HELPER_EXITED code=%s',proc.poll())
    except Exception:
        logging.exception('XPAD Raw Input helper failed')
    finally:
        proc=raw_helper.get('process')
        if proc is not None and proc.poll() is None:
            proc.terminate()
threading.Thread(target=run_raw_mute,daemon=True).start()
threading.Thread(target=lambda: asyncio.run(media_worker()),daemon=True).start()
root=tk.Tk(); root.title('XPAD Spotify'); root.geometry('460x245'); root.resizable(False,False)
frame=ttk.Frame(root,padding=22); frame.pack(fill='both',expand=True)
ttk.Label(frame,text='XPAD Spotify',font=('Segoe UI',22,'bold')).pack(anchor='w')
status=tk.StringVar(value='Connecting…'); ttk.Label(frame,textvariable=status,wraplength=410).pack(anchor='w',pady=(10,14))
buttons=ttk.Frame(frame); buttons.pack(fill='x')
def pause(): enabled.clear(); discard_media(); status.set('Pausing — waiting for USB release…')
def resume(): enabled.set(); status.set('Connecting…')
def toggle_startup():
    try:
        startup_task.set_enabled(not startup_task.exists())
    except Exception as e: status.set('Startup change failed: '+str(e))
    startup.set(startup_task.exists()); tray.update_menu()
def hide(): root.withdraw()
def show(): root.deiconify(); root.lift()
def update_from_github():
    script=ROOT/'Update.ps1'
    if not script.exists():
        status.set('Updater missing. Download the latest GitHub release once.')
        return
    try:
        subprocess.Popen(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass',
                          '-File',str(script),'-InstallDir',str(ROOT),
                          '-ParentPID',str(os.getpid())],
                         cwd=str(ROOT),creationflags=subprocess.CREATE_NO_WINDOW)
        quit_app()
    except Exception as e:
        logging.exception('Could not launch updater')
        status.set('Update failed to start: '+str(e))

def quit_app():
    enabled.clear(); discard_media(); stopping.set(); status.set('Stopping…'); root.withdraw(); tray.stop()
    proc=raw_helper.get('process')
    if proc is not None and proc.poll() is None:
        proc.terminate()
    def finish():
        if thread.is_alive(): root.after(100,finish)
        else: root.destroy()
    finish()
def test_mute():
    if not enabled.is_set():
        status.set('Resume XPAD Spotify before testing mute')
        return
    if not spotify_active.is_set() or not volume_target_available.is_set():
        status.set('Spotify mixer session not detected — play a song first')
        return
    logging.info('TEST_MUTE_BUTTON clicked')
    media_commands.put(('mute',None))
    status.set('Mute test sent — check Spotify and xpad.log')

ttk.Button(buttons,text='Pause display',command=pause).pack(side='left',padx=(0,8))
ttk.Button(buttons,text='Resume',command=resume).pack(side='left',padx=(0,8))
ttk.Button(buttons,text='Test mute',command=test_mute).pack(side='left')
startup=tk.BooleanVar(value=startup_task.exists()); ttk.Checkbutton(frame,text='Start with Windows',variable=startup,command=toggle_startup).pack(anchor='w',pady=12)
ttk.Label(frame,text='Close this window to keep running in the system tray.').pack(anchor='w')
root.protocol('WM_DELETE_WINDOW',hide)
icon=Image.new('RGB',(64,64),'#101010'); d=ImageDraw.Draw(icon); d.ellipse((5,5,59,59),fill='#1ed760')
for y in (23,32,41): d.arc((15,y-7,49,y+9),195,345,fill='#101010',width=4)
def action(name): return lambda *args: commands.put(name)
tray=pystray.Icon('XPADSpotify',icon,'XPAD Spotify',pystray.Menu(pystray.MenuItem('Open XPAD Spotify',action('show'),default=True),pystray.MenuItem('Pause display / release USB',action('pause')),pystray.MenuItem('Resume display',action('resume')),pystray.MenuItem('Start with Windows',action('startup'),checked=lambda item: startup_task.exists()),pystray.MenuItem('Update from GitHub',action('update')),pystray.MenuItem('Exit',action('exit'))))
tray.run_detached()
def poll():
    while not updates.empty(): status.set(updates.get())
    while not commands.empty():
        c=commands.get(); {'show':show,'pause':pause,'resume':resume,'startup':toggle_startup,'update':update_from_github,'exit':quit_app}[c]()
    if not stopping.is_set(): root.after(150,poll)
if '--hidden' in sys.argv: hide()
root.after(150,poll); root.mainloop()
