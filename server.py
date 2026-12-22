"""MCP tools for the Synology File Station API."""
import base64
import hashlib
import hmac
import json
import secrets
import time

from client import Client
from mcp_runtime import Server, env_tokens, serve

server = Server('synology-file-station')
tokens = env_tokens('MCP_BEARER_TOKEN')
CONFIRM_KEY = secrets.token_bytes(32)
CONFIRM_SECONDS = 600


def invoke(api, method, params=None, version=2, **kwargs):
    with Client('FileStation') as client:
        return client.call('SYNO.FileStation.' + api, method, version, params, **kwargs)


@server.tool(read=True)
def list_shares(offset: int = 0, limit: int = 100) -> dict:
    """List accessible shared folders and their volume capacity."""
    return invoke('List', 'list_share', {'offset':offset,'limit':limit,'additional':json.dumps(['volume_status'])})


@server.tool(read=True)
def list_files(folder_path: str, offset: int = 0, limit: int = 100) -> dict:
    """List a folder, with pagination and file size and timestamps."""
    return invoke('List', 'list', {'folder_path':folder_path,'offset':offset,'limit':limit,'additional':json.dumps(['size','time'])})


@server.tool(read=True)
def get_file_info(path: str) -> dict:
    """Read file or folder metadata."""
    return invoke('List', 'getinfo', {'path':json.dumps([path]),'additional':json.dumps(['size','time','owner','perm'])})


@server.tool(read=True)
def read_file(path: str) -> dict:
    """Read a file as base64 from File Station, up to 8 MiB."""
    data = invoke('Download', 'download', {'path':json.dumps([path]),'mode':'open'}, binary=True)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError('File exceeds the 8 MiB MCP response limit')
    return {'path':path,'size':len(data),'base64':base64.b64encode(data).decode('ascii')}


@server.tool()
def create_folder(parent: str, name: str) -> dict:
    """Create a folder within an existing parent folder."""
    return invoke('CreateFolder','create', {'folder_path':parent,'name':name,'force_parent':'false'})


@server.tool(destructive=True)
def write_file(folder_path: str, name: str, content_base64: str, overwrite: bool = False) -> dict:
    """Upload file bytes encoded as base64; overwrite only when explicitly requested."""
    if '/' in name or name in ('', '.', '..'):
        raise ValueError('name must be one file name')
    content = base64.b64decode(content_base64, validate=True)
    if len(content) > 8 * 1024 * 1024:
        raise ValueError('File exceeds the 8 MiB MCP upload limit')
    return invoke('Upload','upload', {'path':folder_path,'create_parents':'false','overwrite':str(overwrite).lower()}, file=(name,content,'file'))


@server.tool()
def rename_file(path: str, name: str) -> dict:
    """Rename one file or folder."""
    return invoke('Rename','rename', {'path':json.dumps([path]),'name':json.dumps([name])})


@server.tool(destructive=True)
def move_file(path: str, destination_folder: str, overwrite: bool = False) -> dict:
    """Start a file or folder move and return a background task id."""
    return invoke('CopyMove','start', {'path':json.dumps([path]),'dest_folder_path':destination_folder,'remove_src':'true','overwrite':str(overwrite).lower()}, version=3)


@server.tool(destructive=True)
def copy_file(path: str, destination_folder: str, overwrite: bool = False) -> dict:
    """Start a file or folder copy and return a background task id."""
    return invoke('CopyMove','start', {'path':json.dumps([path]),'dest_folder_path':destination_folder,'remove_src':'false','overwrite':str(overwrite).lower()}, version=3)


def describe(path):
    """Return what a deletion would affect, and refuse a whole share."""
    parts = path.split('/') if isinstance(path, str) else []
    if len(parts) < 3 or parts[0] or any(part in ('', '.', '..') for part in parts[1:]):
        raise ValueError('path must name one item inside a share, such as /share/folder/item')
    files = invoke('List', 'getinfo', {'path': json.dumps([path]), 'additional': json.dumps(['size', 'time'])}).get('files') or []
    if len(files) != 1 or files[0].get('code'):
        raise ValueError('The item does not exist; nothing was deleted')
    item = files[0]
    extra = item.get('additional') or {}
    result = {'path': path, 'is_folder': bool(item.get('isdir')), 'size': extra.get('size'),
              'modified': (extra.get('time') or {}).get('mtime')}
    if result['is_folder']:
        inside = invoke('List', 'list', {'folder_path': path, 'offset': 0, 'limit': 20})
        result['items_directly_inside'] = inside.get('total')
        result['sample'] = [entry.get('name') for entry in inside.get('files', [])]
    return result


def confirmation(found, expires):
    # The size of a folder entry is not its content; the item count and time detect a changed folder.
    state = json.dumps([found['path'], found['is_folder'], found['size'], found['modified'],
                        found.get('items_directly_inside'), expires])
    return f'{expires}.' + hmac.new(CONFIRM_KEY, state.encode(), hashlib.sha256).hexdigest()


@server.tool(read=True)
def preview_delete(path: str) -> dict:
    """Show exactly what delete_file would remove, and return the confirmation it needs. Deletes nothing.

    Show the result to the user and wait for an explicit yes before calling delete_file.
    """
    found = describe(path)
    return {**found, 'confirmation': confirmation(found, int(time.time()) + CONFIRM_SECONDS),
            'expires_in_seconds': CONFIRM_SECONDS, 'note': 'Nothing was deleted. Ask the user before deleting.'}


@server.tool(destructive=True)
def delete_file(path: str, confirmation_code: str, recursive: bool = False) -> dict:
    """Start deletion of one file or folder. This may be irreversible.

    Call preview_delete first, show it to the user, and pass its confirmation as confirmation_code only
    after the user agreed. A folder also needs recursive=true. The code expires and stops working
    when the item changes.
    """
    found = describe(path)
    expires = confirmation_code.split('.')[0] if isinstance(confirmation_code, str) else ''
    if (not expires.isascii() or not expires.isdigit() or int(expires) < time.time()
            or not hmac.compare_digest(confirmation_code.encode(), confirmation(found, int(expires)).encode())):
        raise ValueError('The confirmation is missing, expired or the item changed; call preview_delete again')
    if found['is_folder'] and not recursive:
        raise ValueError('The item is a folder; recursive=true is required to delete it')
    return invoke('Delete', 'start', {'path': json.dumps([path]), 'recursive': str(recursive).lower()})


@server.tool(read=True)
def file_task_status(operation: str, task_id: str) -> dict:
    """Check a background task: operation is copy_move or delete."""
    if operation not in ('copy_move','delete'):
        raise ValueError('operation must be copy_move or delete')
    return invoke('CopyMove' if operation == 'copy_move' else 'Delete','status',{'taskid':task_id},version=3 if operation == 'copy_move' else 2)


if __name__ == '__main__':
    serve(server.app(tokens), tokens)
