import Editor, { type BeforeMount } from '@monaco-editor/react';
import { Code2, Hammer, Play, RefreshCw, Save, Workflow, X } from 'lucide-react';
import { useState } from 'react';
import { gateway } from '../api/gateway';
import { buildRosGraphDocument } from '../lib/rosGraph';
import { useStudioStore } from '../stores/studioStore';

const defineRobotStudioTheme: BeforeMount = (monaco) => {
  monaco.editor.defineTheme('robotstudio-light', {
    base: 'vs',
    inherit: true,
    rules: [
      { token: 'comment', foreground: '7A8797', fontStyle: 'italic' },
      { token: 'keyword', foreground: '006EDB', fontStyle: 'bold' },
      { token: 'string', foreground: '2A7D4F' },
      { token: 'number', foreground: 'A35200' },
      { token: 'type', foreground: '006C8F' },
      { token: 'function', foreground: '5B49A8' },
      { token: 'variable', foreground: '17202B' },
    ],
    colors: {
      'editor.background': '#F8FBFF',
      'editor.foreground': '#243247',
      'editorLineNumber.foreground': '#9AA8B7',
      'editorLineNumber.activeForeground': '#52647A',
      'editor.lineHighlightBackground': '#EDF4FC',
      'editor.selectionBackground': '#CDE5FF',
      'editor.inactiveSelectionBackground': '#E3F0FC',
      'editorCursor.foreground': '#0071E3',
      'editorIndentGuide.background1': '#E1E9F1',
      'editorIndentGuide.activeBackground1': '#B7C8D8',
      'editorBracketMatch.background': '#DDEBFA',
      'editorBracketMatch.border': '#8AB8E8',
      'editorWidget.background': '#F8FBFF',
      'editorWidget.border': '#D8E3EE',
      'editorSuggestWidget.background': '#F8FBFF',
      'editorSuggestWidget.border': '#D8E3EE',
      'editorSuggestWidget.selectedBackground': '#E1EFFD',
    },
  });
};

