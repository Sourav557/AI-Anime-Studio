# Distributed Render Farm

## Start the coordinator

```text
Assemble â†’ Tools â†’ Render farm...
  choose output folder
  choose local-only or LAN
  sequences are queued
  copy the worker token
```

The coordinator lives only while the dialog is open.

## Start workers

```powershell
python tools\render_worker.py `
  --coordinator https://HOST:PORT `
  --token TOKEN `
  --ca cert.pem `
  --upload
```

The default renderer reconstructs the timeline and calls `render_timeline`.

## Shared storage

Every worker must see the same media and output paths.

```text
use a UNC path, e.g. \\NAS\anime\media
or a mapped drive on every worker
```

Before queueing, the coordinator checks that every `source_path` is:

```text
absolute
locally readable
```

It does not prove that each worker can read the path.

## Network security

```text
token protects the job API
TLS is available and enabled by default in the UI
copy the coordinator cert.pem to every worker and pass --ca
self-signed cert: verify its fingerprint out of band
prefer a private LAN or SSH tunnel
do not expose the port to the public internet
```

Find the cert at:

```text
<ANIME_DATA_DIR>\render_tls\cert.pem
```

SSH tunnel example:

```powershell
ssh -L 8765:127.0.0.1:8765 user@render-host
```

## Limitations

```text
--upload sends rendered files back to the coordinator results folder
without --upload, workers must share the output path
no worker authentication beyond the shared token
no automatic retry
no coordinator persistence
```

## Tests

```powershell
venv\Scripts\python.exe -m pytest -q tests\test_distributed_render.py
```

