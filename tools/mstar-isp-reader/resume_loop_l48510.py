#!/usr/bin/env python3
"""Auto-resuming TV 25Q32 writer via MStar ISP (0x49) + SERDB (0x59). NEVER sends 0x24.
On ISP loss: re-enter MSTAR, SERDB halt (0x37, 0x35), clear SR, retry the sector. Loops until all sectors match,
then final verify twice. If ISP cannot be re-entered quickly, keeps polling (armed) for a power cycle."""
import serial,time,sys,hashlib,argparse
ap=argparse.ArgumentParser(); ap.add_argument('--from',dest='start',default='0')
ap.add_argument('--port',default='/dev/ttyACM0'); ap.add_argument('--khz',type=int,default=100)
ap.add_argument('--arm',type=int,default=3600)
ap.add_argument('--img',required=True); ap.add_argument('--sha256',default=None)
ap.add_argument('--preflight',action='store_true')
a=ap.parse_args()
IMG=a.img
CH=64; PAGE=256; SEC=4096; NSEC=1024
img=open(IMG,'rb').read(); assert len(img)==4*1024*1024
def log(*x): print(time.strftime('%H:%M:%S'),*x,flush=True)
_h=hashlib.sha256(img).hexdigest(); log('image',IMG,'sha256',_h)
if a.sha256 and _h!=a.sha256: log('RESULT FAIL image sha256 mismatch'); sys.exit(5)
s=serial.Serial(a.port,115200,timeout=3); time.sleep(0.4); s.reset_input_buffer()
def cmd(c,t=8):
    p=c.split()
    if p and p[0] in ('W','X') and len(p)>=3 and p[2][:2].lower()=='24':
        log('GUARD: refusing to send 0x24 command:',c); log('RESULT FAIL guard_0x24'); sys.exit(9)
    if '$' in c: log('GUARD: refusing ascii 0x24'); sys.exit(9)
    s.write((c+'\n').encode()); end=time.time()+t
    while time.time()<end:
        l=s.readline().decode('ascii','replace').strip()
        if l.startswith(('PONG','OK','ERR','D ','SCAN','ACK','LEVELS')): return l
    return 'TIMEOUT'
def rdid():
    cmd('W 49 109f'); r=cmd('X 49 3 11'); cmd('W 49 12'); return r
def rdsr():
    cmd('W 49 1005'); r=cmd('X 49 1 11'); cmd('W 49 12'); return r
def wait_wip(timeout=5.0):
    t=time.time()
    while time.time()-t<timeout:
        r=rdsr()
        if r.startswith('D ') and len(r)>=4:
            sr=int(r[2:4],16)
            if (sr&1)==0: return sr
        time.sleep(0.005)
    return None
def read_chunk(addr,n=CH):
    for _ in range(3):
        l=cmd('F %06x %d'%(addr,n),6)
        if l.startswith('D ') and len(l)==2+2*n: return bytes.fromhex(l[2:])
    return None
drops=[]; last_up=time.time()
def halt_and_unprotect():
    log('SERDB',cmd('W 59 5345524442'),'stop',cmd('W 59 37'),'enBus',cmd('W 59 35'))
    time.sleep(0.1)
    cmd('W 49 1006'); cmd('W 49 12'); cmd('W 49 100100'); cmd('W 49 12')
    sr=wait_wip(); log('SR after clear',hex(sr) if sr is not None else None)
    return sr is not None and not (sr&0x1c)
def enter(timeout):
    t0=time.time(); announced=False
    while time.time()-t0<timeout:
        cmd('W 49 12')
        if cmd('A 49',1).endswith('yes'):
            cmd('W 49 4d53544152'); time.sleep(0.05)
            if rdid()=='D ef4016':
                log('ISP up after %.1fs'%(time.time()-t0))
                if halt_and_unprotect(): return True
        if not announced and time.time()-t0>60:
            log('STATUS NEED_POWER_CYCLE - ISP not re-entered in 60s; still polling (armed)'); announced=True
        time.sleep(0.02)
    return False
