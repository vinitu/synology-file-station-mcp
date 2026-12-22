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

    def dsm(self, item, inside=None):
        def fake(api, method, params=None, version=2, **kwargs):
            self.seen.append((api, method))
            if (api, method) == ('List', 'getinfo'): return {'files': [item] if item else []}
            if (api, method) == ('List', 'list'): return inside or {'total': 0, 'files': []}
            return {'taskid': 'test'}
        self.seen = []
        return patch.object(server, 'invoke', side_effect=fake)

    def item(self, folder=False, size=5, mtime=100):
        return {'path': '/downloads/a/test', 'isdir': folder, 'additional': {'size': size, 'time': {'mtime': mtime}}}

    def test_delete_needs_a_preview_and_uses_background_api(self):
        path = '/downloads/a/test'
        with self.dsm(self.item()):
            preview = server.preview_delete(path)
            self.assertNotIn(('Delete', 'start'), self.seen)
            for bad in ('', 'x', '1.abc', preview['confirmation'] + '0'):
                with self.assertRaisesRegex(ValueError, 'preview_delete'): server.delete_file(path, bad)
            self.assertNotIn(('Delete', 'start'), self.seen)
            self.assertEqual(server.delete_file(path, preview['confirmation']), {'taskid': 'test'})
            self.assertEqual(self.seen[-1], ('Delete', 'start'))

    def test_confirmation_is_bound_to_path_state_and_time(self):
        with self.dsm(self.item()): code = server.preview_delete('/downloads/a/test')['confirmation']
        with self.dsm(self.item()), self.assertRaises(ValueError): server.delete_file('/downloads/a/other', code)
        with self.dsm(self.item(size=6)), self.assertRaises(ValueError): server.delete_file('/downloads/a/test', code)
        with self.dsm(self.item()), patch.object(server.time, 'time', return_value=server.time.time() + 601):
            with self.assertRaises(ValueError): server.delete_file('/downloads/a/test', code)
            self.assertNotIn(('Delete', 'start'), self.seen)

    def test_folder_shows_content_and_needs_recursive(self):
        with self.dsm(self.item(folder=True), {'total': 2, 'files': [{'name': 'x'}, {'name': 'y'}]}):
            preview = server.preview_delete('/downloads/a/test')
            self.assertEqual((preview['items_directly_inside'], preview['sample']), (2, ['x', 'y']))
            with self.assertRaisesRegex(ValueError, 'recursive'): server.delete_file('/downloads/a/test', preview['confirmation'])
            server.delete_file('/downloads/a/test', preview['confirmation'], recursive=True)

    def test_whole_share_relative_and_missing_items_are_refused(self):
        with self.dsm(self.item()):
            for bad in ('/downloads', '/downloads/', 'downloads/a', '/downloads/../video', '/', ''):
                with self.assertRaises(ValueError): server.preview_delete(bad)
            self.assertEqual(self.seen, [])
        for missing in (None, {'path': '/downloads/a', 'code': 408}):
            with self.dsm(missing), self.assertRaisesRegex(ValueError, 'does not exist'): server.preview_delete('/downloads/a')

    def test_upload_does_not_overwrite_by_default(self):
        with patch.object(server,'invoke',return_value={}) as call:
            server.write_file('/downloads','example.txt',base64.b64encode(b'hello').decode())
            self.assertEqual(call.call_args.args[2]['overwrite'],'false')
            self.assertEqual(call.call_args.kwargs['file'][1],b'hello')

    def test_rejects_bad_filename(self):
        with self.assertRaises(ValueError):
            server.write_file('/downloads','../bad','')

if __name__ == '__main__': unittest.main()
