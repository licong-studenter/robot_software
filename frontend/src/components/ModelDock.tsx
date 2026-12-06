import { Box, CheckCircle2, LoaderCircle, Search, Star, Upload } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';
import type { ModelListResponse, ModelPreview, ModelRecord, SimState } from '../types';
import { ModelViewer } from './ModelViewer';

export function ModelDock() {
  const [data, setData] = useState<ModelListResponse | null>(null);
  const [selected, setSelected] = useState<ModelRecord | null>(null);
  const [preview, setPreview] = useState<ModelPreview | null>(null);
  const [previewError, setPreviewError] = useState('');
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [loading, setLoading] = useState(false);
  const gatewayStatus = useStudioStore((state) => state.gatewayStatus);
  const addLog = useStudioStore((state) => state.addLog);
  const setSelectedModelContext = useStudioStore((state) => state.setSelectedModelContext);
  const addTrainingEnvironment = useStudioStore((state) => state.addTrainingEnvironment);
  const initialDone = useRef(false);
  const autoScanDone = useRef(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await gateway.request<ModelListResponse>('models.list', {
        query,
        category: category || null,
        limit: 200,
      }, 60000);
      if (result.total === 0 && !autoScanDone.current) {
        autoScanDone.current = true;
        await gateway.request('models.scan', { copyAssets: false }, 900000);
        const rescanned = await gateway.request<ModelListResponse>('models.list', {
          query,
          category: category || null,
          limit: 200,
        }, 60000);
        setData(rescanned);
        if (rescanned.models.length) {
          initialDone.current = true;
          void selectModel(rescanned.models[0]);
        }
        return;
      }
      setData(result);
      if (!initialDone.current && result.models.length) {
        initialDone.current = true;
        const requested = new URLSearchParams(window.location.search).get('model');
        const preferred = result.models.find((model) => model.id === requested) ?? result.models[0];
        void selectModel(preferred);
      }
    } catch (error) {
      addLog(`模型库读取失败：${(error as Error).message}`, 'error');
    } finally {
      setLoading(false);
    }
  }, [addLog, category, query]);

  useEffect(() => {
    if (gatewayStatus === 'connected') void load();
  }, [gatewayStatus, category, query]);

  const selectModel = async (model: ModelRecord) => {
    try {
      const full = await gateway.request<ModelRecord>('models.get', { modelId: model.id });
      setSelected(full);
      setSelectedModelContext({
        id: full.id,
        name: full.name,
        category: full.category,
        license: full.license,
        stats: full.stats,
        validation: full.validation,
      });
      setPreviewError('');
      const args = Object.fromEntries(full.variants.map((variant) => [variant.name, variant.default]));
      const result = await gateway.request<ModelPreview>('models.preview', {
        modelId: full.id,
        xacroArgs: args,
      }, 120000);
      setPreview(result);
    } catch (error) {
      setPreview(null);
      setPreviewError((error as Error).message);
    }
  };

  const importRos = async () => {
    if (!selected) return;
    try {
      const result = await gateway.request<{ path: string; workspace: string; package: string }>('models.import.ros', { modelId: selected.id }, 180000);
      await gateway.request('build.colcon', { workspace: result.workspace, packagesSelect: [result.package] }, 60000);
      addLog(`模型已导入并开始构建：${result.path}`, 'success');
    } catch (error) {
      addLog(`ROS 导入失败：${(error as Error).message}`, 'error');
    }
  };

  const importSim = async () => {
    if (!selected) return;
    try {
      const args = Object.fromEntries(selected.variants.map((variant) => [variant.name, variant.default]));
      const result = await gateway.request<{
        name: string;
        xmlPath: string;
        nq: number;
        nu: number;
        simState: SimState;
      }>('models.import.sim', { modelId: selected.id, xacroArgs: args }, 180000);
      useStudioStore.getState().setSim(result.simState);
      useStudioStore.getState().setModule('sim');
      addLog(`模型 ${result.name} 已加载到 MuJoCo：${result.nq} DoF，${result.nu} 个执行器。`, 'success');
    } catch (error) {
      addLog(`仿真加载失败：${(error as Error).message}`, 'error');
    }
  };

  const importTraining = async () => {
    if (!selected) return;
    try {
      const result = await gateway.request<{ environment: Record<string, unknown> }>('models.import.training', { modelId: selected.id });
      addTrainingEnvironment({ id: selected.id, name: selected.name, environment: result.environment });
      addLog(`模型 ${selected.name} 已加入训练图。`, 'success');
    } catch (error) {
      addLog(`训练环境生成失败：${(error as Error).message}`, 'error');
    }
  };

  return (
    <div className="model-dock">
      <div className="dock-title-row"><div><span>模型库</span><small>{data?.total ?? 0} 个资产</small></div><button onClick={() => void load()} title="刷新"><LoaderCircle size={13} className={loading ? 'spin' : ''} /></button></div>
      <div className="dock-search"><Search size={13} /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索机器人或厂商" /></div>
      <select className="dock-select" value={category} onChange={(event) => setCategory(event.target.value)}>
        <option value="">全部类别</option>
        {data?.categories.map((item) => <option key={item.category} value={item.category}>{item.category} · {item.count}</option>)}
      </select>
      {loading && !data && (
        <div className="model-dock-skeleton" aria-label="正在加载模型列表">
          {[0, 1, 2, 3].map((item) => <span key={item}><i /><b /></span>)}
        </div>
      )}
      <div className="model-dock-list">
        {data?.models.map((model) => (
          <button key={model.id} className={`model-dock-row ${selected?.id === model.id ? 'active' : ''}`} onClick={() => void selectModel(model)}>
            <div className="model-dock-thumb">
              {model.thumbnailUrl ? <img src={model.thumbnailUrl} alt={`${model.name} 预览`} onError={(event) => { event.currentTarget.style.display = 'none'; }} /> : <span>{model.name.slice(0, 2)}</span>}
            </div>
            <div><strong>{model.name}</strong><small>{model.manufacturer || '未知厂商'} · {model.status === 'available' ? '可用' : '待同步'}</small></div>
            {model.favorite && <Star size={11} fill="currentColor" />}
          </button>
        ))}
      </div>
      {selected && (
        <div className="model-dock-preview">
          <div className="model-dock-preview-head"><strong>{selected.name}</strong><span>{Number(selected.stats.dof ?? 0)} DoF</span></div>
          {preview ? <ModelViewer preview={preview} /> : previewError ? <div className="dock-preview-error">{previewError.split('\n')[0]}</div> : <div className="dock-preview-loading"><LoaderCircle className="spin" size={15} />加载模型</div>}
          <div className="model-dock-actions">
            <button className="primary-button small" onClick={importSim}><Box size={12} />仿真</button>
            <button className="ghost-button" onClick={importRos}><Upload size={12} />ROS</button>
            <button className="ghost-button" onClick={importTraining}><CheckCircle2 size={12} />训练</button>
          </div>
        </div>
      )}
    </div>
  );
}
