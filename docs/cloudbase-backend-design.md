# 小程序后台设计

## 目标

小程序端使用微信原生身份和 CloudBase 后台，保存用户登录信息、客户上传表格、匹配任务、生成结果表格与复核记录。

## 登录

小程序端点击“微信一键登录”后：

1. `wx.getUserProfile` 获取昵称和头像，仅用于界面展示。
2. 调用云函数 `userLogin`。
3. 云函数通过 `cloud.getWXContext()` 获取可信 `OPENID`。
4. `users` 集合用 `OPENID` 作为文档 ID 写入或更新用户资料。

## 数据集合

### users

```js
{
  _id: "OPENID",
  openid: "OPENID",
  appid: "小程序 APPID",
  unionid: "可选",
  nickName: "微信用户昵称",
  avatarUrl: "头像地址",
  createdAt: Date,
  updatedAt: Date,
  lastLoginAt: Date
}
```

### match_jobs

```js
{
  _id: "job id",
  ownerOpenid: "OPENID",
  period: "2026-04",
  status: "uploaded | matching | matched | failed | reviewed",
  files: {
    certification: { fileID, name },
    ledger: { fileID, name }
  },
  summary: {
    invoice_count: 191,
    matched_count: 136,
    review_count: 55,
    unmatched_count: 39,
    auto_match_rate: 0.712,
    rework_rate: 0.288
  },
  downloadUrl: "本地或 HTTP 后端生成的下载地址",
  reportFileIDs: ["cloud://.../reports/result.xlsx"],
  reviewRequired: 55,
  unmatchedCount: 39,
  createdAt: Date,
  updatedAt: Date
}
```

### file_assets

```js
{
  _id: "asset id",
  jobId: "match_jobs._id",
  ownerOpenid: "OPENID",
  kind: "certification | ledger | match_report | exception_report | audit_trace",
  storageRole: "upload | generated",
  fileID: "cloud://...",
  name: "文件名.xlsx",
  createdAt: Date
}
```

### review_actions

```js
{
  _id: "action id",
  jobId: "match_jobs._id",
  ownerOpenid: "OPENID",
  invoiceUid: "I11",
  action: "confirm | replace_candidate | mark_unmatched | note",
  payload: {},
  createdAt: Date
}
```

## 云存储路径

```text
users/{openid}/uploads/{timestamp}-cert-{filename}
users/{openid}/uploads/{timestamp}-ledger-{filename}
users/{openid}/reports/{jobId}/match-result.xlsx
users/{openid}/reports/{jobId}/exceptions.xlsx
users/{openid}/reports/{jobId}/audit-trace.xlsx
```

## 云函数

- `userLogin`：登录并写入 `users`。
- `createMatchJob`：登记一次匹配任务，写入上传文件和汇总数据。
- `saveReportAsset`：登记生成后的报表文件，并关联到任务。

### 小程序调用要求

小程序端使用 `wx.cloud.callFunction` 调用云函数，因此这三个函数必须是普通云函数/Event Function，入口形态应为：

```js
exports.main = async (event, context) => {}
```

不要把它们创建成 HTTP 函数、云托管服务或网关入口。如果开发者工具提示：

```text
FunctionType parameter is invalid
```

优先检查云开发控制台里同名函数的类型。解决方式是删除/重命名错误类型的同名函数，然后按 `cloudfunctions/userLogin`、`cloudfunctions/createMatchJob`、`cloudfunctions/saveReportAsset` 目录重新上传部署为普通云函数。

## 权限建议

- 所有集合按 `ownerOpenid` 做用户隔离。
- 云函数中必须用 `cloud.getWXContext().OPENID` 作为真实用户身份。
- 不信任前端传入的 `openid`。
- 云存储文件路径包含 `openid`，避免不同客户文件混放。
- 生产环境中建议将匹配计算迁移到 CloudRun 或 HTTP 云函数，避免小程序直接调用本地 `127.0.0.1`。
