import { Bot, Check, ChevronDown, Code2, Copy, CornerDownLeft, KeyRound, LoaderCircle, RotateCcw, Settings2, Sparkles, Wand2 } from 'lucide-react';
import { useMemo, useRef, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';
import type { ChatMessage } from '../types';

export function AIChatPanel({ compact = false }: { compact?: boolean }) {
  const messages = useStudioStore((state) => state.messages);
  const addMessage = useStudioStore((state) => state.addMessage);
  const updateMessage = useStudioStore((state) => state.updateMessage);
  const addLog = useStudioStore((state) => state.addLog);
  const provider = useStudioStore((state) => state.aiProvider);
  const model = useStudioStore((state) => state.aiModel);
  const baseUrl = useStudioStore((state) => state.aiBaseUrl);
  const apiKey = useStudioStore((state) => state.aiApiKey);
  const setAiConfig = useStudioStore((state) => state.setAiConfig);
  const applyRosGraph = useStudioStore((state) => state.applyRosGraph);
  const rosNodes = useStudioStore((state) => state.rosNodes);
  const rosEdges = useStudioStore((state) => state.rosEdges);
  const selectedModelContext = useStudioStore((state) => state.selectedModelContext);
  const currentProject = useStudioStore((state) => state.currentProject);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);

  const context = useMemo(() => ({
    graph: {
      version: 1,
      name: currentProject?.packages.find((item) => item.role === 'application')?.name
        ?? (currentProject ? `${currentProject.name}_application` : 'project_application'),
      nodes: rosNodes.map((node) => ({ id: node.id, type: node.data.nodeType, label: node.data.label, params: node.data.params })),
      edges: rosEdges.map((edge) => ({ id: edge.id, from: edge.source, to: edge.target, kind: 'topic' })),
    },
    rosDistro: 'rolling',
    workspace: currentProject?.path ?? 'C:\\dev\\robotstudio_demo',
    selectedModel: selectedModelContext,
  }), [currentProject, rosEdges, rosNodes, selectedModelContext]);

  const send = async () => {
    const text = input.trim();
    if (!text || sending) return;
    const userMessage: ChatMessage = { id: `u-${Date.now()}`, role: 'user', content: text };
    addMessage(userMessage);
    setInput('');
    setSending(true);
    const assistantId = `a-${Date.now()}`;
    addMessage({ id: assistantId, role: 'assistant', content: '' });
    try {
      const history = [...messages, userMessage].map(({ role, content }) => ({ role, content }));
      const result = await gateway.request<{ content: string }>('ai.chat', {
        provider,
        model,
        baseUrl,
        apiKey,
        messages: history,
        context,
      }, 120000);
      const content = result.content;
      const patch = extractPatch(content);
      updateMessage(assistantId, { content, pendingPatch: patch ?? undefined });
    } catch (error) {
      updateMessage(assistantId, { content: '', error: (error as Error).message });
    } finally {
      setSending(false);
      requestAnimationFrame(() => scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' }));
    }
  };

  const applyPatch = async (message: ChatMessage) => {
    if (!message.pendingPatch) return;
    const result = await gateway.request<{ valid: boolean; errors: string[] }>('graph.validate', {
      graph: message.pendingPatch,
      kind: 'robot',
    });
    if (result.valid) {
      applyRosGraph(message.pendingPatch);
      updateMessage(message.id, { content: `${message.content}\n\n已通过 Schema 校验并应用到当前 ROS 图。`, pendingPatch: undefined });
      addLog('AI 图修改已通过 Schema 校验并应用。', 'success');
    } else {
      updateMessage(message.id, { content: `${message.content}\n\n校验失败：${result.errors.join('; ')}` });
    }
  };

  return (
    <section className={`ai-panel ${compact ? 'compact' : ''}`}>
      <div className="ai-header">
        <div>
          <span className="panel-kicker">AI 工作台</span>
          <h2>和你的机器人工作区对话</h2>
        </div>
        <div className="ai-header-actions">
          <button className="model-picker" onClick={() => setSettingsOpen((value) => !value)}>
            <span className="model-dot" />
            <span>{provider === 'ollama' ? 'Local' : 'Cloud'} · {model}</span>
            <ChevronDown size={13} />
          </button>
          <button className="icon-button" onClick={() => setSettingsOpen((value) => !value)}><Settings2 size={15} /></button>
        </div>
      </div>
      {settingsOpen && (
        <div className="ai-settings">
          <div className="segmented">
            <button className={provider === 'openai' ? 'active' : ''} onClick={() => setAiConfig({ aiProvider: 'openai', aiBaseUrl: 'https://api.openai.com/v1', aiModel: 'gpt-4.1-mini' })}>云端 API</button>
            <button className={provider === 'ollama' ? 'active' : ''} onClick={() => setAiConfig({ aiProvider: 'ollama', aiBaseUrl: 'http://127.0.0.1:11434/v1', aiModel: 'qwen2.5-coder:7b' })}>本地 Ollama</button>
          </div>
          <label className="field"><span>Base URL</span><input value={baseUrl} onChange={(event) => setAiConfig({ aiBaseUrl: event.target.value })} /></label>
          <label className="field"><span>Model</span><input value={model} onChange={(event) => setAiConfig({ aiModel: event.target.value })} /></label>
          {provider === 'openai' && (
            <label className="field"><span><KeyRound size={12} /> API key</span><input type="password" value={apiKey} placeholder="sk-…" onChange={(event) => setAiConfig({ aiApiKey: event.target.value })} /></label>
          )}
          <p className="settings-note">密钥由本地网关转发，仅保存在当前界面内存中。</p>
        </div>
      )}
      <div className="ai-context-strip">
        <span><Code2 size={13} /> 当前项目 {currentProject?.name ?? 'robotstudio_demo'}</span>
        <span><Bot size={13} /> ROS 2 rolling</span>
        <span><Sparkles size={13} /> 6 个节点</span>
      </div>
      <div className="starter-prompts">
        {[
          '解释当前 ROS 图的通信链路',
          '新增一个订阅 /scan 的避障节点',
          '为 Pendulum 生成 PPO 训练图',
          '检查当前图的安全风险',
        ].map((prompt) => (
          <button key={prompt} onClick={() => setInput(prompt)}>{prompt}</button>
        ))}
      </div>
      <div className="chat-scroll" ref={scrollRef}>
        {messages.map((message) => (
          <article className={`chat-message ${message.role}`} key={message.id}>
            <div className="message-avatar">{message.role === 'user' ? '你' : <Bot size={15} />}</div>
            <div className="message-body">
              <div className="message-role">{message.role === 'user' ? 'You' : 'RobotStudio AI'}</div>
              {message.error ? (
                <div className="message-error"><span>{message.error}</span><button onClick={() => addLog('AI 请求失败。', 'error')}><RotateCcw size={13} />重试</button></div>
              ) : (
                <div className="message-content">{message.content || <span className="typing"><i /><i /><i /></span>}</div>
              )}
              {message.pendingPatch && (
                <div className="patch-card">
                  <div><Check size={13} />检测到图修改提案</div>
                  <button className="primary-button small" onClick={() => applyPatch(message)}><Wand2 size={13} />校验并应用</button>
                </div>
              )}
              {message.role === 'assistant' && message.content && (
                <div className="message-tools">
                  <button><Copy size={12} />复制</button>
                  <button onClick={() => setInput(message.content)}><RotateCcw size={12} />插入</button>
                </div>
              )}
            </div>
          </article>
        ))}
      </div>
      <div className="ai-composer">
        <div className="composer-box">
          <textarea
            value={input}
            onChange={(event) => setInput(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                void send();
              }
            }}
            placeholder="描述要构建的 ROS 节点、训练流程，或询问当前图的通信链路…"
            rows={3}
          />
          <div className="composer-actions">
            <div className="composer-context"><Sparkles size={12} />包含当前图上下文</div>
            <button className="send-button" onClick={() => void send()} disabled={sending || !input.trim()}>
              {sending ? <LoaderCircle size={15} className="spin" /> : <CornerDownLeft size={15} />}
              {sending ? '生成中' : '发送'}
            </button>
          </div>
        </div>
        <p className="composer-hint">AI 可能出错。运动、构建与启动操作需要确认。</p>
      </div>
    </section>
  );
}

function extractPatch(content: string): Record<string, unknown> | null {
  const block = content.match(/```(?:json)?\s*([\s\S]*?)```/);
  if (!block) return null;
  try {
    const parsed = JSON.parse(block[1]);
    return parsed && parsed.version === 1 && Array.isArray(parsed.nodes) && Array.isArray(parsed.edges) ? parsed : null;
  } catch {
    return null;
  }
}
