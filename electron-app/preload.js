const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('qnaAPI', {
  getDaemonLog: () => ipcRenderer.invoke('get-daemon-log'),
  sendCommand: (cmd) => ipcRenderer.invoke('send-command', cmd),
  getStatus: () => ipcRenderer.invoke('get-status')
});
