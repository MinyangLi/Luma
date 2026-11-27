"""Read only three selected members of the official RAVDESS actor ZIP."""
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen
import zipfile

ROOT=Path(__file__).resolve().parent
with urlopen('https://zenodo.org/api/records/1188976', timeout=60) as response:
    record=json.load(response)
asset=next(f for f in record['files'] if f['key']=='Video_Speech_Actor_01.zip')

class RemoteZip(io.RawIOBase):
    def __init__(self): self.pos=0;self.downloaded=0
    def seekable(self): return True
    def readable(self): return True
    def tell(self): return self.pos
    def seek(self, offset, whence=0):
        self.pos=offset if whence==0 else (self.pos if whence==1 else asset['size'])+offset
        return self.pos
    def read(self,n=-1):
        if n<0:n=asset['size']-self.pos
        n=min(n,asset['size']-self.pos)
        if not n:return b''
        if n>30*1024**2:raise ValueError('Refusing to fetch the whole archive')
        content=b''
        for attempt in range(4):
            start=self.pos+len(content)
            request=Request(asset['links']['self'],headers={'Range':f'bytes={start}-{self.pos+n-1}'})
            with urlopen(request,timeout=40) as response:
                assert response.status==206, f'Server did not support range requests: {response.status}'
                assert response.headers['Content-Range'].startswith(f'bytes {start}-'),response.headers['Content-Range']
                chunk=response.read(n-len(content)+1)
            assert chunk,'Empty range response'
            content+=chunk
            if len(content)==n:break
        assert len(content)==n,(len(content),n)
        self.pos+=n;self.downloaded+=n
        return content

if __name__=='__main__':
    remote=RemoteZip()
    selected=[]
    with zipfile.ZipFile(remote) as archive:
        for emotion,code in [('happy','03'),('sad','04'),('angry','05')]:
            filename=f'01-01-{code}-02-01-01-01.mp4'
            name=next(n for n in archive.namelist() if n.rsplit('/',1)[-1]==filename)
            (ROOT/filename).write_bytes(archive.read(name))
            selected.append({'emotion_label':emotion,'filename':filename,'archive_member':name})
            print('DOWNLOADED',emotion,filename,(ROOT/filename).stat().st_size,flush=True)
    (ROOT/'ravdess-source.json').write_text(json.dumps({'dataset':'RAVDESS','record':'https://zenodo.org/records/1188976','license':record['metadata']['license']['id'],'archive':asset,'actor':'01','intensity':'strong','statement':'Kids are talking by the door','modality':'full-AV','selected':selected,'downloaded_bytes':remote.downloaded},indent=2))
    print('TOTAL_FETCHED',remote.downloaded,flush=True)
