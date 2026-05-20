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

## 小程序版本

微信开发者工具中选择“导入项目”，项目目录选择：

```text
D:\微信小程序开发\new-chat-2\miniprogram
```

小程序版保留网页端的上传、字段映射、自动匹配、评估、差异处理和导出能力，并针对手机操作增加了底部功能切换和底部命令栏。开发者工具调试本地接口时，项目已关闭 URL 校验；运行真实匹配前请先启动上面的本地服务。

### 小程序登录与后台

小程序端已加入微信登录界面，并预留 CloudBase 后台：

- `cloudfunctions/userLogin`：微信登录并写入用户资料
- `cloudfunctions/createMatchJob`：登记客户上传表格与匹配任务
- `cloudfunctions/saveReportAsset`：登记生成后的结果表格
- `docs/cloudbase-backend-design.md`：数据库集合、云存储路径和权限设计

当前小程序已绑定云开发环境：

```text
cloud1-d9gplh0t75a05042b
```

注意：微信小程序运行时不会自动读取根目录 `.env`。云环境 ID 已直接写入 `miniprogram/app.js` 的 `wx.cloud.init` 与 `globalData.cloudConfig`。`.env` 只适合作为你本地命令行脚本的辅助配置。

使用前请确认云开发控制台已存在以下集合：

```text
users
match_jobs
file_assets
review_actions
```

然后在微信开发者工具中右键 `cloudfunctions` 下的函数目录，上传并部署。

## 主要文件

- `server.py`：本地 HTTP 服务与匹配接口
- `matcher_engine.py`：发票与账务明细匹配逻辑
- `index.html`：MVP 页面结构
- `styles.css`：界面视觉样式
- `app.js`：页面交互与数据渲染
- `miniprogram/`：微信开发者工具小程序 MVP
- `cloudfunctions/`：小程序登录、匹配任务、报表登记云函数
- `docs/cloudbase-backend-design.md`：CloudBase 后台设计
- `sample-data.js` / `sample-match-report.json`：示例匹配数据
