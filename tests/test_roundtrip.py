import json
import importlib
import os
import sys
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import patch
import httpx2
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

class Response:
 def __init__(self,body): self.body=body
 def __enter__(self): return self
 def __exit__(self,*args): return None
 def read(self,*args): return self.body

class TestRoundTrip(unittest.IsolatedAsyncioTestCase):
 async def test_mcp_to_dsm_crud(self):
  seen=[]
  def fake_open(req,**kwargs):
   body=req.data or b''
   if 'multipart/form-data' in req.headers.get('Content-type',''):
    seen.append(('SYNO.FileStation.Upload','upload'))
    self.assertIn(b'file contents',body)
    return Response(b'{"success":true,"data":{}}')
   args={k:v[0] for k,v in urllib.parse.parse_qs(body.decode()).items()}
   api=args['api']; method=args['method']; seen.append((api,method))
   if api=='SYNO.API.Auth':
    result={'sid':'fake-session'} if method=='login' else {}
   elif api=='SYNO.FileStation.Download': return Response(b'file contents')
   elif method=='list_share': result={'shares':[{'name':'share'}]}
   elif method=='getinfo': result={'files':[{'path':'/share/new.txt','isdir':False}]}
   elif api=='SYNO.FileStation.Delete': result={'taskid':'test-task'}
   else: result={'files':[]}
   return Response(json.dumps({'success':True,'data':result}).encode())
  app=importlib.reload(server).server.app(server.tokens)
  env={'MCP_BEARER_TOKEN':'test','SYNOLOGY_BASE_URL':'https://example.invalid','SYNOLOGY_USERNAME':'test','SYNOLOGY_PASSWORD':'secret'}
  async with app.router.lifespan_context(app):
   with patch.dict(os.environ,env),patch('urllib.request.urlopen',side_effect=fake_open):
    async with httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app),base_url='http://testserver') as http:
     hdr={'authorization':'Bearer test','accept':'application/json, text/event-stream'}
     calls=[('list_shares',{}),('create_folder',{'parent':'/share','name':'new'}),('write_file',{'folder_path':'/share','name':'test.txt','content_base64':'ZmlsZSBjb250ZW50cw=='}),('read_file',{'path':'/share/test.txt'}),('rename_file',{'path':'/share/test.txt','name':'new.txt'}),('preview_delete',{'path':'/share/new.txt'}),('delete_file',{'path':'/share/new.txt'})]
     for i,(name,args) in enumerate(calls):
      if name=='delete_file': args={**args,'confirmation_code':json.loads(response.json()['result']['content'][0]['text'])['confirmation']}
      response=await http.post('/mcp',headers=hdr,json={'jsonrpc':'2.0','id':i+1,'method':'tools/call','params':{'name':name,'arguments':args}})
      self.assertEqual(response.status_code,200,response.text)
      self.assertFalse(response.json()['result'].get('isError',False),response.text)
  for op in [('SYNO.FileStation.List','list_share'),('SYNO.FileStation.CreateFolder','create'),('SYNO.FileStation.Upload','upload'),('SYNO.FileStation.Download','download'),('SYNO.FileStation.Rename','rename'),('SYNO.FileStation.Delete','start')]: self.assertIn(op,seen)

if __name__=='__main__': unittest.main()
