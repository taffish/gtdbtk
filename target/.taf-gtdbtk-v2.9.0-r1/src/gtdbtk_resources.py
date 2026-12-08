#!/usr/bin/env python3
"""R232 preparation and shared host/image validation; no scientific code."""
import argparse
from contextlib import contextmanager
import ctypes
import fcntl
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import signal
import stat
import subprocess
import sys
import tarfile
import uuid

SCHEMA = 'taffish.gtdbtk.r232.v1'
MANIFEST, FILES, READY = 'taffish-resource.json', 'taffish-resource.files', 'taffish-resource.ready'
CONTROL = {MANIFEST, FILES, READY}
RESOURCE = dict(identity='R232/232.0', filename='gtdbtk_r232_data.tar.gz',
    url='https://data.gtdb.ecogenomic.org/releases/release232/232.0/auxillary_files/gtdbtk_package/full_package/gtdbtk_r232_data.tar.gz',
    md5='25a59e0352b1fd150c589f56559767d4', size=60806405195, unpack_budget=110*1024**3,
    license='CC-BY-SA-4.0', license_url='https://gtdb.ecogenomic.org/licenses')
CATCH = {signal.SIGINT, signal.SIGTERM, signal.SIGHUP}

def require(condition, message):
    if not condition:
        raise ValueError(message)

def identity(s):
    return s.st_dev, s.st_ino, stat.S_IFMT(s.st_mode)

def state(s):
    return identity(s), s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_nlink, s.st_mode

@contextmanager
def deferred():
    old = signal.pthread_sigmask(signal.SIG_BLOCK, CATCH)
    try: yield
    finally: signal.pthread_sigmask(signal.SIG_SETMASK, old)

class Directory:
    """Pin every physical parent; changes fail closed instead of following links."""
    def __init__(self, path):
        self.path = Path(os.path.abspath(path)); self.nodes = []
        self.fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
        try:
            for name in self.path.parts[1:]:
                parent = self.fd
                child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
                self.nodes.append((parent, name, identity(os.fstat(child))))
                self.fd = child
        except BaseException:
            self.close(); raise
    def check(self):
        for parent, name, ident in self.nodes:
            require(identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) == ident,
                    'resource parent/name changed; recovery data retained')
    def close(self):
        for fd in {self.fd} | {n[0] for n in self.nodes}: os.close(fd)
    def __enter__(self): return self
    def __exit__(self, *exc): self.close()

@contextmanager
def regular(parent, name, flags=os.O_RDONLY, mode=0o600):
    fd = os.open(name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, mode, dir_fd=parent)
    try:
        s = os.fstat(fd)
        require(stat.S_ISREG(s.st_mode) and s.st_nlink == 1, 'expected regular non-hardlinked file: '+name)
        yield fd
    finally: os.close(fd)

def digest_fd(fd, algorithm='sha256'):
    before = os.fstat(fd); os.lseek(fd, 0, os.SEEK_SET); h = hashlib.new(algorithm)
    for block in iter(lambda: os.read(fd, 4*1024*1024), b''): h.update(block)
    require(state(before) == state(os.fstat(fd)), 'file changed while hashing')
    return h.hexdigest()

def digest(path, algorithm='sha256'):
    path = Path(os.path.abspath(path))
    with Directory(path.parent) as parent, regular(parent.fd, path.name) as fd:
        result = digest_fd(fd, algorithm); parent.check(); return result

