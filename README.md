# Synology File Station MCP

A small MCP server for Synology DSM File Station. It serves Streamable HTTP at `/mcp` and a process health check at `/healthz`. It does not mount NAS volumes. It uses DSM's File Station Web API.

## Tools

- `list_shares`, `list_files`, `get_file_info`, `read_file`
- `create_folder`, `write_file`, `rename_file`, `move_file`, `copy_file`, `preview_delete`, `delete_file`, `file_task_status`

File contents are passed as base64 and limited to 8 MiB. Copy, move and delete return a task ID; check the task status before claiming completion. The DSM account defines accessible folders and permissions. Deletion takes two steps: `preview_delete` shows the item (for a folder, its item count and a sample) and returns a confirmation; `delete_file` needs it as `confirmation_code`. The confirmation is valid for 10 minutes, for the same path, and only while the item is unchanged; a restart cancels it. A folder also needs `recursive=true`, and a whole share cannot be deleted. File operations, especially deletion and overwrite, can be irreversible.

## Configuration

Set `SYNOLOGY_BASE_URL`, `SYNOLOGY_USERNAME`, `SYNOLOGY_PASSWORD`. Set `SYNOLOGY_CA_FILE` to a trusted PEM certificate when DSM uses a private CA. Set `SYNOLOGY_CERT_SHA256` to the SHA-256 fingerprint of a self-signed DSM certificate to accept exactly that certificate; update it when DSM gets a new one. `SYNOLOGY_INSECURE_TLS=true` accepts a self-signed certificate without verifying its identity. `MCP_BEARER_TOKEN` is required. `SYNOLOGY_TIMEOUT` defaults to 30 seconds; `PORT` defaults to 8000. Store credentials in a secret manager, not git.

```sh
python -m pip install -r requirements.txt
python server.py
python -m unittest discover -s tests -v
```

## Runtime

`mcp_runtime.py` and `tests/test_runtime.py` are shared: the same files are used by facts-mcp, mail-mcp, telegram-mcp, torrents-mcp and both Synology servers. Change every copy together. The module gives each server:

- worker threads for blocking tools, so a slow call never stops other calls or the health checks;
- safety annotations on every tool (`readOnlyHint`, `destructiveHint`, `idempotentHint`), so a client knows when to ask the user;
- bearer authentication that fails closed: the server does not start without a caller token;
- optional read-only callers in `MCP_READONLY_TOKENS_JSON`, an object of `{"caller": "token"}` with tokens of at least 32 characters. Such a caller can run only the tools marked read-only; the server enforces it;
- `/healthz` (process), `/readyz` (ready for calls) and `/metrics` (Prometheus: calls, errors, time per tool and the state of the external system). They need no token and carry no arguments, results or error texts. Limit them with a network policy.

## Limitations

The server is an independent project. DSM APIs and permissions vary by version. The confirmation proves that a preview ran, not that a person agreed; clients must control who can call them. Large file transfer is outside the MCP response size limit.

## Releases

After tests pass on `main`, CI publishes a multi-architecture image with both `sha-<commit>` and `v<major>.<minor>.<patch>` tags, then creates the matching GitHub Release. Pull requests from `major/` or `breaking/` branches bump major; `feature/` or `features/` bump minor; other changes bump patch. A rerun reuses the version already attached to the commit. Existing SHA-pinned deployments remain valid.
