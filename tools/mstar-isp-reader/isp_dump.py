#!/usr/bin/env python3
"""Host driver for mstar-isp-reader (READ-ONLY). Usage:
  isp_dump.py [--port /dev/ttyACM0] [--out /home/tony/tv-isp-dump.bin] [--khz 50] [--wait 60] [--probe-only]
"""
import serial, time, sys, argparse, hashlib, os

ap = argparse.ArgumentParser()
ap.add_argument('--port', default='/dev/ttyACM0')
ap.add_argument('--out', default='/home/tony/tv-isp-dump.bin')
ap.add_argument('--khz', type=int, default=50)
ap.add_argument('--wait', type=int, default=60)
ap.add_argument('--size', type=int, default=4*1024*1024)
ap.add_argument('--chunk', type=int, default=256)
ap.add_argument('--probe-only', action='store_true')
a = ap.parse_args()

s = serial.Serial(a.port, 115200, timeout=3)
time.sleep(0.5); s.reset_input_buffer()

def cmd(c, timeout=5):
    s.write((c + '\n').encode())
    end = time.time() + timeout
    while time.time() < end:
        l = s.readline().decode('ascii', 'replace').strip()
        if not l: continue
        if l.startswith(('PONG','OK','ERR','D ','SCAN','ACK','LEVELS','READY')):
            if l.startswith('READY'): continue
            return l
    return 'TIMEOUT'

print(cmd('P'))
print(cmd('C%d' % a.khz))
print(cmd('L'))
t0 = time.time(); ok = False
while time.time() - t0 < a.wait:
    sc = cmd('S', 15); print(sc, flush=True)
    if ' 49' in sc.split('SCAN',1)[1] + ' ':
        ok = True; break
    time.sleep(3)
if not ok:
    print('RESULT: no ACK at 0x49 within %ds - TV not powered / not in standby / no ACK' % a.wait); sys.exit(2)

print('enter ISP:', cmd('W 49 4d53544152'))
time.sleep(0.1)
def rdid():
    r1 = cmd('W 49 109f'); r2 = cmd('X 49 3 11'); r3 = cmd('W 49 12')
    return r1, r2, r3
r = rdid(); print('RDID', r)
r2 = cmd('W 49 1005'); sr = cmd('X 49 1 11'); cmd('W 49 12'); print('RDSR', r2, sr)
jedec = r[1][2:] if r[1].startswith('D ') else None
print('JEDEC', jedec)
if a.probe_only or not jedec or jedec in ('ffffff', '000000'):
    print('exit ISP:', 'skipped (0x24 disabled)')
    sys.exit(0 if a.probe_only and jedec else 3)

def dump(path):
    h = hashlib.sha256(); t = time.time()
    with open(path, 'wb') as f:
        for addr in range(0, a.size, a.chunk):
            for tries in range(5):
                l = cmd('F %06x %d' % (addr, a.chunk), 10)
                if l.startswith('D ') and len(l) == 2 + 2*a.chunk: break
                time.sleep(0.05)
            else:
                raise SystemExit('read failed at 0x%06x: %s' % (addr, l))
            d = bytes.fromhex(l[2:]); f.write(d); h.update(d)
            if addr % 0x40000 == 0: print('  0x%06x  %.0fs' % (addr, time.time()-t), flush=True)
    return h.hexdigest()

h1 = dump(a.out); print('pass1 sha256', h1)
p2 = a.out + '.pass2'
h2 = dump(p2); print('pass2 sha256', h2)
print('exit ISP:', 'skipped (0x24 disabled)')
if h1 == h2:
    os.remove(p2); print('RESULT: OK, both passes identical', a.out, os.path.getsize(a.out), h1)
else:
    b1 = open(a.out,'rb').read(); b2 = open(p2,'rb').read()
    diff = [i for i in range(0, len(b1), 4096) if b1[i:i+4096] != b2[i:i+4096]]
    print('RESULT: MISMATCH in %d 4K blocks, first: %s' % (len(diff), [hex(x) for x in diff[:10]])); sys.exit(4)
