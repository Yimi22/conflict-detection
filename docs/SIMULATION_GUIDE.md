# 仿真环境指南（Mininet + Ryu）

## 环境准备

### Windows：WSL2（推荐）

1. **安装 WSL2**：`wsl --install -d Ubuntu-22.04`
2. **在 WSL 中安装**：
   ```bash
   git clone https://github.com/mininet/mininet && cd mininet && ./util/install.sh -a
   pip3 install ryu
   ```
3. **配置 .env**：`RYU_CONTROLLER_URL=http://localhost:8080`（WSL2 与 Windows 共享 localhost）

### Windows：虚拟机

若使用虚拟机（如 VMware），需在 `.env` 中设置：`RYU_CONTROLLER_URL=http://<虚拟机IP>:8080`

### Linux

```bash
# Mininet
git clone https://github.com/mininet/mininet && cd mininet && ./util/install.sh -a
# Ryu
pip3 install ryu
```

## 启动步骤

1. **启动 Ryu**：`ryu-manager ryu.app.simple_switch_13 ryu.app.ofctl_rest`
2. **启动 Mininet**：`sudo mn --controller=remote,ip=127.0.0.1,port=6633 --switch ovsk,protocols=OpenFlow13`
3. **启动项目**：`python start_api.py`，`python start_frontend.py`，勾选「部署到仿真网络」执行

## 验证

```bash
# 测试 Ryu 连接
curl http://localhost:8080/stats/switches

# 在 Mininet 中验证策略（h2 起 HTTP 后）
h1 curl -m 3 http://10.0.0.2:80   # 若 DENY 策略生效，应超时

# 查看流表（虚拟机内）
sudo ovs-ofctl dump-flows s1 -O OpenFlow13
```

## 常见问题

- **连接失败**：检查 Ryu 是否启动、`RYU_CONTROLLER_URL` 是否正确
- **WSL2 网络**：WSL2 与 Windows 共享 localhost，无需端口转发
- **虚拟机**：需用虚拟机 IP，并确保防火墙放行 8080
