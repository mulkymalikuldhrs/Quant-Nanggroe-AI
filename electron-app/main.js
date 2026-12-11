const { app, BrowserWindow } = require('electron');
const path = require('path');

let mainWindow;

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js')
    },
    title: 'QNA Trading Platform',
    icon: path.join(__dirname, 'public', 'qna-icon.png')
  });
  mainWindow.loadFile('src/index.html');
}

// No daemon autostart. Opening a viewer must never start money-moving
// software: the live loop is started deliberately (`qna.py daemon` or
// launch.bat daemon) and must stay fail-closed. This window only renders.

app.whenReady().then(() => {
  createWindow();
  app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });
});
app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
