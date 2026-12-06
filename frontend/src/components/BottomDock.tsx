import { ChevronDown, CircleDot, Filter, TerminalSquare, Activity, ListTree } from 'lucide-react';
import { useStudioStore } from '../stores/studioStore';

export function BottomDock() {
  const open = useStudioStore((state) => state.bottomOpen);
  const tab = useStudioStore((state) => state.bottomTab);
  const setTab = useStudioStore((state) => state.setBottomTab);
  const setOpen = useStudioStore((state) => state.setBottomOpen);
  const logs = useStudioStore((state) => state.logs);
  const snapshot = useStudioStore((state) => state.rosSnapshot);
  const runs = useStudioStore((state) => state.runs);
  if (!open) return null;
  return (
    <section className="bottom-dock">
      <div className="dock-tabs">
        <button className={tab === 'topics' ? 'active' : ''} onClick={() => setTab('topics')}><ListTree size={13} />ROS 对象</button>
        <button className={tab === 'logs' ? 'active' : ''} onClick={() => setTab('logs')}><TerminalSquare size={13} />输出</button>
        <button className={tab === 'metrics' ? 'active' : ''} onClick={() => setTab('metrics')}><Activity size={13} />训练指标</button>
        <span className="dock-spacer" />
        <button className="mini-button"><Filter size={13} /></button>
        <button className="mini-button" onClick={() => setOpen(false)}><ChevronDown size={14} /></button>
      </div>
      {tab === 'topics' && (
        <div className="dock-content topic-table">
          <div className="table-head"><span>类型</span><span>名称</span><span>消息</span><span>状态</span></div>
          {snapshot?.topics.slice(0, 10).map((topic) => (
            <div className="table-row" key={topic.name}>
              <span><CircleDot size={12} className="topic-dot" />topic</span>
              <span>{topic.name}</span>
              <span>{topic.types[0]}</span>
              <span className="status-ok">active</span>
            </div>
          )) ?? (
            <>
              <div className="table-row"><span><CircleDot size={12} className="topic-dot" />topic</span><span>/cmd_vel</span><span>geometry_msgs/msg/Twist</span><span className="status-ok">active</span></div>
              <div className="table-row"><span><CircleDot size={12} className="topic-dot" />topic</span><span>/joint_states</span><span>sensor_msgs/msg/JointState</span><span className="status-idle">waiting</span></div>
              <div className="table-row"><span><CircleDot size={12} className="service-dot" />service</span><span>/navigate_to_pose</span><span>nav2_msgs/action/NavigateToPose</span><span className="status-idle">idle</span></div>
            </>
          )}
        </div>
      )}
      {tab === 'logs' && (
        <div className="dock-content log-view">
          {logs.map((log) => (
            <div className="log-line" key={log.id}>
              <span className="log-time">{new Date(log.time).toLocaleTimeString([], { hour12: false })}</span>
              <span className={`log-level ${log.level}`}>{log.level}</span>
              <span>{log.message}</span>
            </div>
          ))}
        </div>
      )}
      {tab === 'metrics' && (
        <div className="dock-content metrics-view">
          {runs.length ? runs.map((run) => (
            <div className="metric-run" key={run.id}>
              <span className={`run-dot ${run.state}`} />
              <strong>{run.id}</strong>
              <span>{run.state}</span>
              <span>{run.metrics.length} metrics</span>
              <span>{run.checkpoints.length} checkpoints</span>
            </div>
          )) : <div className="dock-empty">开始训练后，指标会实时显示在这里。</div>}
        </div>
      )}
    </section>
  );
}
