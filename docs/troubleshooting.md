# Localhost troubleshooting

| Symptom | Check and recovery |
|---|---|
| Docker says no configuration file was provided | Use `Set-Location -LiteralPath 'E:\Project 2'` before running Compose. |
| Docker API denies access | Open Docker Desktop in Linux mode and run Compose in the normal Windows PowerShell session. Once the Compose services are ready, use `scripts\start-demo.bat --reuse-infrastructure`. |
| Port 5432 is occupied | Project 2 uses the intended PostgreSQL volume on loopback port 55432. Do not reset or merge the earlier starter volume. |
| Another app occupies port 3000 or 8000 | Inspect the listening process. Stop only the identified app or use the matching origins and ports. The launcher refuses occupied ports. |
| Windows blocks local scripts | From the project root, run `.\scripts\start-demo.bat --mock` and use `.\scripts\check-health.bat` in another terminal. Both call Python directly and require no execution-policy change. Use `--reuse-infrastructure` if Compose is already up. |
| Migration or readiness failed | Check `python -m alembic current`, the configured loopback DB port, and [system status](http://127.0.0.1:3000/status). The batch launcher logs to the ignored `.local/demo-batch` directory. The older PowerShell launcher logs to `.local/demo-run`. |
| Ollama is unavailable | Start the existing local instance and confirm the requested model is already installed. Use `-Mock` to rehearse without inference. |
| Audio or embedding processing queues stay pending | Check the worker logs and model cache, then use the existing retry controls. Check the permission for the source and that the source belongs to the workspace. |
| API failure or uncertain external write | Check the provider, scopes and receipt. Do not send again automatically when the result is marked unknown. |
| Live provider connection is unavailable | Use Mock for the presentation. The agreed Google and Microsoft live checks are deferred. |
