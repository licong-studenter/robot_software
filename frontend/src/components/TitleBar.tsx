import { Activity, Command, Copy, Minus, PanelLeft, PanelRight, Play, Square, Wifi, WifiOff, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';

export function TitleBar() {
  const windowBridge = window.robotstudioWindow;
  const [maximized, setMaximized] = useState(false);
  const status = useStudioStore((state) => state.gatewayStatus);
  const module = useStudioStore((state) => state.module);
  const setModule = useStudioStore((state) => state.setModule);
  const toggleLeft = useStudioStore((state) => state.toggleLeft);
  const toggleRight = useStudioStore((state) => state.toggleRight);
  const addLog = useStudioStore((state) => state.addLog);

  useEffect(() => {
    if (!windowBridge) return;
    void windowBridge.isMaximized().then(setMaximized);
    return windowBridge.onMaximizedChange(setMaximized);
  }, [windowBridge]);

  const toggleMaximize = async () => {
    if (!windowBridge) return;
    setMaximized(await windowBridge.toggleMaximize());
  };

  const estop = async () => {
    try {
      await gateway.request('safety.estop');
      addLog('Emergency stop acknowledged.', 'error');
    } catch (error) {
      addLog(`E-stop failed: ${(error as Error).message}`, 'error');
    }
  };

  const run = async () => {
    if (module === 'sim') {
      try {
        await gateway.request('sim.control', { action: 'play' });
        addLog('Simulation started from the title bar.', 'success');
      } catch (error) {
        addLog(`Simulation start failed: ${(error as Error).message}`, 'error');
      }
      return;
    }
    if (module === 'train') {
      addLog('Choose “开始训练” in the training workspace.', 'info');
      return;
    }
    setModule('graph');
    addLog('Use “生成并构建” to deploy the current ROS graph.', 'info');
  };

  return (
    <header
      className={`titlebar ${windowBridge ? 'frameless' : ''}`}
      onDoubleClick={(event) => {
        if (!windowBridge || (event.target as HTMLElement).closest('button, a, input, textarea, select')) return;
        void toggleMaximize();
      }}
    >
      <div className="brand">
        <span className="brand-mark"><span /><span /><span /></span>
        <span className="brand-name">RobotStudio</span>
        <span className="brand-edition">rolling</span>
      </div>
      <div className="titlebar-center">
        <button className="command-trigger" type="button" onClick={() => setModule('commands')}>
          <Command size={14} />
          <span>跳转到文件、节点或命令</span>
          <kbd>Ctrl K</kbd>
        </button>
      </div>
      <div className="titlebar-actions">
        <span className={`connection-pill ${status}`}>
          {status === 'connected' ? <Wifi size={13} /> : <WifiOff size={13} />}
          {status === 'connected' ? '网关在线' : status === 'connecting' ? '连接中' : '离线'}
        </span>
        <button className="icon-button" onClick={toggleLeft} title="切换左侧栏"><PanelLeft size={16} /></button>
        <button className="icon-button" onClick={toggleRight} title="切换检查器"><PanelRight size={16} /></button>
        <button className="run-button" type="button" onClick={run}><Play size={13} fill="currentColor" />运行</button>
        <button className="icon-button danger" type="button" onClick={estop} title="急停"><Square size={15} fill="currentColor" /></button>
        <span className="titlebar-live"><Activity size={13} />ROS 2</span>
        {windowBridge && (
          <div className="window-controls">
            <button className="window-control" type="button" aria-label="最小化" title="最小化" onClick={() => windowBridge.minimize()}>
              <Minus size={14} />
            </button>
            <button className="window-control" type="button" aria-label={maximized ? '还原' : '最大化'} title={maximized ? '还原' : '最大化'} onClick={() => void toggleMaximize()}>
              {maximized ? <Copy size={12} /> : <Square size={12} />}
            </button>
            <button className="window-control close" type="button" aria-label="关闭" title="关闭" onClick={() => windowBridge.close()}>
              <X size={15} />
            </button>
          </div>
        )}
      </div>
    </header>
  );
}
