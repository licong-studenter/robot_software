import type { Edge, Node } from '@xyflow/react';

export type ModuleId = 'graph' | 'commands' | 'sim' | 'train' | 'ai' | 'models';
export type LeftDockTab = 'project' | 'models' | 'extensions' | 'environment';
export type GraphViewMode = 'graph' | 'split' | 'code';
export type CodeLanguage = 'python' | 'cpp';
export type GraphMode = 'ros' | 'train';
export type GraphSyncStatus = 'empty' | 'saving' | 'saved' | 'code-stale' | 'error';
export type ProjectMode = 'full' | 'skeleton';
export type ProjectLanguage = 'python' | 'cpp';
export type RosNodeType =
  | 'publisher'
  | 'subscriber'
  | 'timer'
  | 'service_server'
  | 'service_client'
  | 'action_client'
  | 'parameter'
  | 'python_function';

export interface StudioNodeData extends Record<string, unknown> {
  label: string;
  nodeType: string;
  params: Record<string, unknown>;
  description?: string;
  status?: 'idle' | 'running' | 'error';
}

export type StudioNode = Node<StudioNodeData, 'studio'>;
export type StudioEdge = Edge;

export interface RosSnapshot {
  nodes: { name: string }[];
  topics: { name: string; types: string[] }[];
  services: { name: string; types: string[] }[];
  actions: { name: string; types: string[] }[];
  timestamp: number;
}

export interface SimState {
  loaded: boolean;
  name: string;
  modelId?: string;
  sourceModelId?: string;
  xmlPath?: string | null;
  time: number;
  paused: boolean;
  qpos?: number[];
  qvel?: number[];
  nq?: number;
  nv?: number;
  nu?: number;
  joints?: string[];
  jointInfo?: SimJointInfo[];
  actuators?: SimActuator[];
}

export interface SimJointInfo {
  name: string;
  type: string;
  qposAddress: number;
  qvelAddress: number;
  position: number;
  velocity: number;
}

export interface SimActuator {
  name: string;
  joint: string;
  controlMin: number;
  controlMax: number;
  value: number;
}

export interface SimFrame {
  loaded: boolean;
  frameId: number;
  image: string | null;
  width: number;
  height: number;
  name: string;
  error?: string;
}

export interface TrainRun {
  id: string;
  state: string;
  outputDir: string;
  startedAt: number;
  metrics: { step: number; values: Record<string, number> }[];
  checkpoints: { path: string; step: number; kind: string }[];
  exitCode?: number;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  pendingPatch?: Record<string, unknown>;
  error?: string;
}

export interface GatewayEvent {
  type: string;
  data: unknown;
}

export interface ModelVariant {
  name: string;
  default: string;
}

export interface ModelRecord {
  id: string;
  name: string;
  package_name: string;
  manufacturer: string;
  category: string;
  kind: string;
  source_path: string;
  managed_path?: string | null;
  version: string;
  license: string;
  license_status: 'known' | 'unknown' | 'proprietary' | string;
  maintainer: string;
  description: string;
  entrypoints: string[];
  variants: ModelVariant[];
  stats: Record<string, unknown>;
  validation: {
    valid?: boolean;
    errors?: string[];
    warnings?: string[];
    validation?: Record<string, boolean>;
    [key: string]: unknown;
  };
  tags: string[];
  favorite: boolean;
  status: string;
  thumbnailUrl?: string | null;
  files?: { relpath: string; size: number; kind: string; sha256?: string }[];
}

export interface ModelListResponse {
  models: ModelRecord[];
  categories: { category: string; count: number }[];
  manufacturers: { manufacturer: string; count: number }[];
  total: number;
  libraryRoot: string;
}

export interface ModelPreview {
  modelId: string;
  urdf: string;
  packageMap: Record<string, string>;
  root: string;
}

export interface ProjectPackage {
  name: string;
  relativePath: string;
  buildType: string;
  role: string;
}

export interface ProjectFileEntry {
  relative: string;
  size: number;
  language: string | null;
}

export interface ProjectTopLevelEntry {
  name: string;
  type: 'directory' | 'file';
}

export interface ProjectRecord {
  path: string;
  name: string;
  exists: boolean;
  mode: ProjectMode;
  language: ProjectLanguage;
  description: string;
  maintainer: string;
  maintainerEmail: string;
  license: string;
  createdAt: string | null;
  packages: ProjectPackage[];
  files: ProjectFileEntry[];
  topLevel: ProjectTopLevelEntry[];
  projectFile: string | null;
}

export interface ProjectTreeEntry {
  name: string;
  relative: string;
  type: 'file' | 'directory';
  language?: string | null;
  size?: number;
  children?: ProjectTreeEntry[];
}

export interface ProjectTreeResponse {
  path: string;
  name: string;
  entries: ProjectTreeEntry[];
}

export interface WorkspaceFile {
  path: string;
  relative: string;
  content: string;
  language: string;
}

export interface ProjectCreateRequest {
  parentPath?: string;
  projectName: string;
  mode: ProjectMode;
  language: ProjectLanguage;
  description?: string;
  maintainer?: string;
  maintainerEmail?: string;
  license?: string;
}

export type CommandCategory = 'run' | 'diagnose' | 'new';
export type CommandGroup = 'ros' | 'project' | 'mujoco';

export interface CommandParameter {
  key: string;
  label: string;
  type: 'text' | 'textarea' | 'select';
  placeholder?: string;
  optionsKey?: 'launchFiles' | 'executables';
  required?: boolean;
}

export interface CommandDefinition {
  id: string;
  category: CommandCategory;
  group: CommandGroup;
  label: string;
  description: string;
  kind: 'process' | 'sim-action';
  longRunning: boolean;
  parameters: CommandParameter[];
}

export interface CommandOption {
  id: string;
  label: string;
  package: string;
  file?: string;
  executable?: string;
}

export interface CommandContext {
  project: ProjectRecord | null;
  launchFiles: CommandOption[];
  executables: CommandOption[];
  mjcf: { name: string; path: string } | null;
}

export interface CommandInstance {
  id: string;
  commandId: string;
  label: string;
  category: CommandCategory;
  group: CommandGroup;
  processId: string | null;
  params: Record<string, unknown>;
  startedAt: number;
  kind: 'process' | 'sim-action';
  running?: boolean;
  exitCode?: number | null;
  command?: string;
  result?: SimState;
}