export function CodePane() {
  const rosNodes = useStudioStore((state) => state.rosNodes);
  const rosEdges = useStudioStore((state) => state.rosEdges);
  const language = useStudioStore((state) => state.codeLanguage);
  const addLog = useStudioStore((state) => state.addLog);
  const applyRosGraph = useStudioStore((state) => state.applyRosGraph);
  const currentProject = useStudioStore((state) => state.currentProject);
  const workspaceFile = useStudioStore((state) => state.workspaceFile);
  const updateWorkspaceFile = useStudioStore((state) => state.updateWorkspaceFile);
  const closeWorkspaceFile = useStudioStore((state) => state.closeWorkspaceFile);
  const openWorkspaceFile = useStudioStore((state) => state.openWorkspaceFile);
  const setGraphSyncStatus = useStudioStore((state) => state.setGraphSyncStatus);
  const graphSyncStatus = useStudioStore((state) => state.graphSyncStatus);
  const setGraphDirty = useStudioStore((state) => state.setGraphDirty);
  const refreshProject = useStudioStore((state) => state.refreshProject);
  const [busy, setBusy] = useState(false);
  const applicationPackage = currentProject?.packages.find((item) => item.role === 'application')?.name ?? '';
  const workspaceTarget = currentProject?.path ?? '';
  const graphPackageName = applicationPackage || (currentProject ? `${currentProject.name}_application` : '');

  const graphDocument = () => buildRosGraphDocument(rosNodes, rosEdges, graphPackageName);

  const generateCode = async () => {
    if (!currentProject) {
      addLog('请先创建或打开 ROS 项目。', 'info');
      return null;
    }
    if (!applicationPackage) {
      addLog('当前项目没有 application 包，无法生成图代码。', 'info');
      return null;
    }
    if (rosNodes.length === 0) {
      addLog('当前 ROS 图没有节点，请先添加图形节点。', 'info');
      return null;
    }
    const graph = graphDocument();
    await gateway.request('workspace.graph.save', {
      kind: 'ros',
      graph,
      path: currentProject.path,
    }, 60000);
    setGraphDirty(false);
    const result = await gateway.request<{ package: string; path: string }>('graph.generate', {
      graph,
      workspace: workspaceTarget,
      language,
      packageName: graphPackageName,
    }, 120000);
    const relative = language === 'cpp' ? 'src/graph_node.cpp' : `${applicationPackage}/graph_node.py`;
    const file = await gateway.request<{ path: string; content: string; language: string }>('workspace.readFile', {
      path: `${result.path}\\${relative.replaceAll('/', '\\')}`,
    }, 60000);
    openWorkspaceFile({ ...file, relative });
    setGraphSyncStatus('saved');
    refreshProject();
    addLog(`图代码已写入 ${applicationPackage}：${relative}`, 'success');
    return { result, relative };
  };

  const generate = async () => {
    setBusy(true);
    try {
      await generateCode();
    } catch (error) {
      setGraphSyncStatus('error');
      addLog(`代码生成失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const save = async () => {
    if (!workspaceFile) return;
    setBusy(true);
    try {
      await gateway.request('workspace.writeFile', {
        path: workspaceFile.path,
        content: workspaceFile.content,
      }, 60000);
      refreshProject();
      addLog(`项目文件已保存：${workspaceFile.relative}`, 'success');
    } catch (error) {
      addLog(`代码保存失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const build = async () => {
    setBusy(true);
    try {
      const generated = await generateCode();
      if (!generated || !currentProject) return;
      const process = await gateway.request<{ id: string }>('build.colcon', {
        workspace: workspaceTarget,
        packagesSelect: [generated.result.package],
      });
      addLog(`已启动 ${generated.result.package} 构建：${process.id}`, 'process');
    } catch (error) {
      addLog(`构建失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const syncToGraph = async () => {
    if (!workspaceFile) {
      addLog('请先从项目树打开 Python 或 C++ 文件。', 'info');
      return;
    }
    if (!['python', 'cpp'].includes(workspaceFile.language)) {
      addLog('只有 Python 或 C++ 文件可以同步到 ROS 图。', 'info');
      return;
    }
    setBusy(true);
    try {
      const graph = await gateway.request<Record<string, unknown>>('node.sync.parse', {
        content: workspaceFile.content,
        language: workspaceFile.language,
        source: workspaceFile.path,
      }, 120000);
      applyRosGraph(graph, true);
      setGraphSyncStatus('saving');
      addLog(`代码已回写到 ROS 图：${workspaceFile.relative}`, 'success');
    } catch (error) {
      addLog(`代码同步失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const editorLanguage = workspaceFile?.language ?? (language === 'cpp' ? 'cpp' : 'python');
  const syncLabel = graphSyncStatus === 'saving'
    ? '图保存中'
    : graphSyncStatus === 'code-stale'
      ? '代码待更新'
      : graphSyncStatus === 'error'
        ? '同步失败'
        : workspaceFile
          ? '已打开'
          : '等待项目代码';

  return (
    <section className="code-pane">
      <header className="code-pane-head">
        <div>
          <Code2 size={14} />
          <span>{workspaceFile ? workspaceFile.relative.split('/').pop() : '项目代码'}</span>
          <small className={`code-sync-state sync-${graphSyncStatus}`}>{syncLabel}</small>
        </div>
        <div className="code-actions">
          <button className="ghost-button" onClick={() => void generate()} disabled={busy || !currentProject || !applicationPackage}><RefreshCw size={13} />生成到项目</button>
          <button className="ghost-button" onClick={() => void syncToGraph()} disabled={busy || !workspaceFile}><Workflow size={13} />代码→图</button>
          <button className="ghost-button" onClick={() => void save()} disabled={busy || !workspaceFile}><Save size={13} />保存</button>
          <button className="primary-button small" onClick={() => void build()} disabled={busy || !currentProject || !applicationPackage}><Hammer size={13} />构建</button>
          <button className="icon-button" title="运行"><Play size={13} /></button>
        </div>
      </header>
      {workspaceFile && (
        <div className="code-file-tabs project-file-tabs">
          <button className="active" title={workspaceFile.relative}>{workspaceFile.relative.split('/').pop()}</button>
          <button className="close-project-file" onClick={closeWorkspaceFile} title="关闭项目文件"><X size={11} /></button>
        </div>
      )}
      <div className="code-editor-shell">
        {workspaceFile ? (
          <Editor
            height="100%"
            language={editorLanguage}
            value={workspaceFile.content}
            onChange={(value) => {
              updateWorkspaceFile(value ?? '');
              setGraphSyncStatus('code-stale');
            }}
            beforeMount={defineRobotStudioTheme}
            theme="robotstudio-light"
            options={{
              minimap: { enabled: false },
              fontSize: 12,
              lineHeight: 19,
              fontFamily: '"Cascadia Code", "SFMono-Regular", Consolas, monospace',
              fontLigatures: true,
              scrollBeyondLastLine: false,
              automaticLayout: true,
              tabSize: 4,
              padding: { top: 10 },
              renderLineHighlight: 'all',
              smoothScrolling: true,
            }}
          />
        ) : (
          <div className="code-empty">
            <Code2 size={26} />
            <strong>{currentProject ? '尚未生成项目代码' : '尚未打开 ROS 项目'}</strong>
            <span>{currentProject ? '添加图形节点后点击“生成到项目”，或从左侧项目树打开代码文件。' : '请先在项目页签创建或打开工作区。'}</span>
          </div>
        )}
      </div>
    </section>
  );
}