def ensure_isp():
    global last_up
    if rdid()=='D ef4016': return True
    drops.append(time.time()-last_up); log('ISP lost after %.0fs up; re-entering'%drops[-1])
    ok=enter(a.arm); last_up=time.time(); return ok
def sector_ok(base):
    for o in range(0,SEC,CH):
        d=read_chunk(base+o)
        if d is None or d!=img[base+o:base+o+CH]: return False
    return True
def write_sector(base):
    cmd('W 49 1006'); cmd('W 49 12'); cmd('W 49 10'+('20%06x'%base)); cmd('W 49 12')
    if wait_wip(3.0) is None: return False
    for o in range(0,SEC,PAGE):
        d=img[base+o:base+o+PAGE]
        if d==b'\xff'*PAGE: continue
        cmd('W 49 1006'); cmd('W 49 12'); cmd('W 49 10'+('02%06x'%(base+o))+d.hex()); cmd('W 49 12')
        if wait_wip(1.0) is None: return False
    return sector_ok(base)
log(cmd('P'), cmd('C%d'%a.khz))
if a.preflight:
    cmd('W 49 12'); ack=cmd('A 49',1); log('ACK49',ack)
    if ack.endswith('yes'):
        cmd('W 49 4d53544152'); time.sleep(0.05)
    r=rdid(); log('PREFLIGHT RDID',r,'RDSR',rdsr())
    sys.exit(0 if r=='D ef4016' else 4)
if not enter(a.arm): log('RESULT NO_ISP'); log('FAIL no ISP'); sys.exit(3)
last_up=time.time()
start=int(a.start,16)
def pass_write(lo):
    bad=[]
    T0=time.time()
    for base in range(lo,len(img),SEC):
        if (base//SEC)%32==0:
            el=time.time()-T0; done=base-lo
            log('progress %06x %.1f%% elapsed %ds rate %.1f KiB/s'%(base,100*base/len(img),el,(done/1024/el) if el>0 else 0))
        for attempt in range(8):
            if sector_ok(base): break
            if write_sector(base): log('wrote %06x  %.1f%%'%(base,100*(base+SEC)/len(img))) if (base//SEC)%16==0 else None; break
            if not ensure_isp(): log('RESULT ISP_LOST_NEED_POWER_CYCLE at %06x'%base); log('FAIL ISP lost at %06x'%base); sys.exit(2)
        else:
            bad.append(base); log('FAIL %06x'%base)
    return bad
bad=pass_write(start)
for rnd in range(0 if (start>=0x3ff000 and not bad) else 5):
    log('write pass done, bad',len(bad),[hex(x) for x in bad[:20]])
    # full scan from 0 to catch anything missed
    mm=[]
    for base in range(0,len(img),SEC):
        ok=sector_ok(base)
        if not ok:
            if not ensure_isp(): log('RESULT ISP_LOST_NEED_POWER_CYCLE in scan'); log('FAIL ISP lost in scan'); sys.exit(2)
            ok=sector_ok(base) or write_sector(base) or (ensure_isp() and write_sector(base))
        if not ok: mm.append(base)
        if (base//SEC)%128==0: log('scan %.0f%%'%(100*base/len(img)))
    bad=mm
    if not bad: break
log('final verify pass1/2...')
res=[]
for p in (1,2):
    mm=[]
    for base in range(0,len(img),SEC):
        if not sector_ok(base):
            ensure_isp()
            if not sector_ok(base): mm.append(base)
    res.append(mm); log('verify pass',p,'mismatch',len(mm),[hex(x) for x in mm[:30]])
log('drops (s up before loss):',[round(x) for x in drops])
log('RESULT FINAL verify1=%d verify2=%d  NO 0x24 sent'%(len(res[0]),len(res[1])))
log('DONE OK - flash matches image in both verify passes' if not res[0] and not res[1] else 'FAIL - verify mismatches remain')
