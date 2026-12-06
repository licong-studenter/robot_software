# VS Code fork integration

RobotStudio uses the `vscode/` Code-OSS 1.148.0 checkout as its desktop shell. The
RobotStudio product code is kept in this folder so upstream VS Code updates do not
conflict with it.

## Development mode

Run `scripts/start-robotstudio.ps1`. It starts the local gateway and launches VS Code
with `extension/` as an extension-development host. This is the supported development
path and does not require rebuilding VS Code.

## Fork build

1. Install Node `24.22.1`, pnpm `12.16.0`, and Visual Studio 2022 with the
   "Desktop development with C++" workload.
2. Run `scripts/install-into-vscode-fork.ps1`.
3. From `vscode/`, run `pnpm install` and the normal build (`npm run compile` and
   `gulp vscode-win32-x64` or the repository's current build command).
4. Branding changes belong in `vscode/product.json`: `nameShort`, `nameLong`,
   `applicationName`, `dataFolderName`, and the Windows application IDs.

The extension contributes an activity-bar workbench, gateway startup, emergency
stop, a language-model provider, and the RobotStudio MCP server. It does not patch
the VS Code chat UI itself; the built-in chat, chat window and inline chat are
reused as the AI coding surface.
