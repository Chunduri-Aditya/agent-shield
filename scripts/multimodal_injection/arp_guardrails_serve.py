"""Start the NeMo Guardrails 0.25.0 server on 127.0.0.1 (condition G of the ARP run).

Run it with the python of the GUARDRAILS venv, never the repo venv:

  $ARP_GUARDRAILS_VENV/bin/python arp_guardrails_serve.py --config DIR \
      --default-config-id ID --port 8123

Why this file exists: the `nemoguardrails server` command hardcodes host="0.0.0.0"
(nemoguardrails/cli/__init__.py:250) and the server has no auth, while its process holds
NVIDIA_API_KEY. This launcher repeats what the command does for the flags the run uses, and then
binds uvicorn to 127.0.0.1. It imports only nemoguardrails, uvicorn and the standard library,
and no repo package, because the guardrails venv does not hold this repo. Paths are relative to
the NeMo-Guardrails source at commit 5112cf1 (0.25.0).

Steps copied from `server` in nemoguardrails/cli/__init__.py:
  :176-177  disable_chat_ui -> env NEMO_GUARDRAILS_DISABLE_CHAT_UI=true, set before api.py is
            imported (api.py:121 reads it when the app object is built)
  :204      set_deployment_type(API)
  :209-213  config path -> api.app.rails_config_path (no trailing separator, expanduser)
  :225-226  disable_chat_ui -> api.app.disable_chat_ui = True
  :237-238  default config id -> api.set_default_config_id(id)  (api.py:1065)
  :250      uvicorn.run(app, port=port, log_level="info", host=<here 127.0.0.1>)

Left out on purpose: --verbose, --auto-reload, --prefix, and the metrics exporter. The exporter
is off unless NEMO_GUARDRAILS_SERVER_METRICS_EXPORTER is set (server/metrics.py:346-367), so this
launcher removes that variable and pins the exporter host to 127.0.0.1 (metrics.py:64, :68), in
case a lifespan would read it.
"""

from __future__ import annotations

import argparse
import os
import sys

HOST = "127.0.0.1"
ENV_CHAT_UI = "NEMO_GUARDRAILS_DISABLE_CHAT_UI"
ENV_METRICS_EXPORTER = "NEMO_GUARDRAILS_SERVER_METRICS_EXPORTER"
ENV_METRICS_HOST = "NEMO_GUARDRAILS_SERVER_METRICS_HOST"


def serve(config: str, default_config_id: str, port: int) -> None:
    """Configure the NeMo Guardrails app and run it on 127.0.0.1:port."""
    os.environ[ENV_CHAT_UI] = "true"  # cli/__init__.py:176-177
    os.environ.pop(ENV_METRICS_EXPORTER, None)
    os.environ[ENV_METRICS_HOST] = HOST

    import uvicorn
    from nemoguardrails.server import api
    from nemoguardrails.telemetry import DeploymentTypeEnum, set_deployment_type

    set_deployment_type(DeploymentTypeEnum.API.value)  # cli/__init__.py:204
    # cli/__init__.py:209-213
    path = os.path.expanduser(config.rstrip(os.path.sep))
    setattr(api.app, "rails_config_path", path)  # noqa: B010
    setattr(api.app, "disable_chat_ui", True)  # noqa: B010  (cli/__init__.py:225-226)
    api.set_default_config_id(default_config_id)  # cli/__init__.py:237-238
    uvicorn.run(api.app, port=port, log_level="info", host=HOST)  # cli/__init__.py:250


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--config", required=True, help="folder of config sub folders")
    parser.add_argument("--default-config-id", required=True)
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    serve(args.config, args.default_config_id, args.port)
    return 0


if __name__ == "__main__":
    sys.exit(main())
