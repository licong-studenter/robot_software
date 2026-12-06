import { CircleOff, LoaderCircle, Pause, Play, RotateCcw, SkipForward, SlidersHorizontal, Square, Zap } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';
import type { SimFrame, SimState } from '../types';

export function SimPanel() {
  const sim = useStudioStore((state) => state.sim);
  const setSim = useStudioStore((state) => state.setSim);
  const addLog = useStudioStore((state) => state.addLog);
  const [frame, setFrame] = useState<SimFrame | null>(null);
  const [controls, setControls] = useState<Record<string, number>>({});
  const [frameError, setFrameError] = useState('');

  const actuators = useMemo(() => sim.actuators ?? [], [sim.actuators]);

  useEffect(() => {
    if (!sim.loaded) {
      setFrame(null);
      return;
    }
    let cancelled = false;
    let timer = 0;
    const poll = async () => {
      try {
        const next = await gateway.request<SimFrame>('sim.frame', {}, 10000);
        if (cancelled) return;
        setFrame(next);
        setFrameError(next.error ?? '');
      } catch (error) {
        if (!cancelled) setFrameError((error as Error).message);
      }
      if (!cancelled) timer = window.setTimeout(poll, 90);
    };
    void poll();
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [sim.loaded, sim.modelId]);

  useEffect(() => {
    setControls((current) => Object.fromEntries(
      actuators.map((actuator) => [
        actuator.name,
        current[actuator.name] ?? actuator.value ?? 0,
      ]),
    ));
  }, [actuators]);

  const request = async (method: string, params: Record<string, unknown>, label: string) => {
    try {
      const result = await gateway.request<SimState>(method, params);
      setSim(result);
      addLog(`${label} 完成`, 'success');
    } catch (error) {
      addLog(`${label} 失败：${(error as Error).message}`, 'error');
    }
  };

  const applyControls = async () => {
    try {
      const result = await gateway.request<SimState>('sim.controls', { controls }, 30000);
      setSim(result);
      addLog(`已应用 ${Object.keys(controls).length} 个执行器控制量。`, 'success');
    } catch (error) {
      addLog(`执行器控制失败：${(error as Error).message}`, 'error');
    }
  };

  return (
    <section className="sim-panel">
      <div className="sim-header">
        <div>
          <span className="panel-kicker">物理仿真</span>
          <h2>MuJoCo 场景</h2>
        </div>
        <div className="sim-header-actions">
          <span className={`sim-state ${sim.paused ? 'paused' : 'running'}`}>{sim.paused ? '已暂停' : '运行中'}</span>
          <button className="ghost-button" onClick={() => request('sim.load', { modelId: 'pendulum' }, '加载摆杆场景')}>加载摆杆</button>
        </div>
      </div>
      <div className="sim-grid">
        <div className="sim-viewport mujoco-viewport">
          {frame?.image ? (
            <img className="mujoco-live-frame" src={frame.image} alt={`${sim.name} MuJoCo 实时仿真画面`} />
          ) : (
            <div className="mujoco-frame-empty">
              {sim.loaded ? (
                frameError ? <CircleOff size={24} /> : <LoaderCircle size={24} className="spin" />
              ) : <CircleOff size={24} />}
              <strong>{sim.loaded ? (frameError ? '实时画面不可用' : '正在初始化 MuJoCo 渲染器') : '尚未加载模型'}</strong>
              <span>{frameError || (sim.loaded ? '首帧生成后会显示机器人实时姿态。' : '从模型库选择机器人并点击“仿真”。')}</span>
            </div>
          )}
          <div className="sim-overlay">
            <span>model · {sim.name}</span>
            <span>t = {sim.time.toFixed(3)} s</span>
            <span>{sim.nq ?? 0} qpos · {sim.nu ?? 0} actuator</span>
          </div>
          <div className="sim-controls">
            <button className="icon-button" onClick={() => request('sim.control', { action: sim.paused ? 'play' : 'pause' }, sim.paused ? '继续' : '暂停')}>
              {sim.paused ? <Play size={16} fill="currentColor" /> : <Pause size={16} fill="currentColor" />}
            </button>
            <button className="icon-button" onClick={() => request('sim.control', { action: 'step' }, '单步')}><SkipForward size={16} /></button>
            <button className="icon-button" onClick={() => request('sim.control', { action: 'reset' }, '重置')}><RotateCcw size={16} /></button>
            <button className="estop-inline" onClick={() => request('safety.estop', {}, '急停')}><Square size={13} fill="currentColor" />急停</button>
          </div>
        </div>
        <aside className="sim-side">
          <div className="sim-stat">
            <span>仿真时间</span>
            <strong>{sim.time.toFixed(2)}<small>s</small></strong>
          </div>
          <div className="sim-stat">
            <span>自由度</span>
            <strong>{sim.nq ?? 0}<small>qpos</small></strong>
          </div>
          <div className="sim-stat">
            <span>执行器</span>
            <strong>{sim.nu ?? 0}<small>actuator</small></strong>
          </div>
          <div className="control-box">
            <div className="control-title"><SlidersHorizontal size={13} />执行器控制</div>
            {actuators.length === 0 && (
              <div className="sim-empty-control">{sim.loaded ? '该模型没有定义 MuJoCo actuator。' : '加载模型后显示控制项。'}</div>
            )}
            {actuators.map((actuator) => {
              const value = controls[actuator.name] ?? actuator.value ?? 0;
              return (
                <label key={actuator.name}>
                  <span>{actuator.name}{actuator.joint ? ` · ${actuator.joint}` : ''}</span>
                  <strong>{value.toFixed(3)}</strong>
                  <input
                    type="range"
                    min={actuator.controlMin}
                    max={actuator.controlMax}
                    step={(actuator.controlMax - actuator.controlMin) / 200 || 0.01}
                    value={value}
                    onChange={(event) => setControls((current) => ({ ...current, [actuator.name]: Number(event.target.value) }))}
                  />
                </label>
              );
            })}
            {actuators.length > 0 && (
              <button className="primary-button full" onClick={() => void applyControls()}><Zap size={14} />应用控制</button>
            )}
          </div>
          <div className="joint-readout">
            <div className="control-title">关节状态</div>
            {(sim.jointInfo ?? []).map((joint) => (
              <div className="joint-row sim-joint-row" key={joint.name}>
                <span title={joint.name}>{joint.name}</span>
                <small>{joint.type}</small>
                <strong>{joint.position.toFixed(3)}</strong>
                <em>{joint.velocity.toFixed(3)}</em>
              </div>
            ))}
            {(sim.jointInfo ?? []).length === 0 && <div className="sim-empty-control">当前模型没有关节。</div>}
          </div>
        </aside>
      </div>
    </section>
  );
}
