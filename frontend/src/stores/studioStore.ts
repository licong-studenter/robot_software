import {
  addEdge,
  applyEdgeChanges,
  applyNodeChanges,
  type Connection,
  type EdgeChange,
  type NodeChange,
} from '@xyflow/react';
import { create } from 'zustand';
import type {
  ChatMessage,
  CodeLanguage,
  GatewayEvent,
  GraphMode,
  GraphSyncStatus,
  GraphViewMode,
  LeftDockTab,
  ModuleId,
  ProjectRecord,
  RosSnapshot,
  SimState,
  StudioEdge,
  StudioNode,
  TrainRun,
  WorkspaceFile,
} from '../types';
import type { GatewayStatus } from '../api/gateway';

interface StudioState {
  module: ModuleId;
  graphMode: GraphMode;
  gatewayStatus: GatewayStatus;
  rosNodes: StudioNode[];
  rosEdges: StudioEdge[];
  trainNodes: StudioNode[];
  trainEdges: StudioEdge[];
  selectedNodeId: string | null;
  selectedEdgeId: string | null;
  selectedModelContext: Record<string, unknown> | null;
  rosSnapshot: RosSnapshot | null;
  sim: SimState;
  runs: TrainRun[];
  logs: { id: string; time: number; level: string; message: string }[];
  messages: ChatMessage[];
  aiModel: string;
  aiProvider: 'openai' | 'ollama';
  aiBaseUrl: string;
  aiApiKey: string;
  bottomOpen: boolean;
  bottomTab: 'topics' | 'logs' | 'metrics';
  leftOpen: boolean;
  rightOpen: boolean;
  leftDockTab: LeftDockTab;
  leftWidth: number;
  rightWidth: number;
  graphViewMode: GraphViewMode;
  codeLanguage: CodeLanguage;
  currentProject: ProjectRecord | null;
  projectWizardOpen: boolean;
  workspaceFile: WorkspaceFile | null;
  graphReady: boolean;
  graphDirty: boolean;
  graphSyncStatus: GraphSyncStatus;
  projectRevision: number;
  setModule: (module: ModuleId) => void;
  setGraphMode: (mode: GraphMode) => void;
  setGatewayStatus: (status: GatewayStatus) => void;
  onNodesChange: (changes: NodeChange<StudioNode>[]) => void;
  onEdgesChange: (changes: EdgeChange<StudioEdge>[]) => void;
  onConnect: (connection: Connection) => void;
  addNode: (nodeType: string) => void;
  selectNode: (id: string | null) => void;
  selectEdge: (id: string | null) => void;
  setSelectedModelContext: (model: Record<string, unknown> | null) => void;
  updateNodeParams: (id: string, params: Record<string, unknown>) => void;
  updateNodeLabel: (id: string, label: string) => void;
  applyRosGraph: (graph: Record<string, unknown>, preserveLayout?: boolean) => void;
  hydrateProjectGraphs: (rosGraph: Record<string, unknown>, trainGraph: Record<string, unknown>) => void;
  setGraphReady: (ready: boolean) => void;
  markGraphDirty: () => void;
  setGraphDirty: (dirty: boolean) => void;
  setGraphSyncStatus: (status: GraphSyncStatus) => void;
  refreshProject: () => void;
  addTrainingEnvironment: (model: { id: string; name: string; environment: Record<string, unknown> }) => void;
  setRosSnapshot: (snapshot: RosSnapshot) => void;
  setSim: (sim: SimState) => void;
  upsertRun: (run: TrainRun) => void;
  addLog: (message: string, level?: string) => void;
  addMessage: (message: ChatMessage) => void;
  updateMessage: (id: string, patch: Partial<ChatMessage>) => void;
  setAiConfig: (patch: Partial<Pick<StudioState, 'aiModel' | 'aiProvider' | 'aiBaseUrl' | 'aiApiKey'>>) => void;
  setBottomOpen: (open: boolean) => void;
  setBottomTab: (tab: StudioState['bottomTab']) => void;
  toggleLeft: () => void;
  toggleRight: () => void;
  setLeftDockTab: (tab: LeftDockTab) => void;
  setLeftWidth: (width: number) => void;
  setRightWidth: (width: number) => void;
  setGraphViewMode: (mode: GraphViewMode) => void;
  setCodeLanguage: (language: CodeLanguage) => void;
  setCurrentProject: (project: ProjectRecord | null) => void;
  setProjectWizardOpen: (open: boolean) => void;
  openWorkspaceFile: (file: WorkspaceFile) => void;
  updateWorkspaceFile: (content: string) => void;
  closeWorkspaceFile: () => void;
  ingestEvent: (event: GatewayEvent) => void;
}

