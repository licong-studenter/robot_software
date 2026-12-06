import * as vscode from 'vscode';
import * as fs from 'node:fs';
import * as path from 'node:path';
import { GatewayRpc } from './gateway';
import { RobotStudioChatProvider } from './lmProvider';
import { registerRobotStudioMcp } from './mcpProvider';
import { RobotStudioWebviewProvider, RobotStudioWorkbenchPanel } from './webview';

let gateway: GatewayRpc | undefined;

export function activate(context: vscode.ExtensionContext) {
  const config = vscode.workspace.getConfiguration('robotstudio');
  gateway = new GatewayRpc(config.get<string>('gatewayUrl', 'ws://127.0.0.1:8765'));

  const provider = new RobotStudioWebviewProvider(context.extensionUri, gateway);
  context.subscriptions.push(
    vscode.window.registerWebviewViewProvider('robotstudio.workbench', provider, {
      webviewOptions: { retainContextWhenHidden: true },
    }),
  );

  context.subscriptions.push(
    vscode.commands.registerCommand('robotstudio.openWorkbench', async () => {
      if (gateway) RobotStudioWorkbenchPanel.createOrShow(context.extensionUri, gateway);
    }),
    vscode.commands.registerCommand('robotstudio.startGateway', () => startGateway(context)),
    vscode.commands.registerCommand('robotstudio.emergencyStop', async () => {
      try {
        await gateway?.request('safety.estop');
        vscode.window.showWarningMessage('RobotStudio emergency stop acknowledged.');
      } catch (error) {
        vscode.window.showErrorMessage(`Emergency stop failed: ${(error as Error).message}`);
      }
    }),
    vscode.commands.registerCommand('robotstudio.startSimulation', async () => {
      try {
        await gateway?.request('sim.load', { modelId: 'pendulum' });
        vscode.window.showInformationMessage('MuJoCo pendulum loaded.');
        await vscode.commands.executeCommand('robotstudio.openWorkbench');
      } catch (error) {
        vscode.window.showErrorMessage(`Could not load simulation: ${(error as Error).message}`);
      }
    }),
    vscode.commands.registerCommand('robotstudio.setAiApiKey', async () => {
      const key = await vscode.window.showInputBox({
        title: 'RobotStudio AI API key',
        prompt: 'Stored in VS Code SecretStorage and sent only to the configured model endpoint.',
        password: true,
        ignoreFocusOut: true,
      });
      if (key) {
        await context.secrets.store('robotstudio.ai.apiKey', key);
        vscode.window.showInformationMessage('RobotStudio AI API key saved.');
      }
    }),
    vscode.commands.registerCommand('robotstudio.openAiSettings', async () => {
      await vscode.commands.executeCommand('workbench.action.openSettings', 'robotstudio.ai');
    }),
  );

  const chatProvider = new RobotStudioChatProvider(context, gateway);
  chatProvider.register(context);
  registerRobotStudioMcp(context).catch((error) => {
    console.warn('RobotStudio MCP registration skipped:', error);
  });

  const status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 50);
  status.text = '$(circuit-board) RobotStudio';
  status.tooltip = 'Open the RobotStudio visual workbench';
  status.command = 'robotstudio.openWorkbench';
  status.show();
  context.subscriptions.push(status);

  context.subscriptions.push(
    vscode.workspace.onDidChangeConfiguration((event) => {
      if (event.affectsConfiguration('robotstudio.gatewayUrl')) {
        gateway = new GatewayRpc(vscode.workspace.getConfiguration('robotstudio').get<string>('gatewayUrl', 'ws://127.0.0.1:8765'));
      }
    }),
  );
}

async function startGateway(context: vscode.ExtensionContext) {
  const projectRoot = path.resolve(context.extensionPath, '..');
  const script = path.join(projectRoot, 'scripts', 'start-gateway.ps1');
  const terminal = vscode.window.createTerminal({ name: 'RobotStudio Gateway', cwd: projectRoot });
  terminal.show();
  if (fs.existsSync(script)) {
    terminal.sendText(`powershell -ExecutionPolicy Bypass -File "${script}"`);
  } else {
    terminal.sendText('Write-Host "Gateway script not found; install the RobotStudio extension from the project workspace."');
  }
}

export function deactivate() {
  gateway?.close();
}
