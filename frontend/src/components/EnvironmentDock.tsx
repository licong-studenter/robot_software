import { AlertTriangle, CheckCircle2, Cpu, RefreshCw, Terminal } from 'lucide-react';
import { useEffect, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';

interface EnvironmentScan {
  selectedRosRoot: string;
  rosEnvironments: {
    id: string;
    root: string;
    distro: string;
    valid: boolean;
    python: Record<string, unknown>;
  }[];
  pythonEnvironments: { path: string; version: string; rclpy?: boolean; mujoco?: boolean; torch?: boolean; stable_baselines3?: boolean }[];
  cpp: Record<string, unknown>;
  gpu: string[];
}

export function EnvironmentDock() {
  const gatewayStatus = useStudioStore((state) => state.gatewayStatus);
  const addLog = useStudioStore((state) => state.addLog);
  const [scan, setScan] = useState<EnvironmentScan | null>(null);
  const [busy, setBusy] = useState(false);
  const [plan, setPlan] = useState<{ component: string; action: string }[]>([]);

  const refresh = async () => {
    setBusy(true);
    try {
      const result = await gateway.request<EnvironmentScan>('environment.scan', {}, 120000);
      setScan(result);
    } catch (error) {
      addLog(`环境扫描失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  useEffect(() => {
    if (gatewayStatus === 'connected') void refresh();
  }, [gatewayStatus]);

  const select = async (root: string) => {
    if (!scan) return;
    setBusy(true);
    try {
      await gateway.request('environment.select', { rosRoot: root });
      await refresh();
      addLog(`ROS 环境已切换：${root}`, 'success');
    } catch (error) {
      addLog(`环境切换失败：${(error as Error).message}`, 'error');
    } finally {
      setBusy(false);
    }
  };

  const selected = scan?.rosEnvironments.find((item) => item.root === scan.selectedRosRoot);
  const training = scan?.pythonEnvironments.find((item) => item.stable_baselines3);
  return (
    <div className="environment-dock">
      <div className="dock-title-row"><div><span>环境配置</span><small>Windows 11</small></div><button onClick={() => void refresh()} title="重新扫描"><RefreshCw size={13} className={busy ? 'spin' : ''} /></button></div>
      {!scan && <div className="dock-loading"><RefreshCw className="spin" size={15} />扫描 ROS、Python 和 MuJoCo…</div>}
      {scan && (
        <>
          <div className="env-selector">
            <label>ROS 2 环境</label>
            <select value={selected?.root ?? ''} onChange={(event) => void select(event.target.value)}>
              {scan.rosEnvironments.map((item) => <option key={item.id} value={item.root}>{item.distro.toUpperCase()} · {item.root}</option>)}
            </select>
          </div>
          <EnvCheck label="ROS 2" value={selected?.distro?.toUpperCase() ?? '未检测'} ok={Boolean(selected?.valid)} detail={selected?.root ?? ''} />
          <EnvCheck label="ROS Python" value={String(selected?.python?.version ?? '未检测')} ok={Boolean(selected?.python?.rclpy)} detail={String(selected?.python?.version ?? '')} />
          <EnvCheck label="MuJoCo" value={selected?.python?.mujoco ? '已安装' : '缺失'} ok={Boolean(selected?.python?.mujoco)} detail="ROS Python 环境" />
          <EnvCheck label="C++ 工具链" value={scan.cpp.cl ? 'MSVC 可用' : scan.cpp.cmake ? 'CMake 可用' : '未检测'} ok={Boolean(scan.cpp.cl || scan.cpp.cmake)} detail={String(scan.cpp.cmake ?? '')} />
          <EnvCheck label="训练运行时" value={training ? String(training.version) : '缺失'} ok={Boolean(training)} detail={training?.path ?? '需要创建训练 venv'} />
          <div className="env-gpu"><Cpu size={13} /><span>{scan.gpu[0] || '未检测到 NVIDIA GPU'}</span></div>
          <button className="ghost-button full" onClick={async () => {
            try {
              const result = await gateway.request<{ actions: { component: string; action: string }[] }>('environment.repairPlan');
              setPlan(result.actions);
            } catch (error) {
              addLog(`修复计划获取失败：${(error as Error).message}`, 'error');
            }
          }}><Terminal size={13} />生成安装/修复计划</button>
          {plan.map((item) => (
            <div className="env-plan" key={item.component}>
              <AlertTriangle size={12} />
              <div><strong>{item.component}</strong><span>{item.action}</span></div>
              {(item.component === 'MuJoCo' || item.component === 'CMake') && (
                <button onClick={async () => {
                  try {
                    const result = await gateway.request<{ executed: boolean; output?: string; message?: string }>('environment.install', { component: item.component }, 900000);
                    addLog(result.executed ? `${item.component} 安装完成。` : result.message ?? '', result.executed ? 'success' : 'info');
                    await refresh();
                  } catch (error) {
                    addLog(`${item.component} 安装失败：${(error as Error).message}`, 'error');
                  }
                }}>执行</button>
              )}
            </div>
          ))}
          <div className="env-note">切换环境会重启 ROS 网关。MuJoCo 与 CMake 支持一键安装；ROS 2、Python、MSVC 和训练运行时会给出检测结果与配置计划。</div>
        </>
      )}
    </div>
  );
}

function EnvCheck({ label, value, ok, detail }: { label: string; value: string; ok: boolean; detail: string }) {
  return (
    <div className="env-check">
      {ok ? <CheckCircle2 size={14} className="ok" /> : <AlertTriangle size={14} className="bad" />}
      <div><strong>{label}</strong><small>{detail}</small></div>
      <span>{value}</span>
    </div>
  );
}