const nodeLabel: Record<string, string> = {
  publisher: 'Publisher',
  subscriber: 'Subscriber',
  timer: 'Timer',
  service_server: 'Service server',
  service_client: 'Service client',
  action_client: 'Action client',
  parameter: 'Parameter',
  python_function: 'Python function',
  environment: 'MuJoCo environment',
  policy: 'Policy network',
  algorithm: 'Trainer',
  export: 'Export',
  reward: 'Reward function',
  dataset: 'Dataset',
};

const defaultParams: Record<string, Record<string, unknown>> = {
  publisher: { topic: '/robotstudio/topic', rosType: 'std_msgs/msg/String', period: 1.0 },
  subscriber: { topic: '/robotstudio/topic', rosType: 'std_msgs/msg/String' },
  timer: { period: 1.0 },
  service_server: { service: '/robotstudio/service', rosType: 'std_srvs/srv/SetBool' },
  service_client: { service: '/robotstudio/service', rosType: 'std_srvs/srv/SetBool' },
  action_client: { action: '/robotstudio/action', rosType: 'nav2_msgs/action/NavigateToPose' },
  parameter: { name: 'speed', default: 1.0 },
  python_function: { code: 'return observation' },
  environment: { id: 'pendulum', frameSkip: 4, maxEpisodeSteps: 500 },
  policy: { hiddenSizes: [64, 64], activation: 'tanh' },
  algorithm: { algorithm: 'PPO', totalTimesteps: 10000, seed: 7, checkpointInterval: 2500 },
  export: { format: 'onnx' },
  reward: { expression: '-distance_to_goal' },
  dataset: { path: '' },
};

function nodeSignature(type: unknown, params: Record<string, unknown> | undefined) {
  return [
    String(type ?? ''),
    String(params?.topic ?? params?.service ?? params?.action ?? params?.name ?? params?.id ?? ''),
  ].join('|');
}

function studioGraph(
  graph: Record<string, unknown>,
  existingNodes: StudioNode[] = [],
  preserveLayout = false,
) {
  const rawNodes = Array.isArray(graph.nodes) ? graph.nodes as Record<string, unknown>[] : [];
  const rawEdges = Array.isArray(graph.edges) ? graph.edges as Record<string, unknown>[] : [];
  const unused = new Set(existingNodes.map((node) => node.id));
  const idMap = new Map<string, string>();
  const nodes: StudioNode[] = rawNodes.map((node, index) => {
    const parsedId = String(node.id ?? `node_${index}`);
    const params = (node.params as Record<string, unknown> | undefined) ?? {};
    const signature = nodeSignature(node.type, params);
    const match = preserveLayout
      ? existingNodes.find((candidate) => (
        unused.has(candidate.id)
        && nodeSignature(candidate.data.nodeType, candidate.data.params) === signature
      )) ?? existingNodes.find((candidate) => unused.has(candidate.id) && candidate.data.nodeType === node.type)
      : undefined;
    const id = match?.id ?? parsedId;
    idMap.set(parsedId, id);
    if (match) unused.delete(match.id);
    return {
      id,
      type: 'studio',
      position: (node.position as { x: number; y: number } | undefined)
        ?? match?.position
        ?? {
          x: 40 + (index % 3) * 250,
          y: 80 + Math.floor(index / 3) * 150,
        },
      data: {
        label: String(node.label ?? node.id ?? 'ROS node'),
        nodeType: String(node.type ?? 'python_function'),
        params,
        description: typeof node.description === 'string' ? node.description : undefined,
        status: match?.data.status ?? 'idle',
      },
    };
  });
  const edges: StudioEdge[] = rawEdges.map((edge, index) => {
    const source = idMap.get(String(edge.from)) ?? String(edge.from);
    const target = idMap.get(String(edge.to)) ?? String(edge.to);
    const kind = String(edge.kind ?? 'topic');
    return {
      id: String(edge.id ?? `edge-${index}`),
      source,
      target,
      type: 'smoothstep',
      animated: kind === 'topic',
      style: { stroke: kind === 'topic' ? '#36c5b4' : '#ff7a45', strokeWidth: 2 },
    };
  });
  return { nodes, edges };
}

