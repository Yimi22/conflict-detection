# 扩展菱形校园网络拓扑说明

## 1. 拓扑概述

本拓扑用于在 Mininet/Ryu 环境中验证现有 SDN 意图网络实验流程：

自然语言意图 -> Policy IR -> 冲突检测 -> 冲突修复 -> OpenFlow 规则下发 -> Mininet 验证

当前拓扑名称为 `extended_diamond_campus`。在原始 8 台交换机、8 台主机基础上，现已扩展为 **10 台交换机 + 12 台主机，共 22 个节点**。

## 2. 设备与分区

### 2.1 交换机角色

- `s1`：入口核心交换机
- `s2`：低带宽路径交换机
- `s3`：高带宽路径交换机，同时连接监控区和实验室区
- `s4`：出口核心交换机
- `s5`：学生区接入交换机
- `s6`：教职工区接入交换机
- `s7`：服务器区接入交换机
- `s8`：监控区接入交换机
- `s9`：访客区接入交换机
- `s10`：实验室区接入交换机

### 2.2 主机与网络区域（zone）

- `student_zone`：`h_stu1`、`h_stu2`
- `staff_zone`：`h_teacher`、`h_admin`
- `server_zone`：`h_web`、`h_db`、`h_cache`、`h_file`
- `monitor_zone`：`h_monitor`
- `guest_zone`：`h_guest`
- `lab_zone`：`h_lab1`、`h_lab2`

这里的 `zone` 表示**网络区域**，用于表达主机所属接入域、逻辑前缀和策略作用范围。

### 2.3 主机身份语义（role）

当前拓扑同时区分主机身份语义：

- `student_role`：`h_stu1`、`h_stu2`
- `teacher_role`：`h_teacher`
- `admin_role`：`h_admin`
- `guest_role`：`h_guest`
- `lab_user_role`：`h_lab1`
- `device_role`：`h_lab2`
- `server_role`：`h_web`、`h_db`、`h_cache`、`h_file`

这里的 `role` 表示**主机或访问主体身份**，用于补充说明同一网络区域内不同主机的访问语义差异。

其中：

- `h_teacher` 与 `h_admin` 同属 `staff_zone`
- 但分别属于 `teacher_role` 与 `admin_role`

这表示二者共享同一接入区域和逻辑前缀，但业务身份不同。

### 2.4 服务器业务语义（service）

服务器区固定了以下业务语义：

- `web_service`
  - `host = h_web`
  - `ip = 10.0.3.1`
  - `protocol = tcp`
  - `ports = [80, 443]`

- `db_service`
  - `host = h_db`
  - `ip = 10.0.3.2`
  - `protocol = tcp`
  - `ports = [3306]`

- `cache_service`
  - `host = h_cache`
  - `ip = 10.0.3.3`
  - `protocol = tcp`
  - `ports = [6379]`

- `file_service`
  - `host = h_file`
  - `ip = 10.0.3.4`
  - `protocol = tcp`
  - `ports = [2049]`

这里的 `service` 表示**服务器业务类型**，用于把“访问 Web”“访问数据库”“访问文件服务”这类自然语言意图映射到固定主机与端口语义。

### 2.5 运行时 IP 与逻辑前缀的区分

当前拓扑不引入 `LinuxRouter`，仍然是面向 SDN/OpenFlow 策略验证的二层可达实验拓扑。

因此这里采用两层地址语义：

- **运行时 IP 掩码使用 `/8`**
  - 用于 Mininet 主机实际配置
  - 目的是在无三层网关条件下，让不同逻辑区域主机在二层实验中可以直接通信
  - 例如：`h_stu1 = 10.0.1.1/8`，`h_web = 10.0.3.1/8`，`h_guest = 10.0.5.1/8`

- **逻辑分区前缀使用 `/24`**
  - 用于 `topology_info.json`、文档描述、Policy IR 语义映射和后续 RAG/冲突检测建模
  - 例如：
    - `student_zone = 10.0.1.0/24`
    - `staff_zone = 10.0.2.0/24`
    - `server_zone = 10.0.3.0/24`
    - `monitor_zone = 10.0.4.0/24`
    - `guest_zone = 10.0.5.0/24`
    - `lab_zone = 10.0.6.0/24`

可以把这种设计理解为：

- `/8`：Mininet 运行时二层可达配置
- `/24`：策略语义分区与冲突检测使用的逻辑前缀

## 3. 拓扑结构

### 3.1 原基础菱形骨干

基础骨干仍然保留，仍然是一个双路径菱形：

- 接入到入口核心：
  - `s5 -> s1`
  - `s6 -> s1`
- 低带宽高时延路径：
  - `s1 -> s2 -> s4`
- 高带宽低时延路径：
  - `s1 -> s3 -> s4`
- 出口到服务器区：
  - `s4 -> s7`
- 监控支路：
  - `s3 -> s8`

### 3.2 新增增强区域

在原基础拓扑之上，新增两个校园业务区域：

- 访客区：
  - `s9 -> s1`
  - `h_guest -> s9`

- 实验室区：
  - `s10 -> s3`
  - `h_lab1 -> s10`
  - `h_lab2 -> s10`

并在服务器区新增：

- `h_file -> s7`

这样形成的语义是：

- 访客区更偏入口侧接入，适合做受限访问、边界控制类实验
- 实验室区接入高带宽路径侧，适合做文件传输、设备流量、QoS 和资源冲突类实验

## 4. 关键链路与路径

### 4.1 主干链路

