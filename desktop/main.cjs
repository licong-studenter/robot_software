const { app, BrowserWindow, Menu, dialog, ipcMain, shell } = require('electron');
const fs = require('node:fs');
const net = require('node:net');
const path = require('node:path');
const { spawn, spawnSync } = require('node:child_process');

const GATEWAY_HOST = '127.0.0.1';
const GATEWAY_PORT = 8765;
const ROS_ROOT = process.env.ROBOTSTUDIO_ROS_ROOT || 'C:\\dev\\rolling';
const PROJECT_ROOT = app.isPackaged ? process.resourcesPath : path.resolve(__dirname, '..');
const FRONTEND_INDEX = app.isPackaged
  ? path.join(process.resourcesPath, 'frontend', 'index.html')
  : path.join(PROJECT_ROOT, 'frontend', 'dist', 'index.html');
const GATEWAY_SOURCE = app.isPackaged
  ? path.join(process.resourcesPath, 'gateway')
  : path.join(PROJECT_ROOT, 'gateway');
const PROJECT_RUNTIME = 'C:\\Users\\30697\\Desktop\\机器人软件\\RobotStudio\\runtime';
const BUNDLED_RUNTIME = app.isPackaged
  ? path.join(process.resourcesPath, 'runtime')
  : path.join(PROJECT_ROOT, 'runtime');
const MODEL_SEED = app.isPackaged
  ? path.join(process.resourcesPath, 'model-seed')
  : path.join(__dirname, 'model-seed');

let mainWindow = null;
let gatewayProcess = null;
let gatewayOwnedByApp = false;
let quitting = false;
let gatewayLog = null;

function browserWindowFor(event) {
  const window = BrowserWindow.fromWebContents(event.sender);
  return window && window === mainWindow ? window : null;
}

function registerWindowIpc() {
  ipcMain.on('window:minimize', (event) => browserWindowFor(event)?.minimize());
  ipcMain.on('window:close', (event) => browserWindowFor(event)?.close());
  ipcMain.handle('window:is-maximized', (event) => browserWindowFor(event)?.isMaximized() ?? false);
  ipcMain.handle('window:toggle-maximize', (event) => {
    const window = browserWindowFor(event);
    if (!window) return false;
    if (window.isMaximized()) window.unmaximize();
    else window.maximize();
    return window.isMaximized();
  });
  ipcMain.handle('dialog:select-directory', async (event, options = {}) => {
    const window = browserWindowFor(event);
    if (!window) return null;
    const result = await dialog.showOpenDialog(window, {
      title: typeof options.title === 'string' ? options.title : '选择目录',
      defaultPath: typeof options.defaultPath === 'string' ? options.defaultPath : undefined,
      properties: ['openDirectory', 'createDirectory'],
    });
    return result.canceled ? null : result.filePaths[0] || null;
  });
  ipcMain.handle('shell:open-path', async (event, targetPath) => {
    if (!browserWindowFor(event) || typeof targetPath !== 'string') return false;
    return (await shell.openPath(targetPath)) === '';
  });
}

function portOpen(port) {
  return new Promise((resolve) => {
    const socket = net.createConnection({ host: GATEWAY_HOST, port });
    const finish = (value) => {
      socket.removeAllListeners();
      socket.destroy();
      resolve(value);
    };
    socket.setTimeout(700);
    socket.once('connect', () => finish(true));
    socket.once('timeout', () => finish(false));
    socket.once('error', () => finish(false));
  });
}

async function waitForGateway(timeoutMs = 20000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await portOpen(GATEWAY_PORT)) return true;
    await new Promise((resolve) => setTimeout(resolve, 250));
  }
  return false;
}

