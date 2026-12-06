import { Handle, Position, type NodeProps } from '@xyflow/react';
import { Bot, Box, Braces, CirclePlay, Cpu, Database, Download, Gauge, Radio, Server, Terminal, Timer, Upload, Wrench } from 'lucide-react';
import type { StudioNodeData } from '../types';

const iconMap: Record<string, typeof Radio> = {
  publisher: Upload,
  subscriber: Download,
  timer: Timer,
  service_server: Server,
  service_client: Wrench,
  action_client: CirclePlay,
  parameter: Gauge,
  python_function: Braces,
  environment: Box,
  policy: Cpu,
  algorithm: Bot,
  export: Terminal,
  reward: Gauge,
  dataset: Database,
};

const accentMap: Record<string, string> = {
  publisher: '#0071E3',
  subscriber: '#30B0C7',
  timer: '#FF9F0A',
  service_server: '#34C759',
  service_client: '#34C759',
  action_client: '#5AC8FA',
  parameter: '#8E99A8',
  python_function: '#FF9F0A',
  environment: '#30B0C7',
  policy: '#0071E3',
  algorithm: '#006EDB',
  export: '#34C759',
};

export function StudioNode({ data, selected }: NodeProps) {
  const node = data as StudioNodeData;
  const Icon = iconMap[node.nodeType] ?? Radio;
  const accent = accentMap[node.nodeType] ?? '#8E99A8';
  return (
    <div className={`studio-node ${selected ? 'is-selected' : ''}`} style={{ '--node-accent': accent } as React.CSSProperties}>
      <Handle type="target" position={Position.Left} className="node-handle node-handle-in" />
      <div className="node-head">
        <span className="node-icon"><Icon size={15} /></span>
        <span className="node-kind">{node.nodeType.replaceAll('_', ' ')}</span>
        <span className={`node-status ${node.status ?? 'idle'}`} />
      </div>
      <div className="node-title">{node.label}</div>
      <div className="node-detail">{node.description ?? String(node.params.rosType ?? node.params.id ?? '')}</div>
      <div className="node-meta">
        <span>{String(node.params.topic ?? node.params.service ?? node.params.algorithm ?? node.params.id ?? '')}</span>
        <span>{node.params.period ? `${node.params.period}s` : ''}</span>
      </div>
      <Handle type="source" position={Position.Right} className="node-handle node-handle-out" />
    </div>
  );
}
