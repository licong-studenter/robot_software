import * as vscode from 'vscode';
import * as path from 'node:path';

export async function registerRobotStudioMcp(context: vscode.ExtensionContext): Promise<void> {
  const lm = vscode.lm as typeof vscode.lm & {
    registerMcpServerDefinitionProvider?: (id: string, provider: unknown) => vscode.Disposable;
  };
  if (!lm.registerMcpServerDefinitionProvider) {
    console.info('RobotStudio: MCP server definition API is unavailable in this VS Code build.');
    return;
  }
  const projectRoot = path.resolve(context.extensionPath, '..');
  const provider = {
    provideMcpServerDefinitions: async () => [{
      label: 'RobotStudio ROS 2 Gateway',
      command: 'C:\\dev\\rolling\\.pixi\\envs\\default\\python.exe',
      args: [path.join(projectRoot, 'mcp', 'robotstudio_mcp.py')],
      env: {
        PYTHONPATH: 'C:\\dev\\rolling\\Lib\\site-packages',
        ROBOTSTUDIO_PROJECT_ROOT: projectRoot,
      },
    }],
    resolveMcpServerDefinition: async (server: unknown) => server,
  };
  context.subscriptions.push(lm.registerMcpServerDefinitionProvider('robotstudio.mcp', provider));
}