- `s5 - s1`：`20 Mbps`, `2ms`
- `s6 - s1`：`20 Mbps`, `2ms`
- `s1 - s2`：`5 Mbps`, `20ms`
- `s2 - s4`：`5 Mbps`, `20ms`
- `s1 - s3`：`20 Mbps`, `5ms`
- `s3 - s4`：`20 Mbps`, `5ms`
- `s4 - s7`：`20 Mbps`, `2ms`
- `s3 - s8`：`10 Mbps`, `2ms`
- `s9 - s1`：`20 Mbps`, `2ms`
- `s10 - s3`：`20 Mbps`, `2ms`

### 4.2 接入链路

所有主机接入链路统一使用：

- `100 Mbps`
- `1ms`

这样可以把主要瓶颈留在主干路径上，而不是主机接入口。

### 4.3 三条关键路径

- `low_bw_path = s1 -> s2 -> s4`
  - 瓶颈带宽：`5 Mbps`
  - 用于低带宽、高时延路径实验

- `high_bw_path = s1 -> s3 -> s4`
  - 瓶颈带宽：`20 Mbps`
  - 用于高带宽、低时延路径实验

- `mirror_path = s3 -> s8`
  - 用于监控区承载镜像与日志审计相关流量

## 5. Mininet 拓扑与控制器边界

下面这些约束仍然保留：

1. Mininet 拓扑只负责提供虚拟网络。
2. `simple_switch_13` 只能用于基础连通性测试，不能验证正式策略。
3. 正式的 `ALLOW`、`DENY`、`QOS`、`REDIRECT`、`MIRROR`、`LOG` 需要由自定义 Ryu 控制器或 `ovs-ofctl` 静态流表下发。
4. 路径选择实验不能依赖 `simple_switch_13`，而应显式安装流表，使流量走 `low_bw_path` 或 `high_bw_path`。
5. `topology_info.json` 中保留路径和端口映射信息，后续 `flow_rule_generator` 可以根据这些信息生成 OpenFlow 规则。

## 6. 关于当前版本不加入 LinuxRouter

当前版本继续使用：

- `RemoteController 127.0.0.1:6633`
- `OVSSwitch`
- `OpenFlow13`

但不加入 `LinuxRouter`。这意味着当前拓扑首先服务于：

- 交换机连接关系验证
- 路径选择验证
- 输出端口映射导出
- Policy IR 到流表动作的转换准备

它不是完整三层校园网络仿真，这个边界应在实验解释中明确说明。

同时，这也解释了为什么主机运行时掩码统一采用 `/8`，而不是直接按逻辑分区使用 `/24`。当前设计的目标是优先保证无路由器条件下的二层可达性，同时保留 `/24` 前缀作为上层策略语义边界。

## 7. 运行时端口映射

拓扑启动后会自动导出：

- `configs/runtime_port_map.json`

其中记录每台交换机到相邻节点的端口号，例如：

- `s1 -> s2` 使用哪个端口
- `s1 -> s3` 使用哪个端口
- `s4 -> s7` 使用哪个端口
- `s9 -> s1` 使用哪个端口
- `s10 -> s3` 使用哪个端口

这个文件可直接用于把修复后的 `Policy IR` 转为 OpenFlow `output` 端口动作。

## 8. 四类冲突的实验映射建议

### 8.1 行为冲突

示例：

- `h_stu1 -> h_web`
- `h_guest -> h_web`

可以构造：

- 一条 `ALLOW`
- 一条 `DENY`

验证重点是修复后最终下发到骨干交换机或入口交换机的规则是否改变了访问结果。

### 8.2 冗余冲突

示例：

- 学生区到 `h_web` 的重复允许规则
- 访客区到 `h_web` 的重复拒绝规则

验证重点是修复后规则数量是否减少、匹配范围是否收敛。

### 8.3 遮蔽冲突

示例：

- 针对整个 `student_zone` 或 `guest_zone` 的泛化拒绝规则
- 遮蔽针对 `h_stu1` 或 `h_guest` 某项服务的例外允许规则

验证重点是修复后更具体规则是否能真正命中。

### 8.4 资源冲突

示例：

- 多条业务流同时压到 `s1 -> s2 -> s4` 的 `5 Mbps` 瓶颈路径
- 实验室区到 `h_file` 的大文件流量与学生区/教职工区业务同时竞争主干资源

验证重点是修复后是否将业务引导到 `high_bw_path`，或降低带宽需求，避免超过瓶颈容量。

## 9. 新增区域带来的实验价值

扩展后的 22 节点拓扑相较于基础版本，更适合补充这些校园业务场景：

- 访客区与学生区的差异化访问控制
- 实验室设备与实验室用户主机的差异化授权
- `staff_zone` 内教师主机与管理主机的差异化授权
- 文件服务器大流量业务的 QoS 与资源冲突
- 从入口侧区域到服务器区的多角色访问策略比较

## 10. 相关文件

- `topologies/extended_diamond_campus.py`
- `configs/topology_info.json`
- `configs/runtime_port_map.json`
- `docs/topology_description.md`

## 11. 运行方式

先启动 Ryu 控制器。基础连通性测试可以用：

```bash
ryu-manager ryu.app.simple_switch_13
```

然后启动拓扑：

```bash
sudo python3 topologies/extended_diamond_campus.py
```

进入 Mininet CLI 后可先做：

```bash
nodes
net
```

正式策略实验应改为使用自定义 Ryu 控制器，或由实验脚本显式下发 `ovs-ofctl` 静态流表。
