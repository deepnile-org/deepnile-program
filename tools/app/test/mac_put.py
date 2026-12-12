# DeepNile lab (round F3-M3a, 12 Dec 2026): the PC's half of tools/app/test/mac-take.pl (mac-prog.sh's words take and
# give): big files to the lab's Mac on the home network, and one tar back. Nothing is printed of the files but their
# names, sizes and the first 12 hex of their SHA-256.
#   python mac_put.py sums OUT.json FILE...    each file's size and SHA-256 into OUT.json; prints the words for
#                                              "prog run take PEER ..." (SIZE SHA40 a file) on its last line
#   python mac_put.py put HOST PORT SUMS.json  each file of SUMS.json to HOST (mac-take.pl take listening), one
#                                              connection a file, in the order written; a file whose size or modified
#                                              time changed since the sums is refused here (sum it again)
#   python mac_put.py get HOST PORT OUT        one file from mac-take.pl give, checked by its SHA-256, into OUT
#   python mac_put.py me HOST                  this PC's address toward HOST (the PEER the Mac's words take)
# The sending half is never closed before the answer (CLAUDE.md); the Mac reads exactly the size it was told.
import hashlib, json, os, socket, sys, time

CHUNK = 4 << 20


def line(s, limit=400):
    b = b''
    while len(b) < limit:
        c = s.recv(1)
        if not c: break
        if c == b'\n': return b.decode('ascii', 'replace')
        b += c
    return b.decode('ascii', 'replace')


def connect(host, port, wait):
    t0 = time.time()
    while True:
        try:
            s = socket.create_connection((host, port), timeout=10); s.settimeout(180); return s
        except OSError:
            if time.time() - t0 > wait: raise
            time.sleep(2)


def sums(out, files):
    rec = []
    for f in files:
        h = hashlib.sha256(); n = 0
        with open(f, 'rb') as fh:
            while True:
                b = fh.read(CHUNK)
                if not b: break
                h.update(b); n += len(b)
        st = os.stat(f)
        rec.append({'path': os.path.abspath(f), 'name': os.path.basename(f), 'size': n, 'mtime': st.st_mtime, 'sha256': h.hexdigest()})
        print('%s: %d bytes, SHA-256 %s...' % (rec[-1]['name'], n, rec[-1]['sha256'][:12]), flush=True)
    with open(out, 'w', encoding='utf-8') as fh: json.dump(rec, fh, indent=1)
    print(' '.join('%d %s' % (r['size'], r['sha256'][:40]) for r in rec), flush=True)


def put(host, port, sumfile):
    rec = json.load(open(sumfile, encoding='utf-8')); bad = 0
    for r in rec:
        st = os.stat(r['path'])
        if st.st_size != r['size'] or abs(st.st_mtime - r['mtime']) > 1:
            print('%s: changed since its sum: not sent' % r['name'], flush=True); bad += 1; continue
        s = connect(host, port, 180)
        try:
            s.sendall(('%s %d %s\n' % (r['name'], r['size'], r['sha256'])).encode('ascii'))
            a = line(s)
            if a.startswith('HAVE'): print('%s: on the Mac already' % r['name'], flush=True); continue
            if a != 'GO': print('%s: the Mac said %r' % (r['name'], a), flush=True); bad += 1; continue
            t0 = tm = time.time(); n = 0
            with open(r['path'], 'rb') as fh:
                while True:
                    b = fh.read(CHUNK)
                    if not b: break
                    s.sendall(b); n += len(b)
                    if time.time() - tm >= 60:
                        tm = time.time(); print('%s: %.1f of %.1f GB (%.0f MB/s)' % (r['name'], n / 1e9, r['size'] / 1e9, n / 1e6 / (tm - t0)), flush=True)
            a = line(s); dt = time.time() - t0
            print('%s: %d bytes in %.0f s (%.0f MB/s); the Mac said %s' % (r['name'], n, dt, n / 1e6 / max(dt, 1e-3), a), flush=True)
            if not a.startswith('OK'): bad += 1
        except OSError as e:
            print('%s: %s' % (r['name'], e), flush=True); bad += 1
        finally:
            s.close()
    print('put: %d of %d on the Mac' % (len(rec) - bad, len(rec)), flush=True)
    return 0 if bad == 0 else 3


def get(host, port, out):
    s = connect(host, port, 120)
    try:
        hd = line(s).split()
        if len(hd) != 2 or not hd[0].isdigit(): print('get: not a header'); return 3
        size, sha = int(hd[0]), hd[1]; h = hashlib.sha256(); n = 0
        with open(out + '.part', 'wb') as fh:
            while n < size:
                b = s.recv(min(CHUNK, size - n))
                if not b: break
                fh.write(b); h.update(b); n += len(b)
        if n == size and h.hexdigest() == sha:
            s.sendall(b'OK\n'); os.replace(out + '.part', out); print('get: %d bytes, its SHA-256 the one said' % n); return 0
        s.sendall(b'BAD\n'); os.remove(out + '.part'); print('get: BAD (%d of %d bytes)' % (n, size)); return 3
    finally:
        s.close()


def me(host):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect((host, 9)); print(s.getsockname()[0])
    finally:
        s.close()


if __name__ == '__main__':
    a = sys.argv[1:]
    if len(a) >= 3 and a[0] == 'sums': sums(a[1], a[2:])
    elif len(a) == 4 and a[0] == 'put': sys.exit(put(a[1], int(a[2]), a[3]))
    elif len(a) == 4 and a[0] == 'get': sys.exit(get(a[1], int(a[2]), a[3]))
    elif len(a) == 2 and a[0] == 'me': me(a[1])
    else: print(__doc__ or 'read the head of mac_put.py'); sys.exit(2)
