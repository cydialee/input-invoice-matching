# 进项发票匹配

一个用于进项发票认证清单与账务明细账勾稽匹配的 MVP 原型。

## 功能

- 上传认证清单与进项明细账 Excel/CSV
- 自动匹配发票、凭证、税额与入账科目
- 展示匹配率、返工率、未匹配与需复核项目
- 导出匹配结果 Excel
- 提供日系都市 RPG 风格的移动端优先界面原型

## 本地运行

```powershell
& 'C:\Users\zsgjl\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe' 'D:\微信小程序开发\new-chat-2\server.py'
```

然后打开：

```text
http://127.0.0.1:8765/
```

如果你在项目目录内，也可以运行：

```powershell
python server.py
```

## 主要文件

- `server.py`：本地 HTTP 服务与匹配接口
- `matcher_engine.py`：发票与账务明细匹配逻辑
- `index.html`：MVP 页面结构
- `styles.css`：界面视觉样式
- `app.js`：页面交互与数据渲染
- `sample-data.js` / `sample-match-report.json`：示例匹配数据
