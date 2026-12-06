import { ExternalLink, Package, Search, Trash2 } from 'lucide-react';
import { useEffect, useState } from 'react';
import { gateway } from '../api/gateway';
import { useStudioStore } from '../stores/studioStore';

interface ExtensionRecord {
  id: string;
  name: string;
  version: string;
  type: string;
  description: string;
  permissions: string[];
  enabled: boolean;
}

interface OpenVsxRecord {
  id: string;
  namespace: string;
  name: string;
  displayName: string;
  version: string;
  description: string;
  downloadCount: number;
  downloadUrl: string;
  iconUrl?: string;
}

export function ExtensionDock() {
  const gatewayStatus = useStudioStore((state) => state.gatewayStatus);
  const addLog = useStudioStore((state) => state.addLog);
  const [extensions, setExtensions] = useState<ExtensionRecord[]>([]);
  const [marketUrl, setMarketUrl] = useState('');
  const [search, setSearch] = useState('');
  const [localPath, setLocalPath] = useState('');
  const [marketQuery, setMarketQuery] = useState('ros2');
  const [marketResults, setMarketResults] = useState<OpenVsxRecord[]>([]);
  const [marketBusy, setMarketBusy] = useState(false);

  const load = async () => {
    try {
      const result = await gateway.request<{ extensions: ExtensionRecord[]; marketplaceUrl: string }>('extensions.list');
      setExtensions(result.extensions);
      setMarketUrl(result.marketplaceUrl);
    } catch (error) {
      addLog(`扩展列表读取失败：${(error as Error).message}`, 'error');
    }
  };

  useEffect(() => {
    if (gatewayStatus === 'connected') void load();
  }, [gatewayStatus]);

  const toggle = async (item: ExtensionRecord) => {
    await gateway.request('extensions.setEnabled', { extensionId: item.id, enabled: !item.enabled });
    await load();
  };

  const install = async () => {
    if (!localPath.trim()) return;
    try {
      await gateway.request('extensions.installLocal', { path: localPath.trim() });
      setLocalPath('');
      await load();
      addLog('本地扩展已安装。', 'success');
    } catch (error) {
      addLog(`扩展安装失败：${(error as Error).message}`, 'error');
    }
  };

  const searchMarket = async () => {
    if (!marketQuery.trim()) return;
    setMarketBusy(true);
    try {
      const result = await gateway.request<{ extensions: OpenVsxRecord[] }>('extensions.searchOpenVsx', {
        query: marketQuery.trim(),
        size: 12,
      }, 120000);
      setMarketResults(result.extensions);
    } catch (error) {
      addLog(`Open VSX 搜索失败：${(error as Error).message}`, 'error');
    } finally {
      setMarketBusy(false);
    }
  };

  const installMarket = async (item: OpenVsxRecord) => {
    try {
      await gateway.request('extensions.installOpenVsx', {
        namespace: item.namespace,
        name: item.name,
        version: item.version,
      }, 300000);
      addLog(`Open VSX 扩展已安装：${item.displayName}${item.version}`, 'success');
      await load();
    } catch (error) {
      addLog(`Open VSX 安装失败：${(error as Error).message}`, 'error');
    }
  };

  const visible = extensions.filter((item) => !search || `${item.name} ${item.description}`.toLowerCase().includes(search.toLowerCase()));
  return (
    <div className="extension-dock">
      <div className="dock-title-row"><div><span>扩展中心</span><small>{extensions.length} 个扩展</small></div><a href={marketUrl} target="_blank" rel="noreferrer" title="打开在线市场"><ExternalLink size={13} /></a></div>
      <div className="dock-search"><Search size={13} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="搜索已安装扩展" /></div>
      <div className="extension-list">
        {visible.map((item) => (
          <div className="extension-row" key={item.id}>
            <div className="extension-icon"><Package size={14} /></div>
            <div className="extension-copy"><strong>{item.name}</strong><small>{item.type} · v{item.version}</small><p>{item.description}</p><div>{item.permissions.map((permission) => <span key={permission}>{permission}</span>)}</div></div>
            <button className={`toggle ${item.enabled ? 'on' : ''}`} onClick={() => void toggle(item)}><i /></button>
            {item.type === 'local' && <button className="extension-remove" onClick={async () => { await gateway.request('extensions.remove', { extensionId: item.id }); await load(); }}><Trash2 size={12} /></button>}
          </div>
        ))}
      </div>
      <div className="local-install">
        <label>安装本地 .vsix / .zip</label>
        <input value={localPath} onChange={(event) => setLocalPath(event.target.value)} placeholder="C:\\path\\extension.vsix" />
        <button className="primary-button full" onClick={() => void install()}>安装扩展</button>
      </div>
      <div className="market-search">
        <label>Open VSX 在线市场</label>
        <div className="dock-search"><Search size={13} /><input value={marketQuery} onChange={(event) => setMarketQuery(event.target.value)} placeholder="搜索 ROS2、URDF、MCAP…" /></div>
        <button className="ghost-button full" onClick={() => void searchMarket()} disabled={marketBusy}>{marketBusy ? '搜索中…' : '搜索扩展'}</button>
        {marketResults.map((item) => (
          <div className="market-result" key={item.id}>
            <div><strong>{item.displayName}</strong><small>{item.namespace}.{item.name} · v{item.version}</small><p>{item.description}</p></div>
            <button onClick={() => void installMarket(item)}>安装</button>
          </div>
        ))}
      </div>
      <div className="env-note">开放市场扩展不限制来源。安装前请核对来源、权限和版本，第三方扩展在本地运行。</div>
    </div>
  );
}
