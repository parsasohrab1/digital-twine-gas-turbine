# Windows operations

Run these scripts from PowerShell. Each script changes its working directory to the repository root automatically.

- `start-system.ps1`: start the Docker Compose stack.
- `stop-system.ps1`: stop services without deleting persistent volumes.
- `wait-and-start.ps1`: wait for Docker Desktop and then start the stack.
- `install-docker.ps1`: Docker Desktop installation/setup helper (Administrator may be required).
- `verify-ci-fixes.ps1`: repository CI fix checks.

The Compose file remains at the project root.
