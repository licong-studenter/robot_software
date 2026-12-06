import {
  Activity,
  Box,
  FilePlus2,
  FolderPlus,
  Hammer,
  LoaderCircle,
  PackagePlus,
  Play,
  RefreshCw,
  RotateCcw,
  Square,
  TerminalSquare,
  Trash2,
} from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';
import type {
  CommandCategory,
  CommandContext,
  CommandDefinition,
  CommandInstance,
  CommandParameter,
  ProjectRecord,
} from '../types';

type CommandForms = Record<string, Record<string, string>>;

export function CommandWorkspace() {
  const gatewayStatus = useStudioStore((state) => state.gatewayStatus);
  const currentProject = useStudioStore((state) => state.currentProject);
  const setCurrentProject = useStudioStore((state) => state.setCurrentProject);
  const refreshProject = useStudioStore((state) => state.refreshProject);
  const setSim = useStudioStore((state) => state.setSim);
  const setBottomTab = useStudioStore((state) => state.setBottomTab);
  const addLog = useStudioStore((state) => state.addLog);
  const [category, setCategory] = useState<CommandCategory>('run');
  const [definitions, setDefinitions] = useState<CommandDefinition[]>([]);
  const [context, setContext] = useState<CommandContext | null>(null);
  const [instances, setInstances] = useState<CommandInstance[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [logs, setLogs] = useState<string[]>([]);
  const [forms, setForms] = useState<CommandForms>({});
  const [busyCommand, setBusyCommand] = useState('');
  const [resourceBusy, setResourceBusy] = useState('');
  const [selectedTemplate, setSelectedTemplate] = useState('');
  const [packageForm, setPackageForm] = useState({ name: 'my_package', buildType: 'ament_python' });
  const [nodeForm, setNodeForm] = useState({ packageName: '', name: 'my_node', language: 'python' });
  const [launchForm, setLaunchForm] = useState({ packageName: '', name: 'my_launch' });
  const [sceneName, setSceneName] = useState('my_scene');
  const mainRef = useRef<HTMLDivElement>(null);

  const loadCatalog = async () => {
    try {
      const [catalog, nextContext] = await Promise.all([
        gateway.request<CommandDefinition[]>('commands.catalog'),
        gateway.request<CommandContext>('commands.context'),
      ]);
      setDefinitions(catalog);
      setContext(nextContext);
      const packageName = nextContext.project?.packages[0]?.name ?? '';
      setNodeForm((value) => ({ ...value, packageName: value.packageName || packageName }));
      setLaunchForm((value) => ({ ...value, packageName: value.packageName || packageName }));
      setSelectedTemplate((value) => value || catalog.find((item) => item.category === 'run')?.id || '');
      setForms((current) => {
        const next = { ...current };
        for (const definition of catalog) {
          const values = { ...(next[definition.id] ?? {}) };
          for (const parameter of definition.parameters) {
            if (parameter.type === 'select' && !values[parameter.key]) {
              const options = optionValues(nextContext, parameter);
              values[parameter.key] = options[0]?.id ?? '';
            }
            if (parameter.type === 'textarea' && !values[parameter.key] && parameter.key === 'request') {
              values[parameter.key] = '{}';
            }
          }
          next[definition.id] = values;
        }
        return next;
      });
    } catch (error) {
      addLog(`命令目录加载失败：${(error as Error).message}`, 'error');
    }
  };

  const refreshInstances = async () => {
    try {
      const result = await gateway.request<CommandInstance[]>('commands.list');
      setInstances(result);
      setSelectedId((value) => value || result[0]?.id || null);
    } catch {
      // The command page remains usable while the gateway reconnects.
    }
  };

  useEffect(() => {
    if (gatewayStatus !== 'connected') return;
    void loadCatalog();
    void refreshInstances();
  }, [gatewayStatus, currentProject?.path]);

  useEffect(() => {
    if (gatewayStatus !== 'connected') return;
    const timer = window.setInterval(() => void refreshInstances(), 1200);
    return () => window.clearInterval(timer);
  }, [gatewayStatus]);

  useEffect(() => {
    mainRef.current?.scrollTo({ top: 0 });
  }, [category]);

  useEffect(() => {
    if (gatewayStatus !== 'connected' || !selectedId) {
      setLogs([]);
      return;
    }
    let cancelled = false;
    let timer = 0;
    const poll = async () => {
      try {
        const result = await gateway.request<{ lines: string[] }>('commands.logs', { instanceId: selectedId, tail: 600 });
        if (!cancelled) setLogs(result.lines);
      } catch {
        // Ignore transient reconnects while the command page is open.
      }
      if (!cancelled) timer = window.setTimeout(poll, 900);
    };
    void poll();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [gatewayStatus, selectedId]);

  const selectedInstance = instances.find((item) => item.id === selectedId) ?? null;
  const visibleDefinitions = useMemo(
    () => definitions.filter((item) => item.category === category),
    [category, definitions],
  );
  const templateDefinition = definitions.find((item) => item.id === selectedTemplate);

  const runCommand = async (definition: CommandDefinition) => {
    const values = forms[definition.id] ?? {};
    const missing = definition.parameters.some((parameter) => parameter.required && !String(values[parameter.key] ?? '').trim());
    if (missing || !commandReady(definition, context, values)) return;
    setBusyCommand(definition.id);
    try {
      const params = {
        ...values,
        ...(definition.id === 'mujoco.load' && context?.mjcf ? { xmlPath: context.mjcf.path } : {}),
      };
      const instance = await gateway.request<CommandInstance>('commands.start', {
        commandId: definition.id,
        params,
      }, 30000);
      if (instance.kind === 'sim-action' && instance.result) setSim(instance.result);
      setSelectedId(instance.id);
      setBottomTab('logs');
      addLog(`命令已启动：${definition.label}`, 'success');
      await refreshInstances();
    } catch (error) {
      addLog(`命令启动失败：${(error as Error).message}`, 'error');
    } finally {
      setBusyCommand('');
    }
  };

  const stopInstance = async () => {
    if (!selectedInstance || selectedInstance.kind !== 'process') return;
    try {
      await gateway.request('commands.stop', { instanceId: selectedInstance.id });
      await refreshInstances();
      addLog(`命令已停止：${selectedInstance.label}`, 'info');
    } catch (error) {
      addLog(`停止命令失败：${(error as Error).message}`, 'error');
    }
  };

  const restartInstance = async () => {
    if (!selectedInstance) return;
    try {
      const instance = await gateway.request<CommandInstance>('commands.restart', { instanceId: selectedInstance.id }, 30000);
      setSelectedId(instance.id);
      await refreshInstances();
      addLog(`命令已重启：${selectedInstance.label}`, 'success');
    } catch (error) {
      addLog(`重启命令失败：${(error as Error).message}`, 'error');
    }
  };

  const clearLogs = async () => {
    if (!selectedInstance) return;
    try {
      await gateway.request('commands.clear', { instanceId: selectedInstance.id });
      setLogs([]);
    } catch (error) {
      addLog(`清空日志失败：${(error as Error).message}`, 'error');
    }
  };

  const createResource = async (kind: string, request: Record<string, unknown>) => {
    setResourceBusy(kind);
    try {
      const result = await gateway.request<{ project: ProjectRecord; path: string }>(kind, request, 60000);
      setCurrentProject(result.project);
      refreshProject();
      addLog(`资源已创建：${result.path}`, 'success');
      await loadCatalog();
    } catch (error) {
      addLog(`资源创建失败：${(error as Error).message}`, 'error');
    } finally {
      setResourceBusy('');
    }
  };

  return (
    <section className="command-workspace">
      <div className="command-topbar">
        <div className="command-category-nav">
          <button className={category === 'run' ? 'active' : ''} onClick={() => setCategory('run')}><Play size={14} />运行</button>
          <button className={category === 'diagnose' ? 'active' : ''} onClick={() => setCategory('diagnose')}><Activity size={14} />诊断</button>
          <button className={category === 'new' ? 'active' : ''} onClick={() => setCategory('new')}><FolderPlus size={14} />新建</button>
        </div>
        <div className="command-topbar-actions">
          <span>{context?.project ? context.project.name : '未打开项目'}</span>
          <button className="icon-button" title="刷新命令目录" onClick={() => void loadCatalog()}><RefreshCw size={14} /></button>
        </div>
      </div>

      <div className="command-layout">
        <div className="command-main" ref={mainRef}>
          {category !== 'new' && (
            <>
              {['project', 'ros', 'mujoco'].map((group) => {
                const commands = visibleDefinitions.filter((item) => item.group === group);
                if (!commands.length) return null;
                return (
                  <div className="command-section" key={group}>
                    <div className="command-section-title">
                      <span>{group === 'project' ? '项目' : group === 'ros' ? 'ROS 2' : 'MuJoCo'}</span>
                      <small>{commands.length} 个命令</small>
                    </div>
                    <div className="command-card-grid">
                      {commands.map((definition) => (
                        <CommandCard
                          key={definition.id}
                          definition={definition}
                          context={context}
                          values={forms[definition.id] ?? {}}
                          busy={busyCommand === definition.id}
                          onValues={(values) => setForms((current) => ({ ...current, [definition.id]: values }))}
                          onRun={() => void runCommand(definition)}
                        />
                      ))}
                    </div>
                  </div>
                );
              })}
            </>
          )}

          {category === 'new' && (
            <NewResourcePanel
              context={context}
              packageForm={packageForm}
              setPackageForm={setPackageForm}
              nodeForm={nodeForm}
              setNodeForm={setNodeForm}
              launchForm={launchForm}
              setLaunchForm={setLaunchForm}
              sceneName={sceneName}
              setSceneName={setSceneName}
              busy={resourceBusy}
              onCreatePackage={() => void createResource('workspace.resource.createPackage', {
                packageName: packageForm.name,
                buildType: packageForm.buildType,
              })}
              onCreateNode={() => void createResource('workspace.resource.createNode', {
                packageName: nodeForm.packageName,
                nodeName: nodeForm.name,
                language: nodeForm.language,
              })}
              onCreateLaunch={() => void createResource('workspace.resource.createLaunch', {
                packageName: launchForm.packageName,
                fileName: launchForm.name,
              })}
              onCreateMjcf={() => void createResource('workspace.resource.createMjcf', { sceneName })}
              definitions={definitions}
              selectedTemplate={selectedTemplate}
              setSelectedTemplate={setSelectedTemplate}
              templateDefinition={templateDefinition}
              forms={forms}
              setForms={setForms}
              onRunTemplate={() => templateDefinition && void runCommand(templateDefinition)}
              busyCommand={busyCommand}
            />
          )}
        </div>

        <aside className="command-console">
          <div className="command-instance-list">
            <div className="command-console-head">
              <div><TerminalSquare size={14} /><span>命令任务</span><small>{instances.length}</small></div>
            </div>
            {instances.length === 0 && <div className="command-empty">点击命令按钮后，进程和输出会显示在这里。</div>}
            {instances.map((instance) => (
              <button
                key={instance.id}
                className={`command-instance ${selectedId === instance.id ? 'active' : ''}`}
                onClick={() => setSelectedId(instance.id)}
              >
                <span className={`run-dot ${instance.running ? 'running' : instance.exitCode === 0 ? 'completed' : instance.exitCode == null ? 'idle' : 'failed'}`} />
                <div><strong>{instance.label}</strong><small>{instance.kind === 'sim-action' ? 'MuJoCo 动作' : instance.running ? '运行中' : `退出码 ${instance.exitCode ?? '—'}`}</small></div>
              </button>
            ))}
          </div>
          <div className="command-terminal">
            <div className="command-terminal-head">
              <div><strong>{selectedInstance?.label ?? '输出'}</strong><small>{selectedInstance?.command ?? '选择任务查看日志'}</small></div>
              <div>
                <button className="mini-button" title="重启" onClick={() => void restartInstance()} disabled={!selectedInstance}><RotateCcw size={13} /></button>
                <button className="mini-button" title="停止" onClick={() => void stopInstance()} disabled={!selectedInstance?.running}><Square size={12} /></button>
                <button className="mini-button" title="清空日志" onClick={() => void clearLogs()} disabled={!selectedInstance}><Trash2 size={13} /></button>
              </div>
            </div>
            <pre className="command-log">
              {logs.length ? logs.join('\n') : selectedInstance?.result ? JSON.stringify(selectedInstance.result, null, 2) : '$ 等待命令输出…'}
            </pre>
          </div>
        </aside>
      </div>
    </section>
  );
}

function commandReady(definition: CommandDefinition, context: CommandContext | null, values: Record<string, string>) {
  if (definition.id === 'mujoco.viewer' && !context?.mjcf) return false;
  return definition.parameters.every((parameter) => {
    if (!parameter.required) return true;
    if (parameter.type === 'select') return Boolean(optionValues(context, parameter).find((option) => option.id === values[parameter.key]));
    return Boolean(String(values[parameter.key] ?? '').trim());
  });
}

function optionValues(context: CommandContext | null, parameter: CommandParameter) {
  if (!context || !parameter.optionsKey) return [];
  return context[parameter.optionsKey] ?? [];
}

function CommandCard({
  definition,
  context,
  values,
  busy,
  onValues,
  onRun,
}: {
  definition: CommandDefinition;
  context: CommandContext | null;
  values: Record<string, string>;
  busy: boolean;
  onValues: (values: Record<string, string>) => void;
  onRun: () => void;
}) {
  const ready = commandReady(definition, context, values);
  const Icon = definition.group === 'mujoco' ? Box : definition.group === 'project' ? Hammer : TerminalSquare;
  return (
    <article className={`command-card ${definition.longRunning ? 'long-running' : ''}`}>
      <div className="command-card-head">
        <span className="command-icon"><Icon size={15} /></span>
        <div><strong>{definition.label}</strong><small>{definition.description}</small></div>
      </div>
      {definition.parameters.map((parameter) => (
        <CommandParameterField
          key={parameter.key}
          parameter={parameter}
          context={context}
          value={values[parameter.key] ?? ''}
          onChange={(value) => onValues({ ...values, [parameter.key]: value })}
        />
      ))}
      <div className="command-card-footer">
        <span>{definition.longRunning ? '长期进程' : definition.kind === 'sim-action' ? '内置动作' : '一次性命令'}</span>
        <button className="primary-button small" onClick={onRun} disabled={busy || !ready}>
          {busy ? <LoaderCircle size={13} className="spin" /> : <Play size={13} fill="currentColor" />}运行
        </button>
      </div>
    </article>
  );
}

function CommandParameterField({
  parameter,
  context,
  value,
  onChange,
}: {
  parameter: CommandParameter;
  context: CommandContext | null;
  value: string;
  onChange: (value: string) => void;
}) {
  if (parameter.type === 'select') {
    const options = optionValues(context, parameter);
    return (
      <label className="command-field">
        <span>{parameter.label}</span>
        <select value={value} onChange={(event) => onChange(event.target.value)}>
          {options.length === 0 && <option value="">当前项目没有可用选项</option>}
          {options.map((option) => <option value={option.id} key={option.id}>{option.label}</option>)}
        </select>
      </label>
    );
  }
  if (parameter.type === 'textarea') {
    return (
      <label className="command-field">
        <span>{parameter.label}</span>
        <textarea value={value} placeholder={parameter.placeholder} onChange={(event) => onChange(event.target.value)} rows={3} />
      </label>
    );
  }
  return (
    <label className="command-field">
      <span>{parameter.label}</span>
      <input value={value} placeholder={parameter.placeholder} onChange={(event) => onChange(event.target.value)} />
    </label>
  );
}

function NewResourcePanel({
  context,
  packageForm,
  setPackageForm,
  nodeForm,
  setNodeForm,
  launchForm,
  setLaunchForm,
  sceneName,
  setSceneName,
  busy,
  onCreatePackage,
  onCreateNode,
  onCreateLaunch,
  onCreateMjcf,
  definitions,
  selectedTemplate,
  setSelectedTemplate,
  templateDefinition,
  forms,
  setForms,
  onRunTemplate,
  busyCommand,
}: {
  context: CommandContext | null;
  packageForm: { name: string; buildType: string };
  setPackageForm: (value: { name: string; buildType: string }) => void;
  nodeForm: { packageName: string; name: string; language: string };
  setNodeForm: (value: { packageName: string; name: string; language: string }) => void;
  launchForm: { packageName: string; name: string };
  setLaunchForm: (value: { packageName: string; name: string }) => void;
  sceneName: string;
  setSceneName: (value: string) => void;
  busy: string;
  onCreatePackage: () => void;
  onCreateNode: () => void;
  onCreateLaunch: () => void;
  onCreateMjcf: () => void;
  definitions: CommandDefinition[];
  selectedTemplate: string;
  setSelectedTemplate: (value: string) => void;
  templateDefinition: CommandDefinition | undefined;
  forms: CommandForms;
  setForms: (updater: (current: CommandForms) => CommandForms) => void;
  onRunTemplate: () => void;
  busyCommand: string;
}) {
  const packages = context?.project?.packages ?? [];
  return (
    <div className="resource-create-page">
      <div className="resource-form-grid">
        <article className="resource-form-card">
          <div className="resource-form-title"><PackagePlus size={16} /><div><strong>新建 ROS Package</strong><small>创建官方 ament_python 或 ament_cmake 最小包。</small></div></div>
          <label className="command-field"><span>Package 名称</span><input value={packageForm.name} onChange={(event) => setPackageForm({ ...packageForm, name: event.target.value })} /></label>
          <label className="command-field"><span>构建类型</span><select value={packageForm.buildType} onChange={(event) => setPackageForm({ ...packageForm, buildType: event.target.value })}><option value="ament_python">ament_python</option><option value="ament_cmake">ament_cmake</option></select></label>
          <button className="primary-button" onClick={onCreatePackage} disabled={!context?.project || busy === 'workspace.resource.createPackage'}>{busy === 'workspace.resource.createPackage' ? <LoaderCircle size={14} className="spin" /> : <PackagePlus size={14} />}创建 Package</button>
        </article>

        <article className="resource-form-card">
          <div className="resource-form-title"><FilePlus2 size={16} /><div><strong>新建节点骨架</strong><small>只生成可编译 Node 和 main，不包含通信示例。</small></div></div>
          <label className="command-field"><span>目标 Package</span><select value={nodeForm.packageName} onChange={(event) => setNodeForm({ ...nodeForm, packageName: event.target.value })}>{packages.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}</select></label>
          <div className="resource-inline-fields">
            <label className="command-field"><span>节点名称</span><input value={nodeForm.name} onChange={(event) => setNodeForm({ ...nodeForm, name: event.target.value })} /></label>
            <label className="command-field"><span>语言</span><select value={nodeForm.language} onChange={(event) => setNodeForm({ ...nodeForm, language: event.target.value })}><option value="python">Python</option><option value="cpp">C++</option></select></label>
          </div>
          <button className="primary-button" onClick={onCreateNode} disabled={!packages.length || busy === 'workspace.resource.createNode'}>{busy === 'workspace.resource.createNode' ? <LoaderCircle size={14} className="spin" /> : <FilePlus2 size={14} />}创建节点</button>
        </article>

        <article className="resource-form-card">
          <div className="resource-form-title"><FolderPlus size={16} /><div><strong>新建 Launch 文件</strong><small>生成最小 LaunchDescription。</small></div></div>
          <label className="command-field"><span>目标 Package</span><select value={launchForm.packageName} onChange={(event) => setLaunchForm({ ...launchForm, packageName: event.target.value })}>{packages.map((item) => <option key={item.name} value={item.name}>{item.name}</option>)}</select></label>
          <label className="command-field"><span>文件名称</span><input value={launchForm.name} onChange={(event) => setLaunchForm({ ...launchForm, name: event.target.value })} /></label>
          <button className="primary-button" onClick={onCreateLaunch} disabled={!packages.length || busy === 'workspace.resource.createLaunch'}>{busy === 'workspace.resource.createLaunch' ? <LoaderCircle size={14} className="spin" /> : <FolderPlus size={14} />}创建 Launch</button>
        </article>

        <article className="resource-form-card">
          <div className="resource-form-title"><Box size={16} /><div><strong>新建 MuJoCo 场景</strong><small>生成包含世界、灯光和地面的 MJCF 骨架。</small></div></div>
          <label className="command-field"><span>场景名称</span><input value={sceneName} onChange={(event) => setSceneName(event.target.value)} /></label>
          <button className="primary-button" onClick={onCreateMjcf} disabled={!context?.project || busy === 'workspace.resource.createMjcf'}>{busy === 'workspace.resource.createMjcf' ? <LoaderCircle size={14} className="spin" /> : <Box size={14} />}创建场景</button>
        </article>
      </div>

      <article className="command-template-builder">
        <div className="resource-form-title"><TerminalSquare size={16} /><div><strong>从命令模板新建任务</strong><small>选择命令、填写参数并立即加入任务列表。</small></div></div>
        <label className="command-field"><span>命令模板</span><select value={selectedTemplate} onChange={(event) => setSelectedTemplate(event.target.value)}>{definitions.map((item) => <option key={item.id} value={item.id}>{item.category} · {item.label}</option>)}</select></label>
        {templateDefinition && (
          <CommandCard
            definition={templateDefinition}
            context={context}
            values={forms[templateDefinition.id] ?? {}}
            busy={busyCommand === templateDefinition.id}
            onValues={(values) => setForms((current) => ({ ...current, [templateDefinition.id]: values }))}
            onRun={onRunTemplate}
          />
        )}
      </article>
    </div>
  );
}
