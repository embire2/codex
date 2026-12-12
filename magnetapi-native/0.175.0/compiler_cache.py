"""Content-verified private, incremental Rust target snapshots for disposable Windows workers."""
from contextlib import contextmanager
from pathlib import Path, PurePosixPath
import gzip,hashlib,json,os,shutil,tarfile,time

CHUNK=64*1024*1024
BAND=24*CHUNK
BANDS=3
LIMIT=BANDS*BAND
BLOCK=1024*1024
def sha(file):
 with file.open('rb') as fp:return hashlib.file_digest(fp,'sha256').hexdigest()
def names(tree):
 if not tree.exists(): return {}
 out={}
 for start,dirs,files in os.walk(tree,followlinks=False):
  root=Path(start)
  for name in files:
   path=root/name;stat=path.stat();rel=path.relative_to(tree).as_posix()
   if path.is_symlink() or not path.is_file():raise ValueError(f'Unsupported compiler output {rel}')
   if any(p in ('','..','.') for p in PurePosixPath(rel).parts):raise ValueError(rel)
   out[rel]=[stat.st_size,stat.st_mtime_ns]
 return out

def pack(root,previous,layer,identity):
 current=names(root); changed=sorted(k for k in current if previous.get(k)!=current[k]);deleted=sorted(previous.keys()-current.keys())
 layer.mkdir(exist_ok=False,parents=True)
 for group in range(BANDS):
  band=layer/f'band-{group}';band.mkdir();(band/'manifest-marker').write_bytes(b'')
 meta=layer/'metadata';meta.mkdir()
 temp=layer.parent/('transient-'+layer.name+'.gz')
 try:
  with temp.open('xb') as fp,gzip.GzipFile(fileobj=fp,mode='wb',compresslevel=1,mtime=0) as gz,tarfile.open(fileobj=gz,mode='w|',format=tarfile.PAX_FORMAT,bufsize=BLOCK,dereference=True,copybufsize=BLOCK) as tf:
   for name in changed:tf.add(root/name,arcname=name,recursive=False)
  if temp.stat().st_size>LIMIT:raise ValueError(f'Objects-only compressed delta {temp.stat().st_size} exceeds the three independently bounded bands')
  chunks=[]
  with temp.open('rb') as source:
   while block:=source.read(CHUNK):
    dest=layer/f'band-{len(chunks)//24}'/f'chunk-{len(chunks):03}.bin'
    dest.write_bytes(block);chunks.append({'name':dest.relative_to(layer).as_posix(),'bytes':len(block),'sha256':sha(dest)})
  record={'identity':identity,'chunks':chunks,'deleted':deleted,'changed':{k:current[k] for k in changed},'compressedBytes':temp.stat().st_size,'totalFiles':len(current),'sha256':sha(temp)}
  (meta/'receipt.json').write_text(json.dumps(record,separators=(',',':')))
  return {k:record[k] for k in ['compressedBytes','totalFiles','sha256']}
 finally:temp.unlink(missing_ok=True)
def safe(root,rel):
 path=PurePosixPath(rel)
 if not path.parts or path.is_absolute() or not all(p not in ('','..','.') and ':' not in p and '\\' not in p for p in path.parts):raise ValueError(rel)
 parent=root.joinpath(*path.parts)
 if not parent.resolve().is_relative_to(root.resolve()):raise ValueError(rel)
 return parent
def restore(root,layer,identity):
 record=json.loads((layer/'metadata'/'receipt.json').read_text());assert record['identity']==identity and 0<record['compressedBytes']<=LIMIT
 root.mkdir(exist_ok=True,parents=True)
 for name in record['deleted']:safe(root,name).unlink(missing_ok=True)
 temp=layer.parent/('reload-'+layer.name+'.gz')
 try:
  with temp.open('xb') as allfiles:
   for n,chunk in enumerate(record['chunks']):
    assert chunk['name']==f'band-{n//24}/chunk-{n:03}.bin' and 0<chunk['bytes']<=CHUNK
    part=layer/chunk['name'];assert part.stat().st_size==chunk['bytes'] and sha(part)==chunk['sha256']
    with part.open('rb') as fp:shutil.copyfileobj(fp,allfiles,BLOCK)
  assert temp.stat().st_size==record['compressedBytes'] and sha(temp)==record['sha256']
  changed=record['changed'];seen=set()
  with tarfile.open(temp,'r|gz',bufsize=BLOCK) as tf:
   for item in tf:
    rel=item.name;assert item.isfile() and rel in changed and rel not in seen;seen.add(rel)
    dest=safe(root,rel);dest.parent.mkdir(exist_ok=True,parents=True)
    if dest.exists():os.chmod(dest,0o600)
    with dest.open('wb') as fp:shutil.copyfileobj(tf.extractfile(item),fp,BLOCK)
    length,mtime=changed[rel];assert dest.stat().st_size==length
    os.utime(dest,ns=(mtime,mtime));os.chmod(dest,item.mode&0o777)
  assert seen==set(changed)
 finally:temp.unlink(missing_ok=True)
