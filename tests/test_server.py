import base64
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

class FileStationTests(unittest.TestCase):
    def test_lists_share_capacity(self):
        with patch.object(server,'invoke',return_value={'shares':[]}) as call:
            self.assertEqual(server.list_shares(),{'shares':[]})
            self.assertEqual(json.loads(call.call_args.args[2]['additional']),['volume_status'])

    def test_file_details_request_additional_fields_as_arrays(self):
        with patch.object(server,'invoke',return_value={}) as call:
            server.list_files('/downloads')
            self.assertEqual(json.loads(call.call_args.args[2]['additional']),['size','time'])
            server.get_file_info('/downloads/a')
            self.assertEqual(json.loads(call.call_args.args[2]['additional']),['size','time','owner','perm'])

    def test_delete_uses_background_api(self):
        with patch.object(server,'invoke',return_value={'taskid':'test'}) as call:
            self.assertEqual(server.delete_file('/downloads/test'),{'taskid':'test'})
            self.assertEqual(call.call_args.args[:2],('Delete','start'))

    def test_upload_does_not_overwrite_by_default(self):
        with patch.object(server,'invoke',return_value={}) as call:
            server.write_file('/downloads','example.txt',base64.b64encode(b'hello').decode())
            self.assertEqual(call.call_args.args[2]['overwrite'],'false')
            self.assertEqual(call.call_args.kwargs['file'][1],b'hello')

    def test_rejects_bad_filename(self):
        with self.assertRaises(ValueError):
            server.write_file('/downloads','../bad','')

if __name__ == '__main__': unittest.main()
