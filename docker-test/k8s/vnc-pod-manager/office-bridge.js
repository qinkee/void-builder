#!/usr/bin/env node

/**
 * Office Bridge Service
 * 连接 FileBrowser 和 OnlyOffice Document Server 的中间层
 */

const express = require('express');
const path = require('path');
const fs = require('fs');

const app = express();
const PORT = process.env.OFFICE_BRIDGE_PORT || 8081;
const FILEBROWSER_URL = process.env.FILEBROWSER_URL || 'http://localhost:8080';
const ONLYOFFICE_URL = process.env.ONLYOFFICE_URL || 'http://localhost:9980';
const ONLYOFFICE_PUBLIC_URL = process.env.ONLYOFFICE_PUBLIC_URL || 'http://localhost:9980';
const WORKSPACE_PATH = process.env.FILEBROWSER_ROOT || '/home/nodeuser/workspace';
const FILEBROWSER_USER = process.env.FILEBROWSER_USER || 'admin';
const FILEBROWSER_PASSWORD = process.env.FILEBROWSER_PASSWORD || 'admin';

// FileBrowser 认证 token 缓存
let authToken = null;
let tokenExpiry = 0;

// 获取 FileBrowser 认证 token
async function getFileBrowserToken() {
  // 检查缓存的 token 是否有效（提前 5 分钟刷新）
  const now = Date.now();
  if (authToken && tokenExpiry > now + 5 * 60 * 1000) {
    return authToken;
  }

  try {
    const response = await fetch(`${FILEBROWSER_URL}/api/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        username: FILEBROWSER_USER,
        password: FILEBROWSER_PASSWORD
      })
    });

    if (!response.ok) {
      throw new Error(`Login failed: ${response.status}`);
    }

    authToken = await response.text();
    authToken = authToken.replace(/^"|"$/g, ''); // 移除引号

    // JWT token 通常有效期 1 小时
    tokenExpiry = now + 60 * 60 * 1000;

    return authToken;
  } catch (error) {
    console.error('[Office Bridge] Failed to get FileBrowser token:', error);
    throw error;
  }
}

app.use(express.json());
app.use(express.static(path.join(__dirname, 'public')));

// 文件代理端点 - 为 OnlyOffice 提供无认证访问
app.use('/file', async (req, res) => {
  try {
    // 从 URL 路径中提取文件路径
    const filePath = req.path; // /xxx.docx
    console.log(`[Office Bridge] File proxy request: ${req.method} ${req.path}`);

    if (!filePath || filePath === '/') {
      console.log('[Office Bridge] Error: Missing file path');
      return res.status(400).send('Missing file path');
    }

    const token = await getFileBrowserToken();
    console.log(`[Office Bridge] Retrieved FileBrowser token, fetching: ${FILEBROWSER_URL}/api/raw${filePath}`);

    // 从 FileBrowser 获取文件
    const response = await fetch(`${FILEBROWSER_URL}/api/raw${filePath}`, {
      method: 'GET',
      headers: {
        'X-Auth': token
      }
    });

    if (!response.ok) {
      console.log(`[Office Bridge] FileBrowser returned ${response.status}: ${response.statusText}`);
      return res.status(response.status).send(`Failed to fetch file from FileBrowser: ${response.statusText}`);
    }

    console.log(`[Office Bridge] File fetched successfully, size: ${response.headers.get('content-length')} bytes`);

    // 转发响应头
    res.set('Content-Type', response.headers.get('content-type'));
    res.set('Content-Length', response.headers.get('content-length'));
    res.set('Content-Disposition', response.headers.get('content-disposition') || `attachment; filename="${path.basename(filePath)}"`);

    // 流式传输文件内容
    const buffer = await response.arrayBuffer();
    res.send(Buffer.from(buffer));
    console.log(`[Office Bridge] File sent successfully: ${filePath}`);
  } catch (error) {
    console.error('[Office Bridge] File proxy error:', error);
    res.status(500).send('File proxy error: ' + error.message);
  }
});

// 主页：列出支持的 Office 文件
app.get('/', (req, res) => {
  res.send(`
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="UTF-8">
      <title>Office Bridge - 文档预览</title>
      <style>
        body {
          font-family: Arial, sans-serif;
          max-width: 1200px;
          margin: 0 auto;
          padding: 20px;
          background: #f5f5f5;
        }
        h1 {
          color: #333;
          border-bottom: 3px solid #0066cc;
          padding-bottom: 10px;
        }
        .header {
          background: white;
          padding: 20px;
          border-radius: 8px;
          margin-bottom: 20px;
          box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .actions {
          display: flex;
          gap: 10px;
          margin: 15px 0;
        }
        button, .btn {
          background: #0066cc;
          color: white;
          border: none;
          padding: 10px 20px;
          border-radius: 5px;
          cursor: pointer;
          text-decoration: none;
          display: inline-block;
        }
        button:hover, .btn:hover {
          background: #0052a3;
        }
        .file-list {
          background: white;
          padding: 20px;
          border-radius: 8px;
          box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }
        .file-item {
          display: flex;
          justify-content: space-between;
          align-items: center;
          padding: 15px;
          border-bottom: 1px solid #eee;
          transition: background 0.2s;
        }
        .file-item:hover {
          background: #f9f9f9;
        }
        .file-item:last-child {
          border-bottom: none;
        }
        .file-info {
          flex: 1;
        }
        .file-name {
          font-weight: bold;
          color: #333;
          margin-bottom: 5px;
        }
        .file-meta {
          font-size: 12px;
          color: #666;
        }
        .file-icon {
          font-size: 24px;
          margin-right: 15px;
        }
        .preview-btn {
          background: #28a745;
          color: white;
          padding: 8px 16px;
          border-radius: 4px;
          text-decoration: none;
          font-size: 14px;
        }
        .preview-btn:hover {
          background: #218838;
        }
        .loading {
          text-align: center;
          padding: 40px;
          color: #666;
        }
        .empty {
          text-align: center;
          padding: 40px;
          color: #999;
        }
        .status {
          display: inline-block;
          padding: 4px 12px;
          background: #28a745;
          color: white;
          border-radius: 12px;
          font-size: 12px;
        }
      </style>
    </head>
    <body>
      <div class="header">
        <h1>📄 Office Bridge - 文档预览中心</h1>
        <div style="color: #666; margin: 10px 0;">
          <span class="status">✅ 运行中</span>
          <span style="margin-left: 20px;">工作目录: ${WORKSPACE_PATH}</span>
        </div>
        <div class="actions">
          <button onclick="loadFiles()">🔄 刷新列表</button>
          <a href="${FILEBROWSER_URL}" class="btn" target="_blank">📁 打开 FileBrowser</a>
        </div>
      </div>

      <div class="file-list">
        <h2>Office 文档列表</h2>
        <div id="fileList" class="loading">正在加载文件列表...</div>
      </div>

      <script>
        const getFileIcon = (filename) => {
          const ext = filename.split('.').pop().toLowerCase();
          const icons = {
            'docx': '📝', 'doc': '📝',
            'xlsx': '📊', 'xls': '📊',
            'pptx': '📽️', 'ppt': '📽️',
            'odt': '📄', 'ods': '📈', 'odp': '📊'
          };
          return icons[ext] || '📄';
        };

        const formatSize = (bytes) => {
          if (bytes < 1024) return bytes + ' B';
          if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
          return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
        };

        const formatDate = (date) => {
          return new Date(date).toLocaleString('zh-CN');
        };

        async function loadFiles() {
          const container = document.getElementById('fileList');
          container.innerHTML = '<div class="loading">正在加载文件列表...</div>';

          try {
            const response = await fetch('/api/files');
            const data = await response.json();

            if (!data.files || data.files.length === 0) {
              container.innerHTML = '<div class="empty">暂无 Office 文档<br>请在 FileBrowser 中上传文件</div>';
              return;
            }

            container.innerHTML = data.files.map(file => \`
              <div class="file-item">
                <div style="display: flex; align-items: center; flex: 1;">
                  <span class="file-icon">\${getFileIcon(file.name)}</span>
                  <div class="file-info">
                    <div class="file-name">\${file.name}</div>
                    <div class="file-meta">
                      大小: \${formatSize(file.size)} |
                      修改时间: \${formatDate(file.modified)}
                    </div>
                  </div>
                </div>
                <a href="/preview?file=\${encodeURIComponent(file.path)}"
                   class="preview-btn"
                   target="_blank">
                  👁️ 预览
                </a>
              </div>
            \`).join('');
          } catch (error) {
            container.innerHTML = '<div class="empty" style="color: red;">❌ 加载失败: ' + error.message + '</div>';
          }
        }

        // 页面加载时自动加载文件列表
        loadFiles();
      </script>
    </body>
    </html>
  `);
});

// 预览 Office 文档
app.get('/preview', (req, res) => {
  const filePath = req.query.file;

  if (!filePath) {
    return res.status(400).send('Missing file parameter');
  }

  const fullPath = path.join(WORKSPACE_PATH, filePath);

  if (!fs.existsSync(fullPath)) {
    return res.status(404).send(`File not found: ${filePath}`);
  }

  const fileExt = path.extname(filePath).toLowerCase();
  const supportedExts = ['.docx', '.xlsx', '.pptx', '.doc', '.xls', '.ppt', '.odt', '.ods', '.odp'];

  if (!supportedExts.includes(fileExt)) {
    return res.status(400).send(`Unsupported file type: ${fileExt}`);
  }

  // 确定文档类型
  let documentType = 'word';
  if (['.xlsx', '.xls', '.ods'].includes(fileExt)) {
    documentType = 'cell';
  } else if (['.pptx', '.ppt', '.odp'].includes(fileExt)) {
    documentType = 'slide';
  }

  // 文档 URL（通过 Office Bridge 代理，提供无认证访问）
  // OnlyOffice 需要从容器内访问 Office Bridge，使用 host.docker.internal
  const bridgeInternalUrl = process.env.OFFICE_BRIDGE_INTERNAL_URL || `http://host.docker.internal:${PORT}`;
  const documentUrl = `${bridgeInternalUrl}/file${filePath}`;
  const fileName = path.basename(filePath);

  res.send(`
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="UTF-8">
      <title>${fileName} - Office Preview</title>
      <style>
        body {
          margin: 0;
          padding: 0;
          overflow: hidden;
          height: 100vh;
          display: flex;
          flex-direction: column;
        }
        .header {
          background: #f5f5f5;
          padding: 10px 20px;
          border-bottom: 1px solid #ddd;
          flex-shrink: 0;
        }
        #editor {
          flex: 1;
          width: 100%;
        }
        .error { color: red; padding: 20px; }
      </style>
      <script src="${ONLYOFFICE_PUBLIC_URL}/web-apps/apps/api/documents/api.js"></script>
    </head>
    <body>
      <div class="header">
        <strong>📄 ${fileName}</strong> |
        <a href="${FILEBROWSER_URL}" target="_blank">返回 FileBrowser</a>
      </div>
      <div id="editor"></div>
      <script>
        const config = {
          "document": {
            "fileType": "${fileExt.substring(1)}",
            "key": "doc_${Date.now()}_${Math.random().toString(36).substring(7)}",
            "title": "${fileName}",
            "url": "${documentUrl}"
          },
          "documentType": "${documentType}",
          "editorConfig": {
            "mode": "view",
            "lang": "zh-CN",
            "customization": {
              "autosave": false,
              "comments": false,
              "help": false
            }
          },
          "width": "100%",
          "height": "100%"
        };

        try {
          new DocsAPI.DocEditor("editor", config);
        } catch (error) {
          document.getElementById('editor').innerHTML =
            '<div class="error">❌ OnlyOffice 服务未就绪。请确保 OnlyOffice 已启动在 ${ONLYOFFICE_PUBLIC_URL}</div>';
          console.error('OnlyOffice initialization error:', error);
        }
      </script>
    </body>
    </html>
  `);
});

// API: 获取文档信息
app.get('/api/document-info', (req, res) => {
  const filePath = req.query.file;

  if (!filePath) {
    return res.status(400).json({ error: 'Missing file parameter' });
  }

  const fullPath = path.join(WORKSPACE_PATH, filePath);

  if (!fs.existsSync(fullPath)) {
    return res.status(404).json({ error: 'File not found' });
  }

  const stats = fs.statSync(fullPath);

  res.json({
    path: filePath,
    name: path.basename(filePath),
    size: stats.size,
    modified: stats.mtime,
    previewUrl: `http://localhost:${PORT}/preview?file=${encodeURIComponent(filePath)}`,
    downloadUrl: `${FILEBROWSER_URL}/api/raw${filePath}`
  });
});

// API: 列出所有 Office 文件
app.get('/api/files', (req, res) => {
  try {
    const officeExts = ['.docx', '.xlsx', '.pptx', '.doc', '.xls', '.ppt', '.odt', '.ods', '.odp'];

    const scanDir = (dir, baseDir = '') => {
      let files = [];
      const items = fs.readdirSync(dir);

      for (const item of items) {
        const fullPath = path.join(dir, item);
        const relativePath = path.join(baseDir, item);
        const stats = fs.statSync(fullPath);

        if (stats.isDirectory()) {
          files = files.concat(scanDir(fullPath, relativePath));
        } else {
          const ext = path.extname(item).toLowerCase();
          if (officeExts.includes(ext)) {
            files.push({
              path: '/' + relativePath.replace(/\\/g, '/'),
              name: item,
              size: stats.size,
              modified: stats.mtime
            });
          }
        }
      }

      return files;
    };

    const officeFiles = scanDir(WORKSPACE_PATH);
    res.json({ files: officeFiles, count: officeFiles.length });
  } catch (error) {
    res.status(500).json({ error: error.message });
  }
});

// 健康检查
app.get('/health', (req, res) => {
  res.json({
    status: 'ok',
    service: 'office-bridge',
    filebrowser: FILEBROWSER_URL,
    onlyoffice: ONLYOFFICE_URL,
    workspace: WORKSPACE_PATH
  });
});

// 启动服务
app.listen(PORT, '0.0.0.0', () => {
  console.log(`[Office Bridge] Service started on port ${PORT}`);
  console.log(`[Office Bridge] FileBrowser: ${FILEBROWSER_URL}`);
  console.log(`[Office Bridge] OnlyOffice: ${ONLYOFFICE_URL}`);
  console.log(`[Office Bridge] Workspace: ${WORKSPACE_PATH}`);
  console.log(`[Office Bridge] Access: http://localhost:${PORT}`);
});
