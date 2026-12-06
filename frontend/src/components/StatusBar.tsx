import { Boxes, CheckCircle2, GitBranch, Radio, Sparkles } from 'lucide-react';
import { useStudioStore } from '../stores/studioStore';

export function StatusBar() {
  const status = useStudioStore((state) => state.gatewayStatus);
  const sim = useStudioStore((state) => state.sim);
  return (
    <footer className="statusbar">
      <span className="status-item accent"><Radio size={12} />ROS 2 Rolling</span>
      <span className="status-item"><Boxes size={12} />Windows 11 · x64</span>
      <span className="status-item"><GitBranch size={12} />main*</span>
      <span className="status-spacer" />
      <span className="status-item"><Sparkles size={12} />AI ready</span>
      <span className="status-item"><CheckCircle2 size={12} />{sim.loaded ? `sim ${sim.time.toFixed(1)}s` : 'sim idle'}</span>
      <span className={`status-item ${status === 'connected' ? 'ok' : ''}`}>{status === 'connected' ? 'Gateway 127.0.0.1:8765' : 'Gateway offline'}</span>
    </footer>
  );
}
