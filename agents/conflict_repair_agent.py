"""
冲突修复代理：基于RAG知识库生成修复方案。

输入：冲突报告 + RAG上下文
输出：修改后的策略IR（最小修改原则）
"""
import os
from typing import List, Dict, Any
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.language_models.chat_models import BaseChatModel

from core.policy.models import Policy
from core.detection.engine import ConflictReport
from agents.base_agent import BaseAgent
from rag.knowledge_base import KnowledgeBase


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
                temperature=config.get("temperature", 0.3),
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
                temperature=config.get("temperature", 0.3),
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
                temperature=config.get("temperature", 0.3),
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
                temperature=config.get("temperature", 0.3),
                api_key=openai_api_key,
            )
        except ImportError:
            print("警告: langchain-openai未安装，无法使用OpenAI")
    
    # 如果都没有配置，返回None（会触发回退机制）
    return None


class ConflictRepairAgent(BaseAgent):
    """
    冲突修复代理。
    
    使用RAG知识库检索历史案例和规则，生成最小修改的修复方案。
    """
    
    def __init__(self, knowledge_base: KnowledgeBase, config: dict = None):
        """
        初始化冲突修复代理。
        
        Args:
            knowledge_base: RAG知识库实例
            config: 配置字典
        """
        super().__init__("ConflictRepairAgent", config)
        self.knowledge_base = knowledge_base
        
        # 初始化LLM（支持Gemini和OpenAI）
        self.llm = _init_llm(self.config)
        
        # 定义提示模板
        self.prompt_template = ChatPromptTemplate.from_messages([
            ("system", """你是一个网络策略修复专家。你的任务是根据冲突报告和相似案例，生成策略修复方案。

修复原则：
1. 最小修改：尽可能少地修改原始策略
2. 保持意图：修复后的策略应该保持原始意图
3. 符合规则：修复方案必须符合网络策略规则和最佳实践

请分析冲突报告和相关案例，提出具体的修复建议。
输出应该包括：
- 需要修改的策略ID
- 修改建议（具体字段和值的修改）
- 修改理由"""),
            ("human", """冲突报告：
{conflict_reports}

相关案例和规则：
{rag_context}

当前策略列表：
{policies}

请生成修复方案。"""),
        ])
    
    def execute(
        self,
        policies: List[Policy],
        conflicts: List[ConflictReport]
    ) -> List[Policy]:
        """
        执行冲突修复。
        
        Args:
            policies: 原始策略列表
            conflicts: 冲突报告列表
            
        Returns:
            修复后的策略列表（深拷贝，避免修改原始策略）
        """
        if not conflicts:
            return policies
        
        # 从RAG知识库检索相关信息
        rag_context = self._retrieve_context(conflicts)
        
        # 构建提示
        conflict_reports_text = self._format_conflicts(conflicts)
        policies_text = self._format_policies(policies)
        
        prompt = self.prompt_template.format_messages(
            conflict_reports=conflict_reports_text,
            rag_context=rag_context,
            policies=policies_text,
        )
        
        # 调用LLM生成修复建议
        if self.llm is None:
            # 如果LLM未初始化（没有API密钥），使用基于规则的修复
            print("警告: 未配置API密钥（GEMINI_API_KEY或OPENAI_API_KEY），使用基于规则的修复")
            repair_suggestions = ""
        else:
            try:
                response = self.llm.invoke(prompt)
                repair_suggestions = response.content if hasattr(response, 'content') else str(response)
            except Exception as e:
                # LLM调用失败，使用基于规则的修复
                print(f"警告: LLM调用失败 ({type(e).__name__}: {e})，使用基于规则的修复")
                repair_suggestions = ""
        
        # 解析修复建议并应用
        repaired_policies = self._apply_repairs(policies, repair_suggestions, conflicts)
        
        return repaired_policies
    
    def _retrieve_context(self, conflicts: List[ConflictReport]) -> str:
        """
        从RAG知识库检索相关上下文。
        
        Args:
            conflicts: 冲突报告列表
            
        Returns:
            检索到的上下文文本
        """
        # 构建查询
        query_parts = []
        for conflict in conflicts:
            query_parts.append(f"{conflict.conflict_type.value}: {conflict.description}")
        
        query = " ".join(query_parts)
        
        # 从知识库检索
        results = self.knowledge_base.search(query, top_k=5)
        
        # 格式化结果
        context_parts = []
        for result in results:
            context_parts.append(f"- {result.get('content', '')}")
        
        return "\n".join(context_parts) if context_parts else "未找到相关案例。"
    
    def _format_conflicts(self, conflicts: List[ConflictReport]) -> str:
        """格式化冲突报告为文本"""
        lines = []
        for i, conflict in enumerate(conflicts, 1):
            lines.append(f"{i}. [{conflict.conflict_type.value}] {conflict.description}")
            lines.append(f"   严重程度: {conflict.severity}")
            lines.append(f"   涉及策略: {', '.join(conflict.policy_ids)}")
            if conflict.details:
                lines.append(f"   详情: {conflict.details}")
        return "\n".join(lines)
    
    def _format_policies(self, policies: List[Policy]) -> str:
        """格式化策略列表为文本"""
        lines = []
        for policy in policies:
            lines.append(f"- {policy.policy_id}: {policy.action.value}")
            lines.append(f"  匹配: {policy.match.model_dump()}")
            lines.append(f"  作用域: {policy.scope}")
            lines.append(f"  优先级: {policy.priority}")
            if policy.resource_constraints:
                lines.append(f"  资源约束: {policy.resource_constraints}")
        return "\n".join(lines)
    
    def _apply_repairs(
        self,
        original_policies: List[Policy],
        repair_suggestions: str,
        conflicts: List[ConflictReport]
    ) -> List[Policy]:
        """
        应用修复建议到策略列表。
        
        TODO: 实现更智能的修复建议解析和应用
        - 使用结构化输出（JSON）解析修复建议
        - 实现策略修改的原子操作
        - 添加验证机制确保修复有效
        
        Args:
            original_policies: 原始策略列表
            repair_suggestions: LLM生成的修复建议文本
            conflicts: 冲突报告列表
            
        Returns:
            修复后的策略列表（深拷贝）
        """
        import copy
        import json
        import re
        
        # 深拷贝策略列表
        repaired_policies = copy.deepcopy(original_policies)
        
        # 创建策略ID到策略的映射
        policy_map = {p.policy_id: p for p in repaired_policies if p.policy_id}
        
        # TODO: 解析修复建议
        # 尝试提取JSON格式的修复建议
        json_match = re.search(r'\{.*\}', repair_suggestions, re.DOTALL)
        if json_match:
            try:
                repair_data = json.loads(json_match.group(0))
                # 应用修复
                self._apply_structured_repairs(policy_map, repair_data)
            except json.JSONDecodeError:
                # 回退到基于规则的修复
                self._apply_rule_based_repairs(policy_map, conflicts)
        else:
            # 回退到基于规则的修复
            self._apply_rule_based_repairs(policy_map, conflicts)
        
        return repaired_policies
    
    def _apply_structured_repairs(self, policy_map: Dict[str, Policy], repair_data: dict):
        """应用结构化修复建议"""
        # TODO: 实现结构化修复应用逻辑
        pass
    
    def _apply_rule_based_repairs(
        self,
        policy_map: Dict[str, Policy],
        conflicts: List[ConflictReport]
    ):
        """
        基于规则的修复（回退方法）。
        
        实现简单的修复规则：
        - 优先级冲突：调整优先级
        - 动作冲突：根据优先级决定保留哪个动作
        """
        from core.detection.engine import ConflictType
        
        for conflict in conflicts:
            if conflict.conflict_type == ConflictType.BEHAVIOR_CONFLICT:
                if len(conflict.policy_ids) >= 2:
                    policies_pair = [policy_map[pid] for pid in conflict.policy_ids if pid in policy_map]
                    if len(policies_pair) == 2:
                        p1, p2 = policies_pair
                        if p1.priority < p2.priority:
                            policy_map[conflict.policy_ids[0]].priority += 1
                        elif p2.priority < p1.priority:
                            policy_map[conflict.policy_ids[1]].priority += 1
                        else:
                            policy_map[conflict.policy_ids[0]].priority += 1
            elif conflict.conflict_type == ConflictType.SHADOWING_CONFLICT:
                shadowed = (conflict.details or {}).get("shadowed")
                if shadowed and shadowed in policy_map:
                    policy_map[shadowed].priority += 1
            elif conflict.conflict_type == ConflictType.REDUNDANCY_CONFLICT:
                pass
            elif conflict.conflict_type == ConflictType.RESOURCE_CONFLICT:
                pass

