# 部署说明

本项目有两种使用方式：当前 Windows 本机部署，或通用的 Python/Docker 部署。两种方式都只使用无凭据模板；真实 `.env`、号池状态和 Key 文件必须单独保存。

## 当前 Windows 本机部署

项目目录为 `<project-path> `http://127.0.0.1:8080`。

1. 确认已安装 Python 3.10+。
2. 首次恢复时执行：

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   Copy-Item .env.local.example .env
   ```

3. 编辑 `.env`，替换管理密码、网关密钥和 `KEY_POOL_SYNC_SECRET`；不要把填写后的文件提交到 Git。
4. 双击 `start.cmd` 启动，`stop.cmd` 停止，`status.cmd` 检查端口和页面。
5. 打开 `http://127.0.0.1:8080/key-pools` 添加并同步上游。

恢复已有部署时，除了源码还要从安全备份恢复 `.env` 和 `KEY_POOL_SYNC_STATE_FILE` 指向的状态文件。状态加密密钥必须与原部署一致，否则需要重新登录同步。

## 通用 Python 部署

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe main.py
```

通用模板默认使用 8080 端口和单一上游。按[完整配置项](configuration.md)设置 `UPSTREAM_URL`、`PROVIDER`、`LISTEN_PORT` 和重试参数即可。生产环境建议只监听内网地址，并配置 `ADMIN_PASSWORD`、`PROXY_API_KEY` 和 `KEY_POOL_SYNC_SECRET`。

## Docker Compose

```powershell
Copy-Item .env.example .env
docker compose up -d --build
```

`compose.yaml` 会挂载 `.env` 和 `logs/`，供配置中心持久化和日志保存。不要把 `key_pool.csv`、状态文件或日志目录映射到公共共享位置。在线号池依赖单进程内存状态，请保持单 worker、单副本运行。

国内网络可使用 `.env.cn.example` 中的镜像配置；旧 Linux 内核才使用 `compose.legacy.yaml`。

## 升级

先停止服务并备份 `.env`、状态文件和必要日志，再更新源码和依赖，运行完整测试后启动：

```powershell
git pull
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -q
.\start.cmd
```

新增上游、停用 Key、调整优先级属于运行时页面操作，不需要改源码或重启。详见[中文使用说明](usage-zh.md)。
