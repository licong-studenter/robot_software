import {
  addEdge,
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  ReactFlow,
  type Connection,
  type NodeTypes,
} from '@xyflow/react';
import { Box, Check, Cpu, Download, Gauge, GitFork, Play, Plus, Search, Server, Sparkles, Timer, Upload, Workflow } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { gateway } from '../api/gateway';
import { buildRosGraphDocument } from '../lib/rosGraph';
import { useStudioStore } from '../stores/studioStore';
import { StudioNode } from './StudioNode';

const nodeTypes: NodeTypes = { studio: StudioNode };

const rosPalette = [
  { type: 'publisher', label: 'Publisher', icon: Upload, hint: '话题发布' },
  { type: 'subscriber', label: 'Subscriber', icon: Download, hint: '话题订阅' },
  { type: 'timer', label: 'Timer', icon: Timer, hint: '周期回调' },
  { type: 'service_server', label: 'Service server', icon: Server, hint: '请求 / 响应' },
  { type: 'service_client', label: 'Service client', icon: GitFork, hint: '调用服务' },
  { type: 'action_client', label: 'Action client', icon: Play, hint: '长任务' },
  { type: 'parameter', label: 'Parameter', icon: Gauge, hint: '运行参数' },
  { type: 'python_function', label: 'Python function', icon: Workflow, hint: '自定义逻辑' },
];

const trainPalette = [
  { type: 'environment', label: 'Environment', icon: Box, hint: 'MuJoCo 场景' },
  { type: 'policy', label: 'Policy', icon: Cpu, hint: '策略网络' },
  { type: 'algorithm', label: 'Algorithm', icon: Sparkles, hint: 'PPO / SAC / BC' },
  { type: 'reward', label: 'Reward', icon: Gauge, hint: '奖励函数' },
  { type: 'dataset', label: 'Dataset', icon: Server, hint: '示范数据' },
  { type: 'export', label: 'Export', icon: Download, hint: 'ONNX / ROS 节点' },
];

