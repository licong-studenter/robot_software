import { Activity, Check, CircleDot, Cpu, Database, Download, Gauge, Play, RefreshCw, Square } from 'lucide-react';
import { useEffect, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';
import { GraphWorkspace } from './GraphWorkspace';

export function TrainPanel() {
  const runs = useStudioStore((state) => state.runs);
  const upsertRun = useStudioStore((state) => state.upsertRun);
  const addLog = useStudioStore((state) => state.addLog);
  const setGraphMode = useStudioStore((state) => state.setGraphMode);
  const trainNodes = useStudioStore((state) => state.trainNodes);
  const trainEdges = useStudioStore((state) => state.trainEdges);
  const currentProject = useStudioStore((state) => state.currentProject);
  const [dryRun, setDryRun] = useState(true);
  const [running, setRunning] = useState(false);
  const activeRun = runs[0];
  const environmentNode = trainNodes.find((node) => node.data.nodeType === 'environment');
  const algorithmNode = trainNodes.find((node) => node.data.nodeType === 'algorithm');
  const policyNode = trainNodes.find((node) => node.data.nodeType === 'policy');
  const rewardNode = trainNodes.find((node) => node.data.nodeType === 'reward');
  const canTrain = Boolean(environmentNode && algorithmNode);
  const algorithm = String(algorithmNode?.data.params.algorithm ?? 'PPO').toUpperCase();
  const environment = String(environmentNode?.data.params.id ?? '未配置');

  useEffect(() => {
    setGraphMode('train');
  }, [setGraphMode]);

  const start = async () => {
    if (!canTrain || !environmentNode || !algorithmNode) {
      addLog('训练图至少需要 Environment 和 Algorithm 节点。', 'info');
      return;
    }
    setRunning(true);
    setGraphMode('train');
    try {
      const config = {
        version: 1,
        name: `${currentProject?.name ?? 'robot'}_training`,
        algorithm,
        environment: environmentNode.data.params,
        policy: policyNode?.data.params ?? { hiddenSizes: [64, 64], activation: 'tanh' },
        reward: rewardNode?.data.params ?? {},
        training: {
          totalTimesteps: Number(algorithmNode.data.params.totalTimesteps ?? 10000),
          seed: Number(algorithmNode.data.params.seed ?? 7),
          learningRate: Number(algorithmNode.data.params.learningRate ?? 0.0003),
          batchSize: Number(algorithmNode.data.params.batchSize ?? 64),
          gamma: Number(algorithmNode.data.params.gamma ?? 0.99),
          checkpointInterval: Number(algorithmNode.data.params.checkpointInterval ?? 2500),
        },
        nodes: trainNodes.map((node) => ({
          id: node.id,
          type: node.data.nodeType,
          label: node.data.label,
          params: node.data.params,
        })),
        edges: trainEdges.map((edge) => ({ id: edge.id, from: edge.source, to: edge.target, kind: 'data' })),
        dryRun,
      };
      const run = await gateway.request<{ id: string; state: string; outputDir: string; metrics: []; checkpoints: [] }>('train.start', { config });
      upsertRun(run as never);
      addLog(`训练已启动：${run.id}${dryRun ? '（dry-run 验证）' : ''}`, 'success');
    } catch (error) {
      addLog(`训练启动失败：${(error as Error).message}`, 'error');
    } finally {
      setRunning(false);
    }
  };

  return (
    <section className="train-panel">
      <div className="train-topbar">
        <div><span className="panel-kicker">训练工作区</span><h2>强化学习与模仿学习</h2></div>
        <div className="train-actions">
          <label className="dry-run-toggle"><input type="checkbox" checked={dryRun} onChange={(event) => setDryRun(event.target.checked)} /><span>Dry run</span></label>
          <button className="ghost-button"><RefreshCw size={14} />刷新</button>
          {running || activeRun?.state === 'running' ? (
            <button className="danger-button" onClick={async () => {
              if (!activeRun) return;
              await gateway.request('train.stop', { runId: activeRun.id });
              upsertRun({ ...activeRun, state: 'stopped' });
            }}><Square size={13} fill="currentColor" />停止</button>
          ) : (
            <button className="primary-button" onClick={start} disabled={!canTrain}><Play size={14} fill="currentColor" />开始训练</button>
          )}
        </div>
      </div>
      <div className="train-layout">
        <div className="train-graph"><GraphWorkspace embedded /></div>
        <aside className="train-side">
          <div className="train-config-card">
            <div className="side-card-title"><Cpu size={14} />运行配置</div>
            <div className="config-row"><span>算法</span><strong>{algorithm}</strong></div>
            <div className="config-row"><span>环境</span><strong>{environment}</strong></div>
            <div className="config-row"><span>总步数</span><strong>{Number(algorithmNode?.data.params.totalTimesteps ?? 0).toLocaleString()}</strong></div>
            <div className="config-row"><span>设备</span><strong className="accent">CUDA · RTX 4060</strong></div>
            <div className="config-row"><span>随机种子</span><strong>{String(algorithmNode?.data.params.seed ?? '—')}</strong></div>
          </div>
          <div className="metric-card">
            <div className="side-card-title"><Activity size={14} />训练指标</div>
            <MetricChart metrics={activeRun?.metrics ?? []} />
            <div className="metric-legend">
              <span><i className="legend-reward" />reward</span>
              <span><i className="legend-loss" />loss</span>
            </div>
          </div>
          <div className="run-status-card">
            <div className="side-card-title"><CircleDot size={14} />运行状态</div>
            <div className="run-status">
              <span className={`run-dot ${activeRun?.state ?? 'idle'}`} />
              <div><strong>{activeRun ? activeRun.state : '尚未启动'}</strong><small>{activeRun ? `${activeRun.metrics.length} 个指标点` : '完成后自动上传检查点'}</small></div>
            </div>
            <div className="run-progress"><i style={{ width: activeRun?.state === 'completed' ? '100%' : activeRun ? '58%' : '0%' }} /></div>
          </div>
          <div className="artifact-grid">
            <button className="artifact"><Database size={16} /><span>示范数据</span><small>dataset.npz</small></button>
            <button className="artifact"><Download size={16} /><span>导出策略</span><small>ONNX</small></button>
          </div>
        </aside>
      </div>
    </section>
  );
}

function MetricChart({ metrics }: { metrics: { step: number; values: Record<string, number> }[] }) {
  const points = metrics.slice(-40).map((metric, index) => {
    const value = metric.values.reward ?? metric.values.loss ?? metric.values.timesteps ?? 0;
    return `${(index / Math.max(1, metrics.length - 1)) * 280},${110 - Math.min(100, Math.abs(value) % 100)}`;
  }).join(' ');
  return (
    <div className="metric-chart">
      <div className="chart-grid"><span /><span /><span /><span /></div>
      <svg viewBox="0 0 280 120" preserveAspectRatio="none">
        {points ? <polyline points={points} fill="none" stroke="#0071E3" strokeWidth="2" vectorEffect="non-scaling-stroke" /> : null}
      </svg>
      {!points && <div className="chart-empty"><Gauge size={20} /><span>开始训练后显示曲线</span></div>}
    </div>
  );
}
