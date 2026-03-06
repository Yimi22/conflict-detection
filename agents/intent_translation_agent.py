"""
意图翻译代理：将自然语言意图转换为策略IR。

使用LangChain和LLM将用户描述转换为结构化的Policy对象。
"""
import os
from typing import List, Optional
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.language_models.chat_models import BaseChatModel

from core.policy.models import Policy, Action, MatchPredicate, TimeWindow
from agents.base_agent import BaseAgent


def _init_llm(config: dict) -> BaseChatModel:
    """
    初始化LLM，支持SiliconFlow、DeepSeek、Gemini和OpenAI。
    
    优先级：SiliconFlow > DeepSeek > Gemini > OpenAI
    """
    siliconflow_api_key = os.getenv("SILICONFLOW_API_KEY", "")
    deepseek_api_key = os.getenv("DEEPSEEK_API_KEY", "")
    gemini_api_key = os.getenv("GEMINI_API_KEY", "")
    openai_api_key = os.getenv("OPENAI_API_KEY", "")
    
    # 优先使用SiliconFlow（支持多个模型，OpenAI兼容API）
    if siliconflow_api_key:
        try:
            from langchain_openai import ChatOpenAI
            model_name = config.get("model_name", "deepseek-chat")
            return ChatOpenAI(
                model=model_name,
                temperature=config.get("temperature", 0.1),
                api_key=siliconflow_api_key,
                base_url="https://api.siliconflow.cn/v1",
            )
        except ImportError:
            print("警告: langchain-openai未安装，无法使用SiliconFlow")
    
    # 其次使用DeepSeek（OpenAI兼容API）
    if deepseek_api_key:
        try:
            from langchain_openai import ChatOpenAI
            model_name = config.get("model_name", "deepseek-chat")
            return ChatOpenAI(
                model=model_name,
                temperature=config.get("temperature", 0.1),
                api_key=deepseek_api_key,
                base_url="https://api.deepseek.com",
            )
        except ImportError:
            print("警告: langchain-openai未安装，无法使用DeepSeek")
    
    # 其次使用Gemini
    if gemini_api_key:
        try:
            from langchain_google_genai import ChatGoogleGenerativeAI
            model_name = config.get("model_name", "gemini-pro")
            # Gemini模型名称映射
            if not model_name.startswith("gemini-"):
                model_name = "gemini-pro"
            return ChatGoogleGenerativeAI(
                model=model_name,
                temperature=config.get("temperature", 0.1),
                google_api_key=gemini_api_key,
            )
        except ImportError:
            print("警告: langchain-google-genai未安装，无法使用Gemini")
    
    # 回退到OpenAI
    if openai_api_key:
        try:
            from langchain_openai import ChatOpenAI
            model_name = config.get("model_name", "gpt-4")
            return ChatOpenAI(
                model=model_name,
                temperature=config.get("temperature", 0.1),
                api_key=openai_api_key,
            )
        except ImportError:
            print("警告: langchain-openai未安装，无法使用OpenAI")
    
    # 如果都没有配置，返回None（会触发回退机制）
    return None