export function GraphWorkspace({ embedded = false }: { embedded?: boolean }) {
  const graphMode = useStudioStore((state) => state.graphMode);
  const setGraphMode = useStudioStore((state) => state.setGraphMode);
  const rosNodes = useStudioStore((state) => state.rosNodes);
  const rosEdges = useStudioStore((state) => state.rosEdges);
  const trainNodes = useStudioStore((state) => state.trainNodes);
  const trainEdges = useStudioStore((state) => state.trainEdges);
  const onNodesChange = useStudioStore((state) => state.onNodesChange);
  const onEdgesChange = useStudioStore((state) => state.onEdgesChange);
  const onConnectStore = useStudioStore((state) => state.onConnect);
  const addNode = useStudioStore((state) => state.addNode);
  const selectNode = useStudioStore((state) => state.selectNode);
  const selectEdge = useStudioStore((state) => state.selectEdge);
  const addLog = useStudioStore((state) => state.addLog);
  const setBottomTab = useStudioStore((state) => state.setBottomTab);
  const codeLanguage = useStudioStore((state) => state.codeLanguage);
  const currentProject = useStudioStore((state) => state.currentProject);
  const graphReady = useStudioStore((state) => state.graphReady);
  const graphDirty = useStudioStore((state) => state.graphDirty);
  const setGraphDirty = useStudioStore((state) => state.setGraphDirty);
  const graphSyncStatus = useStudioStore((state) => state.graphSyncStatus);
  const setGraphSyncStatus = useStudioStore((state) => state.setGraphSyncStatus);
  const refreshProject = useStudioStore((state) => state.refreshProject);
  const openWorkspaceFile = useStudioStore((state) => state.openWorkspaceFile);
  const [paletteOpen, setPaletteOpen] = useState(() => !window.matchMedia('(max-width: 1240px)').matches);
  const [validating, setValidating] = useState(false);

  useEffect(() => {
    const media = window.matchMedia('(max-width: 1240px)');
    const handleChange = (event: MediaQueryListEvent) => {
      if (event.matches) setPaletteOpen(false);
    };
    media.addEventListener('change', handleChange);
    return () => media.removeEventListener('change', handleChange);
  }, []);

  const activeGraphMode = embedded ? 'train' : graphMode;
  const nodes = activeGraphMode === 'ros' ? rosNodes : trainNodes;
  const edges = activeGraphMode === 'ros' ? rosEdges : trainEdges;
  const palette = activeGraphMode === 'ros' ? rosPalette : trainPalette;
  const applicationPackage = currentProject?.packages.find((item) => item.role === 'application')?.name ?? '';
  const graphPackageName = applicationPackage || 'robotstudio_demo';
  const workspaceTarget = currentProject?.path ?? 'robotstudio_demo';

  const onConnect = useCallback((connection: Connection) => onConnectStore(connection), [onConnectStore]);

  const graphDocument = useMemo(() => {
    if (activeGraphMode === 'ros') return buildRosGraphDocument(rosNodes, rosEdges, graphPackageName);
    return {
      version: 1,
      name: 'ppo_pendulum',
      algorithm: 'PPO',
      environment: { id: 'pendulum', frameSkip: 4, maxEpisodeSteps: 500 },
      policy: { hiddenSizes: [64, 64], activation: 'tanh' },
      training: { totalTimesteps: 10000, seed: 7, checkpointInterval: 2500 },
      nodes: trainNodes.map((node) => ({ id: node.id, type: node.data.nodeType, params: node.data.params })),
      edges: trainEdges.map((edge) => ({ id: edge.id, from: edge.source, to: edge.target, kind: 'data' })),
    };
  }, [activeGraphMode, graphPackageName, rosEdges, rosNodes, trainEdges, trainNodes]);

  useEffect(() => {
    if (!currentProject || !graphReady || !graphDirty) return;
    const kind = activeGraphMode === 'ros' ? 'ros' : 'train';
    setGraphSyncStatus('saving');
    const timer = window.setTimeout(() => {
      gateway.request('workspace.graph.save', {
        kind,
        graph: graphDocument,
        path: currentProject.path,
      })
        .then(() => {
          setGraphDirty(false);
          setGraphSyncStatus(kind === 'ros' ? (rosNodes.length ? 'code-stale' : 'empty') : 'saved');
        })
        .catch((error) => {
          setGraphSyncStatus('error');
          addLog(`项目图保存失败：${(error as Error).message}`, 'error');
        });
    }, 600);
    return () => window.clearTimeout(timer);
  }, [activeGraphMode, addLog, currentProject, graphDirty, graphDocument, graphReady, rosNodes.length, setGraphDirty, setGraphSyncStatus]);

  const validate = async () => {
    setValidating(true);
    try {
      const result = await gateway.request<{ valid: boolean; errors: string[] }>('graph.validate', {
        graph: graphDocument,
      kind: activeGraphMode,
      });
      addLog(result.valid ? '图校验通过。' : `图校验失败：${result.errors.join('; ')}`, result.valid ? 'success' : 'error');
    } catch (error) {
      addLog(`校验需要网关在线：${(error as Error).message}`, 'error');
    } finally {
      setValidating(false);
    }
  };

  const generate = async () => {
    if (!currentProject) {
      addLog('请先创建或打开 ROS 项目。', 'info');
      return;
    }
    if (!applicationPackage) {
      addLog('当前项目没有 application 包，无法生成图代码。', 'info');
      return;
    }
    if (rosNodes.length === 0) {
      addLog('当前 ROS 图没有节点，请先添加图形节点。', 'info');
      return;
    }
    try {
      await gateway.request('workspace.graph.save', {
        kind: 'ros',
        graph: graphDocument,
        path: currentProject.path,
      }, 60000);
      setGraphDirty(false);
      const result = await gateway.request<{ package: string; path: string; buildCommand: string }>('graph.generate', {
        graph: graphDocument,
        workspace: workspaceTarget,
        language: codeLanguage,
        packageName: graphPackageName,
      });
      addLog(`已生成 ROS 2 包 ${result.package} → ${result.path}`, 'success');
      const relative = codeLanguage === 'cpp' ? 'src/graph_node.cpp' : `${applicationPackage}/graph_node.py`;
      const file = await gateway.request<{ path: string; content: string; language: string }>('workspace.readFile', {
        path: `${result.path}\\${relative.replaceAll('/', '\\')}`,
      }, 60000);
      openWorkspaceFile({ ...file, relative });
      const build = await gateway.request<{ id: string }>('build.colcon', {
        workspace: workspaceTarget,
        packagesSelect: [result.package],
      });
      addLog(`colcon build 已启动，进程 ${build.id}`, 'process');
      setBottomTab('logs');
      setGraphSyncStatus('saved');
      refreshProject();
    } catch (error) {
      addLog(`生成失败：${(error as Error).message}`, 'error');
    }
  };

  return (
    <section className="graph-workspace">
      {!embedded && (
        <>
          <div className="document-tabs">
            <button className={graphMode === 'ros' ? 'active' : ''} onClick={() => setGraphMode('ros')}>
              <Workflow size={14} /> ROS 图 <span className="tab-badge">{rosNodes.length}</span>
            </button>
            <button className={graphMode === 'train' ? 'active' : ''} onClick={() => setGraphMode('train')}>
              <Cpu size={14} /> 训练图 <span className="tab-badge">{trainNodes.length}</span>
            </button>
            <span className="tab-spacer" />
            <button className="tab-action" onClick={() => setPaletteOpen((value) => !value)}><Plus size={14} />节点</button>
          </div>
          <div className="graph-toolbar">
            <div className="graph-breadcrumb">
              <span>{currentProject?.name ?? '未打开项目'}</span><span>/</span><strong>{graphMode === 'ros' ? 'ros-graph.json' : 'train-graph.json'}</strong>
              <span className={`saved-dot sync-${graphSyncStatus}`}>
                {graphSyncStatus === 'saving' ? '保存中' : graphSyncStatus === 'code-stale' ? '代码待更新' : graphSyncStatus === 'error' ? '保存失败' : graphSyncStatus === 'empty' ? '空图' : '已保存'}
              </span>
            </div>
            <div className="graph-actions">
              <button className="ghost-button" onClick={validate} disabled={validating}><Check size={14} />{validating ? '校验中' : '校验'}</button>
              <button className="primary-button" onClick={generate} disabled={!currentProject || !applicationPackage || rosNodes.length === 0}><Play size={14} fill="currentColor" />生成并构建</button>
            </div>
          </div>
        </>
      )}
      {embedded && (
        <div className="embedded-graph-toolbar">
          <div className="graph-breadcrumb">
            <strong>train-graph.json</strong>
            <span className="saved-dot">训练图</span>
          </div>
          <span className="embedded-graph-count">{trainNodes.length} 节点</span>
        </div>
      )}
      <div className="graph-stage">
        {paletteOpen && (
          <aside className="node-palette">
            <div className="palette-title">节点库</div>
            <div className="palette-search"><Search size={13} /><input placeholder="过滤节点" /></div>
            {palette.map(({ type, label, icon: Icon, hint }) => (
              <button key={type} className="palette-item" onClick={() => addNode(type)}>
                <span className="palette-icon"><Icon size={15} /></span>
                <span className="palette-copy"><strong>{label}</strong><small>{hint}</small></span>
                <Plus size={13} className="palette-add" />
              </button>
            ))}
            <div className="palette-note">
              <span className="palette-note-dot" />
              双击画布也可创建节点
            </div>
          </aside>
        )}
        <div className="flow-canvas">
          <ReactFlow
            nodes={nodes}
            edges={edges}
            nodeTypes={nodeTypes}
            onNodesChange={onNodesChange}
            onEdgesChange={onEdgesChange}
            onConnect={onConnect}
            onNodeClick={(_, node) => selectNode(node.id)}
            onEdgeClick={(_, edge) => selectEdge(edge.id)}
            onPaneClick={() => selectNode(null)}
            fitView={false}
            defaultViewport={{ x: 34, y: 50, zoom: 0.73 }}
            minZoom={0.68}
            proOptions={{ hideAttribution: true }}
            defaultEdgeOptions={{ type: 'smoothstep', animated: false }}
          >
            <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#B6C5D4" />
            <Controls showInteractive={false} position="bottom-left" />
            <MiniMap pannable zoomable position="bottom-right" nodeColor={(node) => (node.data as { nodeType?: string }).nodeType === 'publisher' ? '#0071E3' : '#30B0C7'} />
          </ReactFlow>
          <div className="canvas-hint">
            <span className="hint-key">拖动</span> 平移
            <span className="hint-key">滚轮</span> 缩放
            <span className="hint-key">拖动端口</span> 连接
          </div>
        </div>
      </div>
    </section>
  );
}
