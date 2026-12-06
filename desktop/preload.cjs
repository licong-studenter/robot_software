const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('robotstudioWindow', {
  minimize: () => ipcRenderer.send('window:minimize'),
  toggleMaximize: () => ipcRenderer.invoke('window:toggle-maximize'),
  close: () => ipcRenderer.send('window:close'),
  isMaximized: () => ipcRenderer.invoke('window:is-maximized'),
  onMaximizedChange: (callback) => {
    const listener = (_event, maximized) => callback(Boolean(maximized));
    ipcRenderer.on('window:maximized-changed', listener);
    return () => ipcRenderer.removeListener('window:maximized-changed', listener);
  },
});

contextBridge.exposeInMainWorld('robotstudioDialog', {
  selectDirectory: (options = {}) => ipcRenderer.invoke('dialog:select-directory', options),
});

contextBridge.exposeInMainWorld('robotstudioShell', {
  openPath: (path) => ipcRenderer.invoke('shell:open-path', path),
});