class IntentTranslationAgent(BaseAgent):
    """
    意图翻译代理。
    
    将自然语言描述转换为Policy IR对象。
    """
    
    def __init__(self, config: dict = None):
        super().__init__("IntentTranslationAgent", config)
        
        # 初始化LLM（支持Gemini和OpenAI）
        self.llm = _init_llm(self.config)
        
        # 定义提示模板
        self.prompt_template = ChatPromptTemplate.from_messages([
            ("system", """你是一个网络策略专家，擅长将自然语言意图转换为结构化的网络策略。

策略JSON格式要求（严格按照以下格式）：
{{
  "match": {{
    "src_ip": "192.168.1.0/24" (可选，源IP地址段),
    "dst_ip": "10.0.0.1" (可选，目标IP地址),
    "src_port": [1000, 2000] (可选，源端口范围，元组格式),
    "dst_port": [80, 80] (可选，目标端口范围，元组格式),
    "protocol": "TCP" (可选，协议类型: TCP/UDP/ICMP等),
    "dscp": 0 (可选，DSCP值),
    "vlan_id": 100 (可选，VLAN ID)
  }},
  "action": "ALLOW" (必须，动作类型: ALLOW/DENY/QOS/REDIRECT/MIRROR/LOG),
  "scope": ["switch_1", "switch_2"] (必须，作用域列表，字符串数组),
  "priority": 200 (必须，优先级整数，0-1000),
  "resource_constraints": {{"bandwidth_mbps": 10}} (可选，资源约束字典，带宽单位为Mbps，值为数字),
  "description": "策略描述" (可选，字符串)
}}

重要规则：
1. action字段必须是: ALLOW, DENY, QOS, REDIRECT, MIRROR, LOG 之一
2. 如果意图是"允许"或"拒绝"，action应该是ALLOW或DENY，QOS只在需要QoS控制时使用
3. 端口范围使用元组格式 [起始端口, 结束端口]，单端口用[80, 80]
4. resource_constraints中的带宽使用"bandwidth_mbps"键，值为数字（不是字符串）
5. 输出必须是有效的JSON数组格式，即使是单个策略也要用数组"""),
            ("human", """用户意图：{intent}

请严格按照上述JSON格式生成策略对象。只输出JSON，不要包含任何其他文本或markdown标记。如果意图中包含多个策略，请生成包含多个对象的JSON数组。"""),
        ])
    
    def execute(self, intent: str) -> List[Policy]:
        """
        执行意图翻译。
        
        Args:
            intent: 自然语言意图描述
            
        Returns:
            策略对象列表
        """
        # 如果LLM未初始化（没有API密钥），直接使用回退方法
        if self.llm is None:
            print("警告: 未配置API密钥（GEMINI_API_KEY或OPENAI_API_KEY），使用回退解析方法")
            return self._fallback_parse(intent)
        
        try:
            # 构建提示
            prompt = self.prompt_template.format_messages(intent=intent)
            
            # 调用LLM
            response = self.llm.invoke(prompt)
            
            # 解析响应
            # TODO: 实现更健壮的JSON解析
            # 当前使用简单的文本解析，实际应该使用PydanticOutputParser
            response_text = response.content if hasattr(response, 'content') else str(response)
            policies = self._parse_response(response_text, intent)
            
            if policies:
                return policies
            else:
                # 如果解析失败，使用回退方法
                return self._fallback_parse(intent)
        except Exception as e:
            # LLM调用失败，使用回退方法
            print(f"警告: LLM调用失败 ({type(e).__name__}: {e})，使用回退解析方法")
            return self._fallback_parse(intent)
    
    def _parse_response(self, response_text: str, original_intent: str) -> List[Policy]:
        """
        解析LLM响应，生成Policy对象列表。
        
        TODO: 实现更健壮的解析逻辑
        - 使用PydanticOutputParser进行结构化输出
        - 处理LLM可能生成的多种格式
        - 添加错误处理和回退机制
        """
        import json
        import re
        
        # 尝试提取JSON
        json_match = re.search(r'\[.*\]', response_text, re.DOTALL)
        if json_match:
            try:
                json_str = json_match.group(0)
                data_list = json.loads(json_str)
                policies = []
                
                for data in data_list:
                    policy = self._dict_to_policy(data)
                    if policy:
                        policies.append(policy)
                
                return policies
            except json.JSONDecodeError:
                pass
        
        # 回退：基于关键词的简单解析（占位实现）
        # TODO: 实现更智能的解析或使用更可靠的输出格式
        return self._fallback_parse(original_intent)
    
    def _dict_to_policy(self, data: dict) -> Optional[Policy]:
        """将字典转换为Policy对象"""
        try:
            # 解析match
            match_data = data.get("match", {})
            match = MatchPredicate(**match_data)
            
            # 解析action
            action_str = data.get("action", "ALLOW")
            action = Action(action_str.upper())
            
            # 解析scope（处理占位符文本）
            scope_data = data.get("scope", [])
            if isinstance(scope_data, list):
                # 过滤掉占位符文本，使用默认值
                scope = set()
                for item in scope_data:
                    if isinstance(item, str) and item and not any(keyword in item for keyword in ["相关", "列表", "相关交换机"]):
                        scope.add(item)
                if not scope:
                    # 如果所有都是占位符，使用默认值
                    scope = {"switch_1", "switch_2"}
            else:
                scope = {"switch_1", "switch_2"}
            
            # 解析time_window
            time_window = None
            if "time_window" in data and data["time_window"]:
                tw_data = data["time_window"]
                from datetime import datetime
                time_window = TimeWindow(
                    start_time=datetime.fromisoformat(tw_data["start_time"]),
                    end_time=datetime.fromisoformat(tw_data["end_time"]),
                )
            
            # 解析priority
            priority = data.get("priority", 100)
            
            # 解析resource_constraints（处理不同键名和格式）
            resource_constraints = data.get("resource_constraints", {})
            if resource_constraints is None:
                resource_constraints = {}
            elif isinstance(resource_constraints, dict):
                # 标准化资源约束键名
                normalized = {}
                for key, value in resource_constraints.items():
                    # 统一带宽键名
                    if key in ["bandwidth_limit", "bandwidth", "bandwidthMbps"]:
                        normalized["bandwidth_mbps"] = int(value) if isinstance(value, str) and value.replace("Mbps", "").replace("mbps", "").strip().isdigit() else value
                    else:
                        normalized[key] = value
                resource_constraints = normalized
            
            # 创建Policy对象
            return Policy(
                match=match,
                action=action,
                scope=scope,
                time_window=time_window,
                priority=priority,
                resource_constraints=resource_constraints,
                policy_id=data.get("policy_id"),
                description=data.get("description"),
            )
        except Exception as e:
            print(f"解析策略时出错: {e}")
            return None
    
    def _fallback_parse(self, intent: str) -> List[Policy]:
        """
        回退解析方法：当LLM输出无法解析时使用。
        
        基于关键词的简单解析，生成策略。
        注意：这是一个简化的实现，实际应该使用更智能的解析或LLM。
        """
        from core.policy.models import MatchPredicate
        import re
        
        policies = []
        policy_id_counter = 1
        
        # 简单的关键词匹配来生成策略
        intent_lower = intent.lower()
        
        # 解析IP地址（如果有提到租户A/B等，使用默认IP段）
        tenant_a_ip = "192.168.1.0/24"
        tenant_b_ip = "192.168.2.0/24"
        
        # 检查是否提到"允许"和"视频流量"
        if ("允许" in intent_lower or "allow" in intent_lower) and ("视频" in intent_lower or "video" in intent_lower):
            # 提取带宽限制
            bandwidth_match = re.search(r'(\d+)\s*(?:Mbps|mbps|mb|M|m)', intent)
            bandwidth = int(bandwidth_match.group(1)) if bandwidth_match else None
            
            policy = Policy(
                policy_id=f"policy_{policy_id_counter}",
                match=MatchPredicate(
                    dst_port=(8000, 9000),
                    protocol="TCP"
                ),
                action=Action.ALLOW,
                scope={"switch_1", "switch_2"},
                priority=200,
                resource_constraints={"bandwidth_mbps": bandwidth} if bandwidth else {},
                description="允许视频流量" + (f"，限制带宽为{bandwidth}Mbps" if bandwidth else "")
            )
            policies.append(policy)
            policy_id_counter += 1
        
        # 检查是否提到"限制"、"带宽"（独立于允许/拒绝）
        if ("限制" in intent_lower or "limit" in intent_lower) and ("带宽" in intent_lower or "bandwidth" in intent_lower):
            bandwidth_match = re.search(r'(\d+)\s*(?:Mbps|mbps|mb|M|m)', intent)
            bandwidth = int(bandwidth_match.group(1)) if bandwidth_match else 10
            
            # 检查是否已经有类似的策略（避免重复）
            has_similar = any(p.action == Action.QOS and p.resource_constraints.get("bandwidth_mbps") == bandwidth for p in policies)
            if not has_similar:
                policy = Policy(
                    policy_id=f"policy_{policy_id_counter}",
                    match=MatchPredicate(
                        src_ip=tenant_a_ip if "租户A" in intent or "tenant a" in intent_lower else "192.168.0.0/24",
                        protocol="TCP"
                    ),
                    action=Action.QOS,
                    scope={"switch_1"},
                    priority=100,
                    resource_constraints={"bandwidth_mbps": bandwidth},
                    description=f"限制带宽为{bandwidth}Mbps"
                )
                policies.append(policy)
                policy_id_counter += 1
        
        # 检查是否提到"拒绝"
        if "拒绝" in intent_lower or "deny" in intent_lower or "拒绝" in intent:
            # 提取端口号
            port_match = re.search(r'(\d+)\s*(?:端口|port)', intent)
            port = int(port_match.group(1)) if port_match else None
            
            # 如果没有提到端口，但提到视频流量，使用视频端口范围
            if not port and ("视频" in intent_lower or "video" in intent_lower):
                port_range = (8000, 9000)
            elif port:
                port_range = (port, port)
            else:
                port_range = None
            
            policy = Policy(
                policy_id=f"policy_{policy_id_counter}",
                match=MatchPredicate(
                    src_ip=tenant_a_ip if "租户A" in intent or "tenant a" in intent_lower else tenant_b_ip,
                    dst_port=port_range,
                    protocol="TCP"
                ),

                action=Action.DENY,
                scope={"switch_1", "switch_2"},
                priority=300,
                description="拒绝访问" + (f"{port}端口" if port else ("视频流量" if "视频" in intent_lower else "流量"))
            )
            policies.append(policy)
            policy_id_counter += 1
        
        # 如果没有匹配到任何策略，生成一个默认策略
        if not policies:
            policy = Policy(
                policy_id="policy_1",
                match=MatchPredicate(
                    protocol="TCP"
                ),
                action=Action.ALLOW,
                scope={"switch_1"},
                priority=100,
                description=f"基于意图生成的策略: {intent[:50]}..."
            )
            policies.append(policy)
        
        return policies

