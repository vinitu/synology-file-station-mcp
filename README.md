# Synology File Station MCP

A small MCP server for Synology DSM File Station. It serves Streamable HTTP at `/mcp` and a process health check at `/healthz`. It does not mount NAS volumes. It uses DSM's File Station Web API.

## Tools

- `list_shares`, `list_files`, `get_file_info`, `read_file`
- `create_folder`, `write_file`, `rename_file`, `move_file`, `copy_file`, `delete_file`, `file_task_status`

File contents are passed as base64 and limited to 8 MiB. Copy, move and delete return a task ID; check the task status before claiming completion. The DSM account defines accessible folders and permissions. File operations, especially deletion and overwrite, can be irreversible.

## Configuration

Set `SYNOLOGY_BASE_URL`, `SYNOLOGY_USERNAME`, `SYNOLOGY_PASSWORD`. Set `SYNOLOGY_CA_FILE` to a trusted PEM certificate when DSM uses a private CA. `SYNOLOGY_INSECURE_TLS=true` accepts a self-signed certificate without verifying its identity. `MCP_BEARER_TOKEN` enables HTTP bearer authentication. `SYNOLOGY_TIMEOUT` defaults to 30 seconds; `PORT` defaults to 8000. Store credentials in a secret manager, not git.

```sh
python -m pip install -r requirements.txt
python server.py
python -m unittest discover -s tests -v
```

## Limitations

The server is an independent project. DSM APIs and permissions vary by version. The tools do not enforce approvals; clients must control who can call them. Large file transfer is outside the MCP response size limit.

## Releases

After tests pass on `main`, CI publishes a multi-architecture image with both `sha-<commit>` and `v<major>.<minor>.<patch>` tags, then creates the matching GitHub Release. Pull requests from `major/` or `breaking/` branches bump major; `feature/` or `features/` bump minor; other changes bump patch. A rerun reuses the version already attached to the commit. Existing SHA-pinned deployments remain valid.
