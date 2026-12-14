# Parking lot

Ideas and open questions for later milestones. Not in the code yet.

- **M3: container access to llama-server.** `serve.ps1` binds to the default 127.0.0.1. Containers that call `host.docker.internal:8080` will probably need llama-server bound to a non-loopback address (`--host`) plus a Windows firewall rule limited to the Docker/WSL subnet. Decide this when the agent first calls the model from a container.
