"""MCP tools for the Synology File Station API."""
import base64
import json
from mcp.server.fastmcp import FastMCP
from client import Client
from server_common import run

mcp = FastMCP('synology-file-station', host='0.0.0.0', stateless_http=True, json_response=True)


def invoke(api, method, params=None, version=2, **kwargs):
    with Client('FileStation') as client:
        return client.call('SYNO.FileStation.' + api, method, version, params, **kwargs)


@mcp.tool()
def list_shares(offset: int = 0, limit: int = 100) -> dict:
    """List accessible shared folders and their volume capacity."""
    return invoke('List', 'list_share', {'offset':offset,'limit':limit,'additional':json.dumps(['volume_status'])})


@mcp.tool()
def list_files(folder_path: str, offset: int = 0, limit: int = 100) -> dict:
    """List a folder, with pagination and file size and timestamps."""
    return invoke('List', 'list', {'folder_path':folder_path,'offset':offset,'limit':limit,'additional':json.dumps(['size','time'])})


@mcp.tool()
def get_file_info(path: str) -> dict:
    """Read file or folder metadata."""
    return invoke('List', 'getinfo', {'path':json.dumps([path]),'additional':json.dumps(['size','time','owner','perm'])})


@mcp.tool()
def read_file(path: str) -> dict:
    """Read a file as base64 from File Station, up to 8 MiB."""
    data = invoke('Download', 'download', {'path':json.dumps([path]),'mode':'open'}, binary=True)
    if len(data) > 8 * 1024 * 1024:
        raise ValueError('File exceeds the 8 MiB MCP response limit')
    return {'path':path,'size':len(data),'base64':base64.b64encode(data).decode('ascii')}


@mcp.tool()
def create_folder(parent: str, name: str) -> dict:
    """Create a folder within an existing parent folder."""
    return invoke('CreateFolder','create', {'folder_path':parent,'name':name,'force_parent':'false'})


@mcp.tool()
def write_file(folder_path: str, name: str, content_base64: str, overwrite: bool = False) -> dict:
    """Upload file bytes encoded as base64; overwrite only when explicitly requested."""
    if '/' in name or name in ('', '.', '..'):
        raise ValueError('name must be one file name')
    content = base64.b64decode(content_base64, validate=True)
    if len(content) > 8 * 1024 * 1024:
        raise ValueError('File exceeds the 8 MiB MCP upload limit')
    return invoke('Upload','upload', {'path':folder_path,'create_parents':'false','overwrite':str(overwrite).lower()}, file=(name,content,'file'))


@mcp.tool()
def rename_file(path: str, name: str) -> dict:
    """Rename one file or folder."""
    return invoke('Rename','rename', {'path':json.dumps([path]),'name':json.dumps([name])})


@mcp.tool()
def move_file(path: str, destination_folder: str, overwrite: bool = False) -> dict:
    """Start a file or folder move and return a background task id."""
    return invoke('CopyMove','start', {'path':json.dumps([path]),'dest_folder_path':destination_folder,'remove_src':'true','overwrite':str(overwrite).lower()}, version=3)


@mcp.tool()
def copy_file(path: str, destination_folder: str, overwrite: bool = False) -> dict:
    """Start a file or folder copy and return a background task id."""
    return invoke('CopyMove','start', {'path':json.dumps([path]),'dest_folder_path':destination_folder,'remove_src':'false','overwrite':str(overwrite).lower()}, version=3)


@mcp.tool()
def delete_file(path: str, recursive: bool = False) -> dict:
    """Start deletion of a file or folder. This action may be irreversible."""
    return invoke('Delete','start', {'path':json.dumps([path]),'recursive':str(recursive).lower()})


@mcp.tool()
def file_task_status(operation: str, task_id: str) -> dict:
    """Check a background task: operation is copy_move or delete."""
    if operation not in ('copy_move','delete'):
        raise ValueError('operation must be copy_move or delete')
    return invoke('CopyMove' if operation == 'copy_move' else 'Delete','status',{'taskid':task_id},version=3 if operation == 'copy_move' else 2)


if __name__ == '__main__':
    run(mcp)
