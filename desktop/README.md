# RobotStudio desktop

`main.cjs` is the Electron shell. On startup it:

1. Checks whether a gateway already listens on `127.0.0.1:8765`.
2. Otherwise starts `robotstudio_gateway` with the Python environment in
   `C:\dev\rolling`.
3. Loads the built React workbench from `frontend/dist`.
4. Points the gateway at the local training runtime in
   `RobotStudio\runtime\.venv` when it exists.
5. Uses the read-only bundled model seed in packaged builds and stores user
   catalog/cache data under `%APPDATA%\robotstudio-desktop\library`.
6. Terminates the gateway process tree synchronously when the window closes.

Build the portable executable from the project root:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build-exe.ps1
```

The artifacts are written to:

- `desktop\release\RobotStudio-Setup-0.3.0.exe` (all-machine NSIS installer)
- `desktop\release\RobotStudio-0.3.0-portable.exe` when `pnpm run dist:all` is used

For desktop UI development:

```powershell
pnpm --dir frontend build
pnpm --dir desktop start
```