function gatewayEnvironment() {
  const pixi = path.join(ROS_ROOT, '.pixi', 'envs', 'default');
  const env = { ...process.env };
  env.ROBOTSTUDIO_ROS_ROOT = ROS_ROOT;
  env.ROBOTSTUDIO_WORKSPACES = env.ROBOTSTUDIO_WORKSPACES || 'C:\\dev\\robotstudio_workspaces';
  env.ROBOTSTUDIO_RUNS = env.ROBOTSTUDIO_RUNS || 'C:\\dev\\robotstudio_runs';
  const modelSources = (
    app.isPackaged
      ? [MODEL_SEED]
      : ['C:\\Users\\30697\\Desktop\\机器人软件']
  ).filter((item) => fs.existsSync(item));
  env.ROBOTSTUDIO_MODEL_SOURCES = env.ROBOTSTUDIO_MODEL_SOURCES || modelSources.join(';');
  env.ROBOTSTUDIO_MODEL_SEED = MODEL_SEED;
  env.ROBOTSTUDIO_LIBRARY_ROOT = env.ROBOTSTUDIO_LIBRARY_ROOT || (
    app.isPackaged ? path.join(app.getPath('userData'), 'library') : 'C:\\dev\\robotstudio_library'
  );
  env.ROBOTSTUDIO_RUNTIME_ROOT = fs.existsSync(PROJECT_RUNTIME) ? PROJECT_RUNTIME : BUNDLED_RUNTIME;
  const localTrainingPython = path.join(PROJECT_RUNTIME, '.venv', 'Scripts', 'python.exe');
  if (fs.existsSync(localTrainingPython)) {
    env.ROBOTSTUDIO_TRAIN_PYTHON = localTrainingPython;
  }
  env.PYTHONPATH = [
    path.join(ROS_ROOT, 'Lib', 'site-packages'),
    GATEWAY_SOURCE,
    env.PYTHONPATH || '',
  ].filter(Boolean).join(path.delimiter);
  env.PATH = [
    path.join(pixi, 'Scripts'),
    path.join(ROS_ROOT, 'Scripts'),
    path.join(ROS_ROOT, 'bin'),
    path.join(ROS_ROOT, 'Library', 'bin'),
    path.join(pixi, 'Library', 'bin'),
    pixi,
    env.PATH || '',
  ].filter(Boolean).join(path.delimiter);
  env.AMENT_PREFIX_PATH = ROS_ROOT;
  env.COLCON_PREFIX_PATH = ROS_ROOT;
  env.ROS_DISTRO = 'rolling';
  env.PYTHONIOENCODING = 'utf-8';
  env.PYTHONUTF8 = '1';
  return env;
}

async function ensureGateway() {
  if (await portOpen(GATEWAY_PORT)) return;
  const python = path.join(ROS_ROOT, '.pixi', 'envs', 'default', 'python.exe');
  if (!fs.existsSync(python)) {
    throw new Error(`ROS Python not found: ${python}`);
  }

  const logPath = path.join(app.getPath('userData'), 'gateway.log');
  gatewayLog = fs.createWriteStream(logPath, { flags: 'a' });
  gatewayLog.write(`\n--- ${new Date().toISOString()} starting gateway ---\n`);
  gatewayProcess = spawn(
    python,
    [
      '-m',
      'robotstudio_gateway',
      '--host',
      GATEWAY_HOST,
      '--port',
      String(GATEWAY_PORT),
      '--project-root',
      app.getPath('userData'),
    ],
    {
      cwd: GATEWAY_SOURCE,
      env: gatewayEnvironment(),
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'pipe'],
    },
  );
  gatewayOwnedByApp = true;
  gatewayProcess.stdout.pipe(gatewayLog, { end: false });
  gatewayProcess.stderr.pipe(gatewayLog, { end: false });
  gatewayProcess.on('exit', (code) => {
    if (gatewayLog) gatewayLog.write(`\n--- gateway exited with code ${code} ---\n`);
  });
  if (!(await waitForGateway())) {
    throw new Error(`RobotStudio gateway did not start. See ${logPath}`);
  }
}

function stopGateway() {
  if (!gatewayOwnedByApp || !gatewayProcess || !gatewayProcess.pid) return;
  try {
    spawnSync('taskkill', ['/PID', String(gatewayProcess.pid), '/T', '/F'], {
      windowsHide: true,
      stdio: 'ignore',
    });
  } catch {
    gatewayProcess.kill();
  }
  gatewayProcess = null;
}

function installMenu() {
  const menu = Menu.buildFromTemplate([
    {
      label: '文件',
      submenu: [
        { role: 'reload', label: '重新加载' },
        { role: 'toggleDevTools', label: '开发者工具' },
        { type: 'separator' },
        { role: 'quit', label: '退出' },
      ],
    },
    {
      label: '视图',
      submenu: [
        { role: 'resetZoom', label: '重置缩放' },
        { role: 'zoomIn', label: '放大' },
        { role: 'zoomOut', label: '缩小' },
        { role: 'togglefullscreen', label: '全屏' },
      ],
    },
    {
      label: '帮助',
      submenu: [
        {
          label: '打开项目目录',
          click: () => shell.openPath(PROJECT_ROOT),
        },
      ],
    },
  ]);
  Menu.setApplicationMenu(menu);
}