export const useStudioStore = create<StudioState>((set, get) => ({
  module: (() => {
    const requested = new URLSearchParams(window.location.search).get('module');
    return requested === 'sim' || requested === 'train' || requested === 'commands' ? requested : 'graph';
  })(),
  graphMode: 'ros',
  gatewayStatus: 'disconnected',
  rosNodes: [],
  rosEdges: [],
  trainNodes: [],
  trainEdges: [],
  selectedNodeId: null,
  selectedEdgeId: null,
  selectedModelContext: null,
  rosSnapshot: null,
  sim: { loaded: false, name: 'none', time: 0, paused: true },
  runs: [],
  logs: [
    { id: 'boot', time: Date.now(), level: 'info', message: 'RobotStudio workspace initialized.' },
  ],
  messages: [
    {
      id: 'welcome',
      role: 'assistant',
      content:
        '我可以读取当前 ROS 图、解释话题链路、生成节点参数，或直接提出一份可校验的图修改。涉及运动或启动进程的操作会先请求确认。',
    },
  ],
  aiModel: 'gpt-4.1-mini',
  aiProvider: 'openai',
  aiBaseUrl: 'https://api.openai.com/v1',
  aiApiKey: '',
  bottomOpen: true,
  bottomTab: 'topics',
  leftOpen: true,
  rightOpen: true,
  leftDockTab: (() => {
    const requested = new URLSearchParams(window.location.search).get('module');
    return requested === 'models' || requested === 'extensions' || requested === 'environment' ? requested : 'project';
  })(),
  leftWidth: 330,
  rightWidth: 360,
  graphViewMode: 'split',
  codeLanguage: 'python',
  currentProject: null,
  projectWizardOpen: false,
  workspaceFile: null,
  graphReady: false,
  graphDirty: false,
  graphSyncStatus: 'empty',
  projectRevision: 0,
  setModule: (module) => set((state) => ({
    module,
    graphMode: module === 'train' ? 'train' : module === 'graph' ? 'ros' : state.graphMode,
    selectedNodeId: null,
    selectedEdgeId: null,
  })),
  setGraphMode: (graphMode) => set({ graphMode, selectedNodeId: null }),
  setGatewayStatus: (gatewayStatus) => set({ gatewayStatus }),
  onNodesChange: (changes) =>
    set((state) => {
      const dirty = changes.some((change) => ['position', 'add', 'remove', 'replace'].includes(change.type));
      const patch = dirty ? { graphDirty: true, graphSyncStatus: 'saving' as const } : {};
      return state.graphMode === 'ros'
        ? { rosNodes: applyNodeChanges(changes, state.rosNodes), ...patch }
        : { trainNodes: applyNodeChanges(changes, state.trainNodes), ...patch };
    }),
  onEdgesChange: (changes) =>
    set((state) => {
      const dirty = changes.some((change) => ['add', 'remove', 'replace'].includes(change.type));
      const patch = dirty ? { graphDirty: true, graphSyncStatus: 'saving' as const } : {};
      return state.graphMode === 'ros'
        ? { rosEdges: applyEdgeChanges(changes, state.rosEdges), ...patch }
        : { trainEdges: applyEdgeChanges(changes, state.trainEdges), ...patch };
    }),
  onConnect: (connection) =>
    set((state) => {
      const edge: StudioEdge = {
        ...connection,
        id: `edge-${Date.now()}`,
        type: 'smoothstep',
        style: { stroke: state.graphMode === 'ros' ? '#36c5b4' : '#7ddf64', strokeWidth: 2 },
      };
      return state.graphMode === 'ros'
        ? { rosEdges: addEdge(edge, state.rosEdges), graphDirty: true, graphSyncStatus: 'saving' }
        : { trainEdges: addEdge(edge, state.trainEdges), graphDirty: true, graphSyncStatus: 'saving' };
    }),
  addNode: (nodeType) =>
    set((state) => {
      const id = `${nodeType}-${Date.now().toString(36)}`;
      const node: StudioNode = {
        id,
        type: 'studio',
        position: { x: 240 + Math.random() * 240, y: 140 + Math.random() * 180 },
        data: {
          label: nodeLabel[nodeType] ?? nodeType,
          nodeType,
          params: { ...(defaultParams[nodeType] ?? {}) },
          status: 'idle',
        },
      };
      return state.graphMode === 'ros'
        ? { rosNodes: [...state.rosNodes, node], selectedNodeId: id, graphDirty: true, graphSyncStatus: 'saving' }
        : { trainNodes: [...state.trainNodes, node], selectedNodeId: id, graphDirty: true, graphSyncStatus: 'saving' };
    }),
  selectNode: (selectedNodeId) => set((state) => ({
    selectedNodeId,
    selectedEdgeId: null,
    rightOpen: selectedNodeId ? true : state.rightOpen,
  })),
  selectEdge: (selectedEdgeId) => set({ selectedEdgeId, selectedNodeId: null }),
  setSelectedModelContext: (selectedModelContext) => set({ selectedModelContext }),
  updateNodeParams: (id, params) =>
    set((state) => {
      const patch = (nodes: StudioNode[]) =>
        nodes.map((node) => (node.id === id ? { ...node, data: { ...node.data, params: { ...node.data.params, ...params } } } : node));
      return state.graphMode === 'ros'
        ? { rosNodes: patch(state.rosNodes), graphDirty: true, graphSyncStatus: 'saving' }
        : { trainNodes: patch(state.trainNodes), graphDirty: true, graphSyncStatus: 'saving' };
    }),
  updateNodeLabel: (id, label) =>
    set((state) => {
      const patch = (nodes: StudioNode[]) =>
        nodes.map((node) => (node.id === id ? { ...node, data: { ...node.data, label } } : node));
      return state.graphMode === 'ros'
        ? { rosNodes: patch(state.rosNodes), graphDirty: true, graphSyncStatus: 'saving' }
        : { trainNodes: patch(state.trainNodes), graphDirty: true, graphSyncStatus: 'saving' };
    }),
  applyRosGraph: (graph, preserveLayout = false) => {
    const { nodes, edges } = studioGraph(graph, get().rosNodes, preserveLayout);
    set({
      rosNodes: nodes,
      rosEdges: edges,
      selectedNodeId: null,
      selectedEdgeId: null,
      graphDirty: true,
      graphSyncStatus: 'saved',
    });
  },
  hydrateProjectGraphs: (rosGraph, trainGraph) => {
    const ros = studioGraph(rosGraph);
    const training = studioGraph(trainGraph);
    set({
      rosNodes: ros.nodes,
      rosEdges: ros.edges,
      trainNodes: training.nodes,
      trainEdges: training.edges,
      selectedNodeId: null,
      selectedEdgeId: null,
      graphReady: true,
      graphDirty: false,
      graphSyncStatus: 'saved',
    });
  },
  setGraphReady: (graphReady) => set({ graphReady }),
  markGraphDirty: () => set({ graphDirty: true, graphSyncStatus: 'saving' }),
  setGraphDirty: (graphDirty) => set({ graphDirty }),
  setGraphSyncStatus: (graphSyncStatus) => set({ graphSyncStatus }),
  refreshProject: () => set((state) => ({ projectRevision: state.projectRevision + 1 })),
  addTrainingEnvironment: (model) =>
    set((state) => ({
      module: 'train',
      graphMode: 'train',
      trainNodes: [
        ...state.trainNodes,
        {
          id: `model-env-${model.id}`,
          type: 'studio',
          position: { x: 40, y: 120 + state.trainNodes.length * 30 },
          data: {
            label: `${model.name} environment`,
            nodeType: 'environment',
            description: 'Managed model library · MuJoCo',
            params: {
              ...model.environment,
              modelId: model.id,
              modelName: model.name,
            },
            status: 'idle',
          },
        },
      ],
      selectedNodeId: `model-env-${model.id}`,
      rightOpen: true,
      graphDirty: true,
      graphSyncStatus: 'saving',
    })),
  setRosSnapshot: (rosSnapshot) => set({ rosSnapshot }),
  setSim: (sim) => set({ sim }),
  upsertRun: (run) =>
    set((state) => {
      const existing = state.runs.findIndex((item) => item.id === run.id);
      if (existing === -1) return { runs: [run, ...state.runs] };
      const runs = [...state.runs];
      runs[existing] = run;
      return { runs };
    }),
  addLog: (message, level = 'info') =>
    set((state) => ({
      logs: [...state.logs.slice(-999), { id: `${Date.now()}-${Math.random()}`, time: Date.now(), level, message }],
    })),
  addMessage: (message) => set((state) => ({ messages: [...state.messages, message] })),
  updateMessage: (id, patch) =>
    set((state) => ({ messages: state.messages.map((message) => (message.id === id ? { ...message, ...patch } : message)) })),
  setAiConfig: (patch) => set(patch),
  setBottomOpen: (bottomOpen) => set({ bottomOpen }),
  setBottomTab: (bottomTab) => set({ bottomTab, bottomOpen: true }),
  toggleLeft: () => set((state) => ({ leftOpen: !state.leftOpen })),
  toggleRight: () => set((state) => ({ rightOpen: !state.rightOpen })),
  setLeftDockTab: (leftDockTab) => set({ leftDockTab, leftOpen: true }),
  setLeftWidth: (width) => set({ leftWidth: Math.max(280, Math.min(520, width)) }),
  setRightWidth: (width) => set({ rightWidth: Math.max(300, Math.min(560, width)) }),
  setGraphViewMode: (graphViewMode) => set({ graphViewMode }),
  setCodeLanguage: (codeLanguage) => set({ codeLanguage }),
  setCurrentProject: (currentProject) => set((state) => (
    state.currentProject?.path === currentProject?.path
      ? { currentProject }
      : {
        currentProject,
        graphReady: false,
        graphDirty: false,
        workspaceFile: null,
        graphSyncStatus: 'empty',
      }
  )),
  setProjectWizardOpen: (projectWizardOpen) => set({ projectWizardOpen }),
  openWorkspaceFile: (workspaceFile) => set({
    workspaceFile,
    graphViewMode: 'split',
  }),
  updateWorkspaceFile: (content) =>
    set((state) => ({
      workspaceFile: state.workspaceFile ? { ...state.workspaceFile, content } : null,
    })),
  closeWorkspaceFile: () => set({ workspaceFile: null }),
  ingestEvent: (event) => {
    const state = get();
    if (event.type === 'process.log') {
      const data = event.data as { line: string };
      state.addLog(data.line, 'process');
    } else if (event.type === 'topic.sample') {
      const data = event.data as { topic: string; message: unknown };
      state.addLog(`${data.topic}  ${JSON.stringify(data.message).slice(0, 220)}`, 'topic');
    } else if (event.type === 'train.metric') {
      const data = event.data as { runId: string; step: number; values: Record<string, number> };
      const run = state.runs.find((item) => item.id === data.runId);
      if (run) state.upsertRun({ ...run, metrics: [...run.metrics, { step: data.step, values: data.values }] });
    } else if (event.type === 'train.state') {
      const data = event.data as { runId: string; state: string; exitCode?: number };
      const run = state.runs.find((item) => item.id === data.runId);
      if (run) state.upsertRun({ ...run, state: data.state, exitCode: data.exitCode });
    } else if (event.type === 'safety.estop') {
      state.addLog('Emergency stop triggered.', 'error');
    }
  },
}));
