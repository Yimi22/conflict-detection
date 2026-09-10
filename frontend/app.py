"""
Gradio Web界面：展示网络策略冲突检测与自修复系统（前后端分离版本）

前端只负责展示，所有业务逻辑通过调用后端API实现。
"""
from __future__ import annotations
from typing import List
import sys
import io
import requests
import json

# Windows系统设置UTF-8编码（必须在导入其他模块之前）
if sys.platform == 'win32':
    try:
        sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
        sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')
    except Exception:
        pass

import gradio as gr


# ==================== 配置 ====================

# 后端API地址（可以通过环境变量配置）
import os
API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")


# ==================== API客户端 ====================

class APIClient:
    """后端API客户端"""
    
    def __init__(self, base_url: str = API_BASE_URL):
        self.base_url = base_url.rstrip('/')
        self.session = requests.Session()
        self.session.timeout = 300  # 5分钟超时
    
    def translate_intent(self, intent: str) -> dict:
        """调用意图翻译API"""
        response = self.session.post(
            f"{self.base_url}/api/translate",
            json={"intent": intent}
        )
        response.raise_for_status()
        return response.json()
    
    def detect_conflicts(self, policies: List[dict]) -> dict:
        """调用冲突检测API"""
        response = self.session.post(
            f"{self.base_url}/api/detect",
            json={"policies": policies}
        )
        response.raise_for_status()
        return response.json()
    
    def run_workflow(self, intent: str, max_iterations: int = 3, model_name: str = None, deploy_to_simulation: bool = False) -> dict:
        """调用完整工作流API"""
        payload = {"intent": intent, "max_repair_iterations": max_iterations}
        if model_name:
            payload["model_name"] = model_name
        if deploy_to_simulation:
            payload["deploy_to_simulation"] = True
        response = self.session.post(
            f"{self.base_url}/api/run",
            json=payload
        )
        response.raise_for_status()
        return response.json()
    
    def get_test_policies(self) -> dict:
        """获取测试策略"""
        response = self.session.get(f"{self.base_url}/api/test-policies")
        response.raise_for_status()
        return response.json()
    
    def health_check(self) -> bool:
        """检查API健康状态"""
        try:
            response = self.session.get(f"{self.base_url}/api/health", timeout=5)
            return response.status_code == 200
        except:
            return False


# ==================== Gradio应用 ====================

