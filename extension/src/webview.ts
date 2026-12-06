import * as vscode from 'vscode';
import * as fs from 'node:fs';
import * as path from 'node:path';
import type { GatewayRpc } from './gateway';

export class RobotStudioWorkbenchPanel {
  public static current: RobotStudioWorkbenchPanel | undefined;
  private readonly panel: vscode.WebviewPanel;
  private disposed = false;

  static createOrShow(extensionUri: vscode.Uri, gateway: GatewayRpc): RobotStudioWorkbenchPanel {
    if (RobotStudioWorkbenchPanel.current) {
      RobotStudioWorkbenchPanel.current.panel.reveal(vscode.ViewColumn.One);
      return RobotStudioWorkbenchPanel.current;
    }
    const panel = vscode.window.createWebviewPanel(
      'robotstudio.workbenchPanel',
      'RobotStudio Workbench',
      vscode.ViewColumn.One,
      {
        enableScripts: true,
        retainContextWhenHidden: true,
        localResourceRoots: [
          vscode.Uri.joinPath(extensionUri, 'media'),
          vscode.Uri.joinPath(extensionUri, '..', 'frontend', 'dist'),
        ],
      },
    );
    RobotStudioWorkbenchPanel.current = new RobotStudioWorkbenchPanel(panel, extensionUri, gateway);
    return RobotStudioWorkbenchPanel.current;
  }

  private constructor(
    panel: vscode.WebviewPanel,
    extensionUri: vscode.Uri,
    gateway: GatewayRpc,
  ) {
    this.panel = panel;
    this.panel.webview.html = fullWorkbenchHtml(this.panel.webview, extensionUri);
    const listener = (event: unknown) => {
      void this.panel.webview.postMessage({ type: 'gatewayEvent', event });
    };
    gateway.on('event', listener);
    this.panel.onDidDispose(() => {
      gateway.removeListener('event', listener);
      this.disposed = true;
      RobotStudioWorkbenchPanel.current = undefined;
    });
  }
}

export class RobotStudioWebviewProvider implements vscode.WebviewViewProvider {
  constructor(
    private readonly extensionUri: vscode.Uri,
    private readonly gateway: GatewayRpc,
  ) {}

  resolveWebviewView(view: vscode.WebviewView) {
    view.webview.options = { enableScripts: true };
    view.webview.html = launcherHtml(view.webview);
    view.webview.onDidReceiveMessage(async (message: { command?: string }) => {
      if (message.command === 'open') {
        RobotStudioWorkbenchPanel.createOrShow(this.extensionUri, this.gateway);
      } else if (message.command === 'gateway') {
        await vscode.commands.executeCommand('robotstudio.startGateway');
      } else if (message.command === 'estop') {
        await vscode.commands.executeCommand('robotstudio.emergencyStop');
      }
    });
  }
}

function fullWorkbenchHtml(webview: vscode.Webview, extensionUri: vscode.Uri): string {
  const diskPath = path.join(extensionUri.fsPath, 'media', 'dist', 'index.html');
  const devPath = path.join(extensionUri.fsPath, '..', 'frontend', 'dist', 'index.html');
  const useBundled = fs.existsSync(diskPath);
  if (!useBundled && !fs.existsSync(devPath)) return missingBuildHtml();
  const base = useBundled
    ? vscode.Uri.joinPath(extensionUri, 'media', 'dist')
    : vscode.Uri.joinPath(extensionUri, '..', 'frontend', 'dist');
  let html = fs.readFileSync(useBundled ? diskPath : devPath, 'utf8');
  const nonce = nonceValue();
  html = html.replace(/(src|href)="\.\/assets\//g, `$1="${webview.asWebviewUri(base).toString()}/assets/`);
  html = html.replace(
    '<head>',
    `<head><meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src ${webview.cspSource} data:; style-src ${webview.cspSource} 'unsafe-inline'; script-src ${webview.cspSource} 'nonce-${nonce}'; connect-src ws://127.0.0.1:* http://127.0.0.1:*;">`,
  );
  html = html.replace(/<script type="module"/g, `<script nonce="${nonce}" type="module"`);
  return html;
}

function launcherHtml(webview: vscode.Webview): string {
  const nonce = nonceValue();
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${nonce}';">
<style>
  body { margin: 0; padding: 16px; color: #e7eef4; background: #0f1419; font-family: "Segoe UI", sans-serif; }
  .mark { color: #ff7a45; font-size: 11px; letter-spacing: .08em; text-transform: uppercase; }
  h1 { margin: 8px 0 6px; font-size: 20px; letter-spacing: -.02em; }
  p { color: #8b9baa; font-size: 12px; line-height: 1.55; }
  button { width: 100%; margin-top: 8px; padding: 9px 10px; color: #e7eef4; background: #19222a; border: 1px solid #2b3943; border-radius: 4px; text-align: left; cursor: pointer; }
  button.primary { color: #140c07; background: #ff7a45; border-color: #ff7a45; font-weight: 650; }
  small { display: block; margin-top: 14px; color: #5f7180; font-size: 10px; }
</style>
</head>
<body>
  <div class="mark">RobotStudio</div>
  <h1>Robot workbench</h1>
  <p>Visual ROS 2 programming, MuJoCo simulation, training and AI coding in one editor tab.</p>
  <button class="primary" data-command="open">Open Workbench</button>
  <button data-command="gateway">Start Local Gateway</button>
  <button data-command="estop">Emergency Stop</button>
  <small>Gateway: ws://127.0.0.1:8765</small>
  <script nonce="${nonce}">
    const vscode = acquireVsCodeApi();
    for (const button of document.querySelectorAll('button[data-command]')) {
      button.addEventListener('click', () => vscode.postMessage({ command: button.dataset.command }));
    }
  </script>
</body>
</html>`;
}

function missingBuildHtml(): string {
  return `<!doctype html><html><body style="font-family:sans-serif;background:#0b0e11;color:#e7eef4;padding:24px">
  <h2>RobotStudio frontend is not built</h2>
  <p>Run <code>pnpm --dir frontend build</code>, then run <code>scripts/build.ps1</code>.</p>
  </body></html>`;
}

function nonceValue(): string {
  const chars = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
  let value = '';
  for (let i = 0; i < 32; i++) value += chars.charAt(Math.floor(Math.random() * chars.length));
  return value;
}