function createWindow() {
  const requestedWidth = Number(process.env.ROBOTSTUDIO_WINDOW_WIDTH || 1600);
  const requestedHeight = Number(process.env.ROBOTSTUDIO_WINDOW_HEIGHT || 1000);
  mainWindow = new BrowserWindow({
    width: Number.isFinite(requestedWidth) ? requestedWidth : 1600,
    height: Number.isFinite(requestedHeight) ? requestedHeight : 1000,
    minWidth: 1180,
    minHeight: 720,
    show: false,
    frame: false,
    roundedCorners: true,
    backgroundColor: '#EEF3F8',
    title: 'RobotStudio',
    icon: path.join(__dirname, 'build', 'icon.png'),
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
    },
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: 'deny' };
  });
  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });
  mainWindow.on('closed', () => {
    mainWindow = null;
  });
  mainWindow.on('maximize', () => {
    mainWindow?.webContents.send('window:maximized-changed', true);
  });
  mainWindow.on('unmaximize', () => {
    mainWindow?.webContents.send('window:maximized-changed', false);
  });
  const screenshotPath = process.env.ROBOTSTUDIO_SCREENSHOT;
  if (screenshotPath) {
    mainWindow.webContents.once('did-finish-load', () => {
      const delay = Number(process.env.ROBOTSTUDIO_SCREENSHOT_DELAY || 6000);
      setTimeout(async () => {
        try {
          const dumpPath = process.env.ROBOTSTUDIO_DUMP_DOM;
          if (dumpPath) {
            const html = await mainWindow.webContents.executeJavaScript('document.documentElement.outerHTML');
            fs.writeFileSync(dumpPath, html, 'utf8');
          }
          const layoutPath = process.env.ROBOTSTUDIO_DUMP_LAYOUT;
          if (layoutPath) {
            const layout = await mainWindow.webContents.executeJavaScript(`JSON.stringify(
              Array.from(document.querySelectorAll('.model-card')).slice(0, 6).map((el) => {
                const body = el.querySelector('.model-card-body');
                const thumb = el.querySelector('.model-thumb');
                const rect = el.getBoundingClientRect();
                const bodyRect = body ? body.getBoundingClientRect() : null;
                const thumbRect = thumb ? thumb.getBoundingClientRect() : null;
                const cs = getComputedStyle(el);
                const ps = getComputedStyle(el.parentElement);
                return {
                  text: el.textContent,
                  card: { x: rect.x, y: rect.y, w: rect.width, h: rect.height },
                  body: bodyRect && { x: bodyRect.x, y: bodyRect.y, w: bodyRect.width, h: bodyRect.height },
                  thumb: thumbRect && { x: thumbRect.x, y: thumbRect.y, w: thumbRect.width, h: thumbRect.height },
                  display: getComputedStyle(el).display,
                  color: getComputedStyle(el).color,
                  cardStyle: { height: cs.height, minHeight: cs.minHeight, maxHeight: cs.maxHeight, overflow: cs.overflow, position: cs.position, alignSelf: cs.alignSelf, gridRow: cs.gridRow },
                  parentStyle: { height: ps.height, gridAutoRows: ps.gridAutoRows, gridTemplateRows: ps.gridTemplateRows, gridTemplateColumns: ps.gridTemplateColumns, alignItems: ps.alignItems, alignContent: ps.alignContent, display: ps.display, overflow: ps.overflow }
                };
              })
            )`);
            fs.writeFileSync(layoutPath, layout, 'utf8');
          }
          const image = await mainWindow.webContents.capturePage();
          fs.writeFileSync(screenshotPath, image.toPNG());
        } finally {
          app.quit();
        }
      }, Number.isFinite(delay) ? delay : 6000);
    });
  }
  const initialModule = process.env.ROBOTSTUDIO_INITIAL_MODULE;
  const initialModel = process.env.ROBOTSTUDIO_INITIAL_MODEL;
  const query = new URLSearchParams();
  if (initialModule) query.set('module', initialModule);
  if (initialModel) query.set('model', initialModel);
  mainWindow.loadFile(
    FRONTEND_INDEX,
    query.size ? { search: `?${query.toString()}` } : undefined,
  );
}

if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });

  app.whenReady().then(async () => {
    if (!fs.existsSync(FRONTEND_INDEX)) {
      dialog.showErrorBox('RobotStudio', `Frontend build not found:\n${FRONTEND_INDEX}`);
      app.quit();
      return;
    }
    installMenu();
    registerWindowIpc();
    try {
      await ensureGateway();
    } catch (error) {
      dialog.showErrorBox(
        'RobotStudio gateway',
        `${error.message}\n\nThe UI will open in offline mode. Start the gateway later with scripts\\start-gateway.ps1.`,
      );
    }
    createWindow();
  });

  app.on('before-quit', () => {
    quitting = true;
    stopGateway();
    if (gatewayLog) gatewayLog.end();
  });
  app.on('window-all-closed', () => app.quit());
}