class GradioApp:
    """Gradio应用封装类"""
    
    def __init__(self, api_base_url: str = API_BASE_URL):
        """初始化应用"""
        self.api_client = APIClient(api_base_url)
    
    def process_intent(self, intent: str, use_test_mode: bool, model_name: str = None, deploy_to_simulation: bool = False) -> tuple:
        """
        处理用户输入的自然语言意图。
        
        Args:
            intent: 自然语言意图描述
            use_test_mode: 是否使用测试模式
            model_name: 选择的模型名称
            deploy_to_simulation: 是否部署到仿真网络
            
        Returns:
            (策略输出, 冲突报告, 日志信息)
        """
        try:
            # 检查API连接
            if not self.api_client.health_check():
                error_msg = f"无法连接到后端API ({API_BASE_URL})，请确保API服务已启动"
                return error_msg, error_msg, error_msg
            
            if use_test_mode:
                # 测试模式：获取测试策略
                response = self.api_client.get_test_policies()
                policies_data = response["policies"]
                
                # 检测冲突
                detect_response = self.api_client.detect_conflicts(policies_data)
                conflicts_data = detect_response["conflicts"]
                
                # 格式化输出
                policies_output = self._format_policies(policies_data)
                conflicts_output = self._format_conflicts(conflicts_data)
                log_info = f"测试模式：使用预设的 {len(policies_data)} 个策略\n检测到 {len(conflicts_data)} 个冲突"
                
            else:
                # 正常模式：调用完整工作流
                response = self.api_client.run_workflow(intent, model_name=model_name, deploy_to_simulation=deploy_to_simulation)
                
                # 格式化输出
                policies_output = self._format_policies(response["policies"])
                conflicts_output = self._format_conflicts(response["conflicts"])
                
                # 构建日志信息
                if model_name:
                    model_info = f"\n使用模型: {model_name}"
                else:
                    model_info = "\n使用模型: 默认配置模型"
                
                deployment_info = ""
                if response.get('deployment'):
                    dep = response['deployment']
                    if dep.get('success'):
                        deployment_info = f"\n策略部署: 成功 ({dep.get('deployed_flows', 0)}/{dep.get('total_flows', 0)} 个流表项)"
                    else:
                        deployment_info = f"\n策略部署: 失败 - {dep.get('error', '未知错误')}"
                
                log_info = f"""工作流执行完成
成功: {response['success']}
消息: {response['message']}{model_info}{deployment_info}
生成策略数: {len(response['policies'])}
剩余冲突数: {len(response['conflicts'])}"""
            
            return policies_output, conflicts_output, log_info
        
        except requests.exceptions.ConnectionError as e:
            error_msg = f"连接错误: 无法连接到后端API ({API_BASE_URL})\n请确保API服务已启动: python -m api.main"
            return error_msg, "", error_msg
        except requests.exceptions.Timeout as e:
            error_msg = f"请求超时: API响应时间过长\n请检查网络连接或增加超时时间"
            return error_msg, "", error_msg
        except requests.exceptions.HTTPError as e:
            error_msg = f"API错误: {e.response.status_code}\n{e.response.text}"
            return error_msg, "", error_msg
        except Exception as e:
            error_msg = f"错误: {type(e).__name__}: {str(e)}"
            import traceback
            traceback_str = traceback.format_exc()
            return error_msg, "", f"{error_msg}\n\n{traceback_str}"
    
    def _format_policies(self, policies: List[dict]) -> str:
        """格式化策略列表为Markdown"""
        if not policies:
            return "未生成任何策略"
        
        lines = ["## 策略列表（Policy IR）\n"]
        
        for i, policy in enumerate(policies, 1):
            lines.append(f"### 策略 {i}\n")
            lines.append(f"- **ID**: `{policy.get('policy_id', 'N/A')}`\n")
            
            # 匹配条件
            match = policy.get("match", {})
            match_info = []
            if match.get("src_ip"):
                match_info.append(f"源IP={match['src_ip']}")
            if match.get("dst_ip"):
                match_info.append(f"目标IP={match['dst_ip']}")
            if match.get("src_port"):
                match_info.append(f"源端口={match['src_port']}")
            if match.get("dst_port"):
                match_info.append(f"目标端口={match['dst_port']}")
            if match.get("protocol"):
                match_info.append(f"协议={match['protocol']}")
            if match.get("dscp") is not None:
                match_info.append(f"DSCP={match['dscp']}")
            if match.get("vlan_id") is not None:
                match_info.append(f"VLAN={match['vlan_id']}")
            
            lines.append(f"- **匹配条件**: {', '.join(match_info) if match_info else '无'}\n")
            lines.append(f"- **动作**: `{policy.get('action', 'N/A')}`\n")
            lines.append(f"- **作用域**: `{policy.get('scope', [])}`\n")
            lines.append(f"- **优先级**: `{policy.get('priority', 'N/A')}`\n")
            
            if policy.get("time_window"):
                tw = policy["time_window"]
                lines.append(f"- **时间窗口**: {tw.get('start_time')} 至 {tw.get('end_time')}\n")
            else:
                lines.append(f"- **时间窗口**: 永久生效\n")
            
            if policy.get("resource_constraints"):
                lines.append(f"- **资源约束**: `{policy['resource_constraints']}`\n")
            
            if policy.get("description"):
                lines.append(f"- **描述**: {policy['description']}\n")
            
            lines.append("\n---\n")
        
        return "\n".join(lines)
    
    def _format_conflicts(self, conflicts: List[dict]) -> str:
        """格式化冲突报告为Markdown"""
        if not conflicts:
            return "✅ **未检测到冲突！所有策略可以正常应用。**"
        
        lines = [f"## 冲突报告（共 {len(conflicts)} 个冲突）\n\n"]
        
        for i, conflict in enumerate(conflicts, 1):
            # 严重程度颜色
            severity_emoji = {
                "CRITICAL": "🔴",
                "HIGH": "🟠",
                "MEDIUM": "🟡",
                "LOW": "🟢"
            }.get(conflict.get("severity", "MEDIUM"), "⚪")
            
            lines.append(f"### {severity_emoji} 冲突 {i}\n")
            lines.append(f"- **类型**: `{conflict.get('conflict_type', 'N/A')}`\n")
            lines.append(f"- **严重程度**: {conflict.get('severity', 'N/A')}\n")
            lines.append(f"- **涉及策略**: {', '.join(conflict.get('policy_ids', []))}\n")
            lines.append(f"- **描述**: {conflict.get('description', 'N/A')}\n")
            
            if conflict.get("details"):
                details_str = ", ".join([f"{k}={v}" for k, v in conflict["details"].items()])
                lines.append(f"- **详情**: `{details_str}`\n")
            
            lines.append("\n---\n")
        
        return "\n".join(lines)
    
    def create_interface(self):
        """创建Gradio界面"""
        
        # 定义界面
        with gr.Blocks(title="网络策略冲突检测与自修复系统") as demo:
            gr.Markdown("""
            # 🌐 网络策略冲突检测与自修复系统
            
            基于Agent和LLM的网络策略冲突检测与自动修复系统
            
            ## 功能特性
            - 📝 **自然语言意图翻译**: 将自然语言描述转换为结构化策略（Policy IR）
            - 🔍 **智能冲突检测**: 检测行为、冗余、遮蔽、资源4类策略冲突
            - 🔧 **冲突修复辅助**: 使用RAG知识库、LLM建议和规则兜底生成修复方案
            - 📊 **完整策略展示**: 显示策略的所有6个核心字段
            """)
            
            with gr.Row():
                with gr.Column(scale=1):
                    input_text = gr.Textbox(
                        label="自然语言意图",
                        placeholder="例如：允许租户A的视频流量通过，但限制带宽为10Mbps。同时，拒绝租户B从192.168.2.0/24访问80端口。",
                        lines=5,
                        value="允许租户A的视频流量通过，但限制带宽为10Mbps。\n同时，拒绝租户B从192.168.2.0/24访问80端口。"
                    )
                    
                    use_test_mode = gr.Checkbox(
                        label="使用测试模式",
                        value=False,
                        info="勾选后将使用预设的有冲突的策略进行测试"
                    )
                    
                    model_selector = gr.Dropdown(
                        label="选择模型",
                        choices=[
                            ("默认（使用配置中的模型）", ""),
                            ("DeepSeek-V3", "deepseek-ai/DeepSeek-V3"),
                            ("Qwen2.5-72B", "Qwen/Qwen2.5-72B-Instruct"),
                            ("Qwen2.5-32B", "Qwen/Qwen2.5-32B-Instruct"),
                        ],
                        value="",
                        info="选择要使用的模型（仅显示已验证可用的模型）"
                    )
                    
                    deploy_to_simulation = gr.Checkbox(
                        label="部署到仿真网络",
                        value=False,
                        info="勾选后将策略部署到Mininet仿真网络（需要Ryu控制器运行）"
                    )
                    
                    submit_btn = gr.Button("🚀 执行", variant="primary", size="lg")
                
                with gr.Column(scale=1):
                    gr.Markdown("""
                    ### 📖 使用说明
                    
                    1. **正常模式**：
                       - 在文本框中输入自然语言意图
                       - 系统将自动转换为策略并检测冲突
                       - 如果发现冲突，会自动尝试修复
                    
                    2. **测试模式**：
                       - 勾选"使用测试模式"
                       - 将使用预设的有冲突的策略
                       - 可以快速查看冲突检测效果
                    
                    ### 💡 示例意图
                    - "允许192.168.1.0/24访问HTTP服务，优先级设为200"
                    - "限制视频流量的带宽为50Mbps，但保证延迟低于10ms"
                    - "拒绝所有来自192.168.0.0/16的流量访问数据库端口"
                    """)
            
            with gr.Tabs():
                with gr.Tab("📋 策略输出"):
                    policies_output = gr.Markdown(
                        label="生成的策略（Policy IR）",
                        value="等待执行..."
                    )
                
                with gr.Tab("⚠️ 冲突报告"):
                    conflicts_output = gr.Markdown(
                        label="冲突检测结果",
                        value="等待执行..."
                    )
                
                with gr.Tab("📝 执行日志"):
                    log_output = gr.Textbox(
                        label="系统日志",
                        lines=20,
                        value="等待执行...",
                        interactive=False
                    )
            
            # 绑定事件
            submit_btn.click(
                fn=self.process_intent,
                inputs=[input_text, use_test_mode, model_selector, deploy_to_simulation],
                outputs=[policies_output, conflicts_output, log_output]
            )
            
            # 示例按钮
            gr.Examples(
                examples=[
                    [
                        "允许租户A的视频流量通过，但限制带宽为10Mbps。同时，拒绝租户B从192.168.2.0/24访问80端口。",
                        False,
                        "",
                        False
                    ],
                    [
                        "为192.168.1.0/24的网络流量提供QoS保证，带宽限制为100Mbps，优先级设为500。",
                        False,
                        "",
                        False
                    ],
                    [
                        "",
                        True,  # 测试模式
                        "",
                        False
                    ]
                ],
                inputs=[input_text, use_test_mode, model_selector, deploy_to_simulation]
            )
        
        return demo


def main():
    """主函数：启动Gradio应用"""
    import socket
    def find_free_port(start_port=7860, max_attempts=10):
        """查找可用端口"""
        for i in range(max_attempts):
            port = start_port + i
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                    s.bind(('127.0.0.1', port))
                    return port
            except OSError:
                continue
        return start_port
    
    try:
        # 检查API连接
        api_client = APIClient()
        if not api_client.health_check():
            print("⚠️  警告: 无法连接到后端API")
            print(f"请先启动API服务: python -m api.main")
            print(f"或设置环境变量 API_BASE_URL 指向正确的API地址")
            print()
        
        app = GradioApp()
        demo = app.create_interface()
        
        port = find_free_port(7860)
        print("=" * 60)
        print("正在启动 Gradio 前端...")
        print(f"前端将在 http://localhost:{port} 启动")
        print(f"后端API: {API_BASE_URL}")
        print("=" * 60)
        
        demo.launch(
            server_name="127.0.0.1",
            server_port=port,
            share=False,
            show_error=True,
            inbrowser=True
        )
    except Exception as e:
        import traceback
        print(f"错误: {e}")
        print(traceback.format_exc())


if __name__ == "__main__":
    main()
