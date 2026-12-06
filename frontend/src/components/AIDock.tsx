import { Bot, PanelRightClose } from 'lucide-react';
import { useStudioStore } from '../stores/studioStore';
import { AIChatPanel } from './AIChatPanel';

export function AIDock() {
  const open = useStudioStore((state) => state.rightOpen);
  const width = useStudioStore((state) => state.rightWidth);
  const toggle = useStudioStore((state) => state.toggleRight);
  if (!open) return null;
  return (
    <aside className="ai-dock" style={{ width }}>
      <div className="ai-dock-head">
        <div><Bot size={14} /><span>RobotStudio AI</span><small>代码优先</small></div>
        <button onClick={toggle} title="收起 AI"><PanelRightClose size={14} /></button>
      </div>
      <AIChatPanel compact />
    </aside>
  );
}