def names(fd):
    fresh = os.open('.', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
    try: return set(os.listdir(fresh))
    finally: os.close(fresh)

def safe_name(name):
    p = PurePosixPath(name)
    require(p.parts and not p.is_absolute() and '..' not in p.parts and
            all(re.fullmatch(r'[A-Za-z0-9_.+-]+', v) for v in p.parts), 'unsafe archive/inventory path: '+name)
    return p.parts

def read_file(parent, name, limit):
    with regular(parent, name) as fd:
        before = os.fstat(fd)
        require(before.st_size <= limit, 'oversized metadata: '+name)
        data = b''
        while len(data) <= limit:
            block = os.read(fd, min(1024*1024, limit+1-len(data)))
            if not block: break
            data += block
        require(state(before) == state(os.fstat(fd)) and
                identity(before) == identity(os.stat(name,dir_fd=parent,follow_symlinks=False)),
                'metadata changed while reading: '+name)
        return data

def strict_json(data):
    def pairs(items):
        result = {}
        for key,value in items:
            require(key not in result, 'duplicate JSON key: '+key); result[key] = value
        return result
    return json.loads(data, object_pairs_hook=pairs)

def inventory_fd(fd, full=True, prefix=''):
    before = state(os.fstat(fd)); entries = names(fd); result = {}
    require(not os.fstat(fd).st_mode & 0o022, 'resource directory is group/world writable')
    for name in sorted(entries):
        path = prefix+name; safe_name(path)
        s = os.stat(name,dir_fd=fd,follow_symlinks=False)
        require(not s.st_mode & 0o022, 'resource is group/world writable: '+path)
        if stat.S_ISDIR(s.st_mode):
            child = os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            try:
                require(identity(s)==identity(os.fstat(child)), 'directory replaced')
                result.update(inventory_fd(child, full, path+'/'))
            finally: os.close(child)
        else:
            with regular(fd,name) as file:
                require(identity(s)==identity(os.fstat(file)), 'file replaced')
                if path not in CONTROL:
                    result[path] = dict(size=s.st_size)
                    if full: result[path]['sha256'] = digest_fd(file)
                require(state(s)==state(os.fstat(file)), 'resource file changed: '+path)
        require(identity(s)==identity(os.stat(name,dir_fd=fd,follow_symlinks=False)), 'resource member replaced')
    require(entries==names(fd) and before==state(os.fstat(fd)), 'resource inventory changed')
    return result

def metadata_fd(fd):
    meta = os.open('metadata',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
    try: text = read_file(meta,'metadata.txt',4*1024*1024).decode()
    finally: os.close(meta)
    values = dict(line.strip().split('=',1) for line in text.splitlines() if '=' in line)
    require(values.get('VERSION_DATA')=='r232', 'expected R232 metadata')
    for key in ('RED_DIST_BAC_DICT','RED_DIST_ARC_DICT'):
        require(isinstance(strict_json(values[key]),dict), 'invalid RED metadata')

def verify_fd(fd, full=True, resource=None):
    resource = RESOURCE if resource is None else resource
    controls = {name:read_file(fd,name,32*1024*1024) for name in CONTROL}
    expected_ready = ' '.join(hashlib.sha256(controls[n]).hexdigest() for n in (MANIFEST,FILES))
    require(controls[READY].decode().strip()==expected_ready, 'ready/manifest/inventory checksum mismatch')
    record = strict_json(controls[MANIFEST])
    require(record['schema']==SCHEMA and record['resource']==resource, 'wrong fixed resource identity')
    require(isinstance(record['provenance'],dict) and isinstance(record['files'],dict) and record['files'],
            'empty/invalid resource inventory')
    for name,item in record['files'].items():
        safe_name(name)
        require(name not in CONTROL and isinstance(item,dict) and set(item)=={'size','sha256'} and
                type(item['size']) is int and item['size']>=0 and isinstance(item['sha256'],str) and
                re.fullmatch('[0-9a-f]{64}',item['sha256']), 'invalid manifest member: '+name)
    require(controls[FILES].decode()==''.join('%s %s\n'%(v['size'],k) for k,v in sorted(record['files'].items())),
            'inventory differs from manifest')
    expected = record['files'] if full else {k:dict(size=v['size']) for k,v in record['files'].items()}
    require(inventory_fd(fd,full)==expected, 'database content differs from fixed inventory')
    metadata_fd(fd)
    require(all(read_file(fd,n,32*1024*1024)==b for n,b in controls.items()), 'control files changed')
    return record

def verify(root, full=True, resource=None):
    with Directory(root) as directory:
        record=verify_fd(directory.fd,full,resource); directory.check(); return record

def rename_new(src, name, dst, target):
    # Linux-only installer: atomic no-replace, including an empty competing directory.
    rename = ctypes.CDLL(None,use_errno=True).renameat2
    rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
    rename.restype=ctypes.c_int
    if rename(src,os.fsencode(name),dst,os.fsencode(target),1):
        error=ctypes.get_errno(); raise OSError(error,os.strerror(error),target)

class OwnedTree:
    """Delete only nodes created here; retain changed/foreign nodes and diagnostics."""
    def __init__(self,parent):
        self.parent=parent; self.name='.r232.stage-'+uuid.uuid4().hex
        self.fd=None; self.created={}; self.promoted=False
        with deferred():
            os.mkdir(self.name,0o700,dir_fd=parent.fd)
            self.fd=os.open(self.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=parent.fd)
            self.ident=identity(os.fstat(self.fd))
    @contextmanager
    def at(self,parts):
        fd=os.dup(self.fd)
        try:
            for i,name in enumerate(parts):
                child=os.open(name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                os.close(fd);fd=child
                require(identity(os.fstat(fd))==self.created[tuple(parts[:i+1])], 'owned stage directory replaced')
            yield fd
        finally: os.close(fd)
    def mkdir(self,parts):
        for i,name in enumerate(parts):
            key=tuple(parts[:i+1])
            with self.at(parts[:i]) as parent:
                if key not in self.created:
                    with deferred():
                        os.mkdir(name,0o755,dir_fd=parent)
                        self.created[key]=identity(os.stat(name,dir_fd=parent,follow_symlinks=False))
                require(identity(os.stat(name,dir_fd=parent,follow_symlinks=False))==self.created[key],
                        'owned stage directory changed')
    def write(self,name,reader):
        parts=safe_name(name); self.mkdir(parts[:-1])
        with self.at(parts[:-1]) as parent:
            with deferred():
                fd=os.open(parts[-1],os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o644,dir_fd=parent)
                self.created[parts]=identity(os.fstat(fd))
            with os.fdopen(fd,'wb') as out:
                for block in iter(lambda:reader.read(4*1024*1024),b''): out.write(block)
                out.flush();os.fsync(out.fileno())
    def check(self):
        self.parent.check()
        require(identity(os.stat(self.name,dir_fd=self.parent.fd,follow_symlinks=False))==self.ident,
                'stage name changed; recovery data retained')
    def promote(self):
        self.check()
        with deferred():
            rename_new(self.parent.fd,self.name,self.parent.fd,'r232')
            self.promoted=True;os.fsync(self.parent.fd)
    def close(self):
        with deferred():
            try:
                if not self.promoted:
                    self.check(); problems=[]
                    for parts,ident in reversed(list(self.created.items())):
                        try:
                            with self.at(parts[:-1]) as parent:
                                require(identity(os.stat(parts[-1],dir_fd=parent,follow_symlinks=False))==ident,
                                        'owned node replaced; retained')
                                if ident[2]==stat.S_IFDIR: os.rmdir(parts[-1],dir_fd=parent)
                                else: os.unlink(parts[-1],dir_fd=parent)
                        except FileNotFoundError: pass
                        except (ValueError,OSError,KeyError) as exc: problems.append(str(exc))
                    try: os.rmdir(self.name,dir_fd=self.parent.fd)
                    except OSError as exc: problems.append(str(exc))
                    require(not problems, 'cleanup incomplete; recovery data retained: '+'; '.join(problems))
            finally:
                if self.fd is not None: os.close(self.fd);self.fd=None

def download(fd,resource):
    process=None
    try:
        with deferred():
            process=subprocess.Popen(['curl','--fail','--location','--proto','=https','--proto-redir','=https',
                '--connect-timeout','30','--speed-limit','1024','--speed-time','120','--retry','2',
                '--retry-delay','3','--continue-at','-','--output',f'/proc/self/fd/{fd}',resource['url']],
                pass_fds=(fd,),start_new_session=True)
        code=process.wait()
        require(code==0, 'download failed exit=%s; partial retained'%code)
    finally:
        if process is not None and process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL);process.wait(timeout=5)

@contextmanager
def obtain(resource,cache,source):
    blob=resource['md5']+'.tar.gz'; partial=resource['md5']+'.part'
    if blob not in names(cache.fd):
        require(source is None or partial not in names(cache.fd), 'partial retained; inspect/remove exact partial before local import')
        with regular(cache.fd,partial,os.O_RDWR|os.O_CREAT) as fd:
            s=os.fstat(fd)
            require(s.st_uid==os.geteuid() and stat.S_IMODE(s.st_mode)==0o600 and s.st_size<=resource['size'],
                    'unsafe/oversized partial retained')
            if source is not None:
                source=Path(os.path.abspath(source))
                with Directory(source.parent) as sd, regular(sd.fd,source.name) as sf:
                    before=state(os.fstat(sf))
                    for data in iter(lambda:os.read(sf,4*1024*1024),b''):
                        view=memoryview(data)
                        while view: view=view[os.write(fd,view):]
                    require(before==state(os.fstat(sf)), 'source changed during copy');sd.check()
            elif s.st_size < resource['size']: download(fd,resource)
            require(os.fstat(fd).st_size==resource['size'] and digest_fd(fd,'md5')==resource['md5'],
                    'archive size/MD5 mismatch; partial retained')
            cache.check()
            require(identity(s)==identity(os.stat(partial,dir_fd=cache.fd,follow_symlinks=False)), 'partial replaced')
            os.fsync(fd)
            with deferred(): rename_new(cache.fd,partial,cache.fd,blob);os.fsync(cache.fd)
    with regular(cache.fd,blob) as fd:
        require(os.fstat(fd).st_uid==os.geteuid() and stat.S_IMODE(os.fstat(fd).st_mode)==0o600,
                'completed cache must be private and owned')
        require(os.fstat(fd).st_size==resource['size'] and digest_fd(fd,'md5')==resource['md5'],
                'corrupt completed cache retained; inspect exact cache file')
        os.lseek(fd,0,os.SEEK_SET);yield fd
        cache.check()

def free_bytes(fd):
    s=os.fstatvfs(fd);return s.f_bavail*s.f_frsize

def unpack(fd,stage,reserve):
    print('stage=unpack verified archive',flush=True)
    os.lseek(fd,0,os.SEEK_SET)
    with os.fdopen(os.dup(fd),'rb') as stream, tarfile.open(fileobj=stream,mode='r:gz') as archive:
        members=archive.getmembers()
        require(free_bytes(stage.fd)>sum(m.size for m in members)+reserve,'insufficient extraction space')
        seen=set();tops=set()
        for member in members:
            parts=safe_name(member.name);tops.add(parts[0])
            require(parts[0] in ('release232','r232') and len(tops)==1, 'unexpected R232 archive root')
            require(member.isdir() or member.isfile(), 'archive link/device rejected: '+member.name)
            if len(parts)==1:
                require(member.isdir(),'invalid archive root');continue
            name='/'.join(parts[1:])
            require(name not in seen and name not in CONTROL, 'duplicate/reserved member: '+name);seen.add(name)
            if member.isdir(): stage.mkdir(parts[1:])
            else:
                with archive.extractfile(member) as inp: stage.write(name,inp)

def seal(stage,resource,provenance):
    import io
    metadata_fd(stage.fd)
    record=dict(schema=SCHEMA,resource=resource,provenance=provenance,files=inventory_fd(stage.fd))
    manifest=(json.dumps(record,sort_keys=True,indent=2)+'\n').encode()
    files=''.join('%s %s\n'%(v['size'],k) for k,v in sorted(record['files'].items())).encode()
    ready=(' '.join(hashlib.sha256(b).hexdigest() for b in (manifest,files))+'\n').encode()
    for name,data in [(MANIFEST,manifest),(FILES,files),(READY,ready)]: stage.write(name,io.BytesIO(data))
    os.fchmod(stage.fd,0o755);verify_fd(stage.fd,resource=resource)

def install(dbroot,source=None,resource=None,reserve=1024**3):
    resource=RESOURCE if resource is None else resource
    with Directory(dbroot) as parent:
        require(not os.fstat(parent.fd).st_mode & 0o022, 'installation parent must not be group/world writable')
        if 'r232' in names(parent.fd):
            verify(parent.path/'r232',resource=resource);parent.check()
            print('already fully verified: '+str(parent.path/'r232'));return parent.path/'r232'
        # Persistent flock inode: never unlink it; kernel releases on process exit.
        with regular(parent.fd,'.r232.lock',os.O_RDWR|os.O_CREAT) as lock:
            require(os.fstat(lock).st_uid==os.geteuid() and stat.S_IMODE(os.fstat(lock).st_mode)==0o600,'unsafe install lock')
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            if 'r232' in names(parent.fd):
                verify(parent.path/'r232',resource=resource);parent.check()
                print('already fully verified: '+str(parent.path/'r232'));return parent.path/'r232'
            with deferred():
                try: os.mkdir('.r232.cache',0o700,dir_fd=parent.fd)
                except FileExistsError: pass
            with Directory(parent.path/'.r232.cache') as cache:
                cs=os.fstat(cache.fd)
                require(cs.st_uid==os.geteuid() and stat.S_IMODE(cs.st_mode)==0o700,'cache must be owned private 0700')
                needed=0 if resource['md5']+'.tar.gz' in names(cache.fd) else resource['size']
                require(free_bytes(parent.fd)>needed+resource['unpack_budget']+reserve,'insufficient space: archive + unpack budget + reserve required')
                stage=None
                try:
                    with deferred(): stage=OwnedTree(parent)
                    with obtain(resource,cache,source) as blob:
                        unpack(blob,stage,reserve)
                        seal(stage,resource,dict(method='verified-archive',archive_sha256=digest_fd(blob)))
                    parent.check();cache.check();stage.promote()
                finally:
                    if stage is not None: stage.close()
    print('installed and verified: '+str(parent.path/'r232'));return parent.path/'r232'

def main():
    p=argparse.ArgumentParser(description='Install the fixed GTDB-Tk R232 reference package atomically. No overwrite or latest lookup.')
    p.add_argument('--db-root',type=Path,default=Path.cwd(),help='existing physical host-bound parent; final directory is DBROOT/r232')
    p.add_argument('--source-archive',type=Path,help='offline import of exact official archive (fixed MD5 and size)')
    p.add_argument('--dry-run',action='store_true');p.add_argument('--verify',action='store_true',help='full SHA256 audit of DBROOT/r232')
    p.add_argument('--verify-path',type=Path,help='full offline audit of an exact prepared root; root link resolved')
    p.add_argument('--quick-verify-path',type=Path,help='same identity/inventory/metadata checks, payload sizes only; used by auto-mount')
    a=p.parse_args()
    if a.dry_run:
        print(json.dumps(dict(resource=RESOURCE,destination=str(a.db_root/'r232'),reserve_bytes=1024**3,
            overwrite='never; install under a new parent and explicitly switch',
            recovery='retry reuses verified cache; partial retained; inspect/remove only a named corrupt partial',
            permissions='directories 0755, files 0644; physical install parent must not be group/world writable'),indent=2))
    elif a.verify or a.verify_path or a.quick_verify_path:
        root=(a.verify_path or a.quick_verify_path or a.db_root/'r232').resolve(strict=True)
        verify(root,full=not bool(a.quick_verify_path))
        if not a.quick_verify_path: print('fully verified R232: '+str(root))
    else:
        os.umask(0o022);install(a.db_root,a.source_archive)

def cli():
    def interrupted(signum,frame):
        try: os.write(2,b'gtdbtk-resources: interrupted; owned staging cleanup; download cache retained\n')
        except OSError: pass
        raise SystemExit(128+signum)
    for sig in CATCH: signal.signal(sig,interrupted)
    try: main()
    except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError,tarfile.TarError) as exc:
        messages=[];current=exc
        while current is not None:
            messages.append(str(current));current=current.__context__
        print('gtdbtk-resources: '+'; caused by: '.join(messages),file=sys.stderr);return 2
    return 0

if __name__=='__main__':
    sys.exit(cli())
