import * as vscode from 'vscode';
import type { GatewayRpc } from './gateway';

/**
 * Registers a VS Code language-model provider backed by the RobotStudio gateway.
 * The public API surface has evolved across VS Code releases, so registration and
 * streaming adaptation are intentionally guarded at runtime.
 */
export class RobotStudioChatProvider {
  constructor(
    private readonly context: vscode.ExtensionContext,
    private readonly gateway: GatewayRpc,
  ) {}

  register(context: vscode.ExtensionContext) {
    const lm = vscode.lm as typeof vscode.lm & {
      registerLanguageModelChatProvider?: (vendor: string, provider: unknown) => vscode.Disposable;
    };
    if (!lm.registerLanguageModelChatProvider) {
      console.info('RobotStudio: LanguageModelChatProvider API is unavailable in this VS Code build.');
      return;
    }
    const provider = {
      provideLanguageModelChatInformation: async () => {
        const config = vscode.workspace.getConfiguration('robotstudio');
        const model = config.get<string>('ai.model', 'gpt-4.1-mini');
        return [{
          id: model,
          name: `RobotStudio · ${model}`,
          family: 'robotstudio',
          version: '0.1.0',
          maxInputTokens: 128000,
          maxOutputTokens: 8192,
          capabilities: { toolCalling: true, imageInput: false },
        }];
      },
      provideLanguageModelChatResponse: async (
        model: { id: string },
        messages: Array<{ role: string; content: Array<{ value?: string }> | string }>,
        _options: unknown,
        progress: { report: (part: unknown) => void },
        token: vscode.CancellationToken,
      ) => {
        const config = vscode.workspace.getConfiguration('robotstudio');
        const apiKey = await this.context.secrets.get('robotstudio.ai.apiKey') ?? '';
        const normalized = messages.map((message) => ({
          role: message.role === 'assistant' ? 'assistant' : message.role === 'system' ? 'system' : 'user',
          content: typeof message.content === 'string'
            ? message.content
            : message.content.map((part) => part.value ?? '').join(''),
        }));
        if (token.isCancellationRequested) return;
        const result = await this.gateway.request<{ content: string }>('ai.chat', {
          provider: config.get<string>('ai.provider', 'openai'),
          baseUrl: config.get<string>('ai.baseUrl', 'https://api.openai.com/v1'),
          model: model.id,
          apiKey,
          messages: normalized,
          context: { workspace: vscode.workspace.workspaceFolders?.map((folder) => folder.uri.fsPath) ?? [] },
        }, 120000);
        if (token.isCancellationRequested) return;
        progress.report({ kind: 'text', value: result.content });
      },
      provideTokenCount: async (_model: unknown, text: unknown) => {
        const value = typeof text === 'string' ? text : JSON.stringify(text);
        return Math.max(1, Math.ceil(value.length / 4));
      },
    };
    context.subscriptions.push(lm.registerLanguageModelChatProvider('robotstudio', provider));
  }
}
