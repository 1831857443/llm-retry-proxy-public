# 备份与恢复

本仓库用于保存网关源码、测试、页面、脚本和配置模板。凭据与运行状态不进入 GitHub，即使仓库设置为私人仓库也不把它们当作安全边界。

## 需要单独保存的本机文件

在停止网关后，把下面文件放在受信任的本地加密位置：

- `.env`：本地入口、管理密码、网关密钥及运行配置。
- `key_pool_sync.json`（或 `.env` 中 `KEY_POOL_SYNC_STATE_FILE` 指定的文件）：在线上游登录会话、同步 Key 快照、启停状态和优先级。
- `key_pool.csv`：如果使用静态号池。
- `logs/`：仅在需要保留审计或排错记录时备份。

默认状态文件位于 `logs/.key_pool_sync.json`；当前部署也可能在项目根目录使用 `key_pool_sync.json`。以 `.env` 的 `KEY_POOL_SYNC_STATE_FILE` 为准。

## 从 GitHub 恢复源码

```powershell
git clone https://github.com/example-user/llm-retry-proxy.git <project-path>
cd <project-path>
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

然后从安全位置恢复 `.env` 和状态文件。首次使用时可以先复制模板：

```powershell
Copy-Item .env.local.example .env
```

编辑 `.env`，至少设置管理密码、网关访问密钥和监听端口；如果要恢复在线同步号池，还要恢复状态文件并确保 `KEY_POOL_SYNC_SECRET` 与原部署一致。密钥不匹配时，网关会清空无法解密的会话和 Key 快照，需要重新登录同步。

启动后检查：

```powershell
.\start.cmd
.\status.cmd
```

管理页面：`http://127.0.0.1:8080/key-pools`。

## 不要恢复的内容

不要把 `.venv`、`logs`、历史备份目录、临时截图或测试输出复制到仓库；不要在 issue、Pull Request、聊天或公开链接中粘贴 `.env`、完整上游 Key、管理密码、网关密钥或同步状态文件。

## 上传前自检

```powershell
git status --short --ignored
git check-ignore .env key_pool_sync.json logs _backup-auto-routing-20261005-091928
```

`git check-ignore` 应该为这些本机文件给出忽略规则。若某个敏感文件已经被 Git 跟踪，先使用 `git rm --cached` 移除索引，再检查是否需要轮换已经暴露的凭据。
