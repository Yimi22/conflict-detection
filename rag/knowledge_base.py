"""
RAG知识库：存储和检索策略规则、历史案例和网络状态。

使用向量存储（FAISS或ChromaDB）实现语义搜索。
"""
import os
from typing import List, Dict, Any, Optional
from pathlib import Path

try:
    import faiss
    import numpy as np
    from sentence_transformers import SentenceTransformer
    FAISS_AVAILABLE = True
except ImportError:
    FAISS_AVAILABLE = False

try:
    import chromadb
    from chromadb.config import Settings
    CHROMA_AVAILABLE = True
except ImportError:
    CHROMA_AVAILABLE = False


class KnowledgeBase:
    """
    RAG知识库。
    
    支持使用FAISS或ChromaDB作为向量存储。
    """
    
    def __init__(self, storage_type: str = "memory", config: dict = None):
        """
        初始化知识库。
        
        Args:
            storage_type: 存储类型，可选 "faiss", "chroma", "memory"
            config: 配置字典
        """
        self.storage_type = storage_type
        self.config = config or {}
        
        # 只在需要向量存储时才加载嵌入模型
        self.embedder = None
        if storage_type in ["faiss", "chroma"]:
            model_name = self.config.get("embedding_model", "sentence-transformers/all-MiniLM-L6-v2")
            if (storage_type == "faiss" and FAISS_AVAILABLE) or (storage_type == "chroma" and CHROMA_AVAILABLE):
                try:
                    self.embedder = SentenceTransformer(model_name)
                except Exception as e:
                    print(f"警告: 无法加载嵌入模型 {model_name}: {e}")
                    print(f"将回退到memory模式")
                    self.embedder = None
                    self.storage_type = "memory"  # 回退到memory模式
        
        # 初始化存储
        if self.storage_type == "faiss" and FAISS_AVAILABLE and self.embedder:
            self._init_faiss()
        elif self.storage_type == "chroma" and CHROMA_AVAILABLE and self.embedder:
            self._init_chroma()
        else:
            self._init_memory()
        
        # 加载初始数据
        self._load_initial_data()
    
    def _init_faiss(self):
        """初始化FAISS向量存储"""
        self.index = None
        self.documents: List[Dict[str, Any]] = []
        self.dimension = 384  # all-MiniLM-L6-v2的维度
    
    def _init_chroma(self):
        """初始化ChromaDB存储"""
        persist_directory = self.config.get("chroma_persist_dir", "./chroma_db")
        self.client = chromadb.Client(Settings(
            chroma_db_impl="duckdb+parquet",
            persist_directory=persist_directory
        ))
        self.collection = self.client.get_or_create_collection(name="policy_knowledge")
    
    def _init_memory(self):
        """初始化内存存储（简单字典）"""
        self.documents: List[Dict[str, Any]] = []
    
    def add_document(self, content: str, metadata: Dict[str, Any] = None):
        """
        添加文档到知识库。
        
        Args:
            content: 文档内容
            metadata: 元数据（如文档类型、ID等）
        """
        doc = {
            "content": content,
            "metadata": metadata or {},
        }
        
        if self.storage_type == "faiss" and FAISS_AVAILABLE and self.embedder:
            self._add_to_faiss(doc)
        elif self.storage_type == "chroma" and CHROMA_AVAILABLE:
            self._add_to_chroma(doc)
        else:
            self.documents.append(doc)
    
    def _add_to_faiss(self, doc: Dict[str, Any]):
        """添加文档到FAISS"""
        embedding = self.embedder.encode([doc["content"]])[0]
        
        if self.index is None:
            self.index = faiss.IndexFlatL2(self.dimension)
            self.index.add(np.array([embedding], dtype=np.float32))
        else:
            self.index.add(np.array([embedding], dtype=np.float32))
        
        self.documents.append(doc)
    
    def _add_to_chroma(self, doc: Dict[str, Any]):
        """添加文档到ChromaDB"""
        doc_id = doc["metadata"].get("id", f"doc_{len(self.collection.get()['ids'])}")
        embedding = None
        if self.embedder:
            embedding = self.embedder.encode([doc["content"]])[0].tolist()
        
        self.collection.add(
            documents=[doc["content"]],
            ids=[doc_id],
            embeddings=[embedding] if embedding else None,
            metadatas=[doc["metadata"]],
        )
    
    def search(self, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
        """
        搜索知识库。
        
        Args:
            query: 查询文本
            top_k: 返回前k个结果
            
        Returns:
            搜索结果列表，每个结果包含content和metadata
        """
        if self.storage_type == "faiss" and FAISS_AVAILABLE and self.embedder:
            return self._search_faiss(query, top_k)
        elif self.storage_type == "chroma" and CHROMA_AVAILABLE:
            return self._search_chroma(query, top_k)
        else:
            return self._search_memory(query, top_k)
    
    def _search_faiss(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        """使用FAISS搜索"""
        if self.index is None or len(self.documents) == 0:
            return []
        
        query_embedding = self.embedder.encode([query])[0]
        distances, indices = self.index.search(
            np.array([query_embedding], dtype=np.float32),
            min(top_k, len(self.documents))
        )
        
        results = []
        for idx, dist in zip(indices[0], distances[0]):
            if idx < len(self.documents):
                result = self.documents[idx].copy()
                result["score"] = float(1.0 / (1.0 + dist))  # 转换为相似度分数
                results.append(result)
        
        return results
    
    def _search_chroma(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        """使用ChromaDB搜索"""
        results = self.collection.query(
            query_texts=[query],
            n_results=top_k,
        )
        
        formatted_results = []
        if results["documents"] and len(results["documents"][0]) > 0:
            for i in range(len(results["documents"][0])):
                formatted_results.append({
                    "content": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i] if results["metadatas"] else {},
                    "score": 1.0 - results["distances"][0][i] if results["distances"] else 0.0,
                })
        
        return formatted_results
    
    def _search_memory(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        """简单内存搜索（基于关键词）"""
        query_lower = query.lower()
        scored_docs = []
        
        for doc in self.documents:
            content_lower = doc["content"].lower()
            # 简单关键词匹配
            score = sum(1 for word in query_lower.split() if word in content_lower)
            if score > 0:
                scored_docs.append((score, doc))
        
        # 按分数排序
        scored_docs.sort(key=lambda x: x[0], reverse=True)
        
        return [doc for _, doc in scored_docs[:top_k]]
    
    def _load_initial_data(self):
        """加载初始知识库数据"""
        # 添加策略规则
        rules = [
            {
                "content": "ALLOW和DENY动作在相同匹配条件和作用域下互斥",
                "metadata": {"id": "rule_action_001", "type": "rule", "category": "action_conflict"},
            },
            {
                "content": "策略优先级应该唯一，避免执行顺序不确定性",
                "metadata": {"id": "rule_priority_001", "type": "rule", "category": "priority_conflict"},
            },
            {
                "content": "资源约束总和不能超过网络容量",
                "metadata": {"id": "rule_resource_001", "type": "rule", "category": "resource_conflict"},
            },
            {
                "content": "QoS策略需要保证足够的带宽和低延迟",
                "metadata": {"id": "rule_qos_001", "type": "rule", "category": "qos"},
            },
            {
                "content": "同一流量如果同时命中DENY和QOS，通常应优先保证安全语义，避免对已拒绝流量继续分配资源",
                "metadata": {"id": "rule_action_002", "type": "rule", "category": "action_conflict"},
            },
            {
                "content": "两条策略的match、scope、time_window完全一致且action相同，属于重复配置，应保留一条并删除其余冗余项",
                "metadata": {"id": "rule_redundancy_001", "type": "rule", "category": "redundancy_conflict"},
            },
            {
                "content": "若更具体的策略被更泛化且更高优先级的同动作策略完全覆盖，则低优先级策略不可达，属于遮蔽冲突",
                "metadata": {"id": "rule_shadowing_001", "type": "rule", "category": "shadowing_conflict"},
            },
            {
                "content": "修复行为冲突时应优先尝试缩小match、缩小scope或增加time_window，而不是直接删除所有冲突策略",
                "metadata": {"id": "rule_repair_001", "type": "rule", "category": "repair_strategy"},
            },
            {
                "content": "修复资源冲突时应优先降低bandwidth_mbps、拆分流量作用域或错开时间窗口，保持关键业务策略优先级更高",
                "metadata": {"id": "rule_repair_002", "type": "rule", "category": "repair_strategy"},
            },
            {
                "content": "当策略仅在不同交换机作用域生效时，不应被判定为直接冲突；scope是否相交是检测前预筛选的重要条件",
                "metadata": {"id": "rule_scope_001", "type": "rule", "category": "scope"},
            },
            {
                "content": "时间窗口不重叠的两条策略通常不构成直接冲突，即使match和scope相同也应在预筛选阶段排除",
                "metadata": {"id": "rule_time_001", "type": "rule", "category": "time_window"},
            },
            {
                "content": "更高优先级的全局ALLOW可能遮蔽局部ALLOW、局部QOS或更细粒度例外规则，设计策略时应避免泛化规则覆盖特例规则",
                "metadata": {"id": "rule_shadowing_002", "type": "rule", "category": "shadowing_conflict"},
            },
            {
                "content": "策略修复应遵循最小修改原则：优先修改priority、scope、match范围和resource_constraints，尽量保留原始业务意图",
                "metadata": {"id": "rule_repair_003", "type": "rule", "category": "repair_strategy"},
            },
        ]
        
        for rule in rules:
            self.add_document(rule["content"], rule["metadata"])
        
        # 添加示例案例
        cases = [
            {
                "content": "案例：两个策略在相同时间段内对同一流量应用ALLOW和DENY，解决方案是调整优先级或修改作用域",
                "metadata": {"id": "case_action_001", "type": "case", "category": "action_conflict"},
            },
            {
                "content": "案例：带宽需求总和超过链路容量，解决方案是降低某些策略的带宽限制或调整优先级",
                "metadata": {"id": "case_resource_001", "type": "case", "category": "resource_conflict"},
            },
            {
                "content": "案例：策略A允许192.168.1.0/24访问TCP 80端口，策略B拒绝同一网段访问TCP 80端口，二者scope同为switch_1且时间重叠。修复方案：保留DENY作为安全基线，并将ALLOW缩小为TCP 443端口或限定到更小源网段",
                "metadata": {"id": "case_action_002", "type": "case", "category": "action_conflict"},
            },
            {
                "content": "案例：策略A为租户A视频业务配置QOS 200Mbps，策略B对同一流量执行DENY。修复方案：优先保留DENY，移除对应QOS策略或将QOS仅应用于未被拒绝的业务流量",
                "metadata": {"id": "case_action_003", "type": "case", "category": "action_conflict"},
            },
            {
                "content": "案例：两条ALLOW策略的match、scope、priority和time_window完全一致，仅description不同。该情况属于冗余冲突。修复方案：合并描述并仅保留一条策略",
                "metadata": {"id": "case_redundancy_001", "type": "case", "category": "redundancy_conflict"},
            },
            {
                "content": "案例：策略A允许10.0.0.0/8访问数据库端口，策略B允许10.0.1.0/24访问同一数据库端口，二者action相同且priority相同，scope和时间窗口也被A完全包含。修复方案：若B不表达额外意图，则删除B；若B代表特例，则应调整priority或增加额外资源约束避免被视为冗余",
                "metadata": {"id": "case_redundancy_002", "type": "case", "category": "redundancy_conflict"},
            },
            {
                "content": "案例：高优先级策略允许所有192.168.0.0/16流量通过switch_1，低优先级策略允许192.168.1.0/24访问web服务。由于高优先级策略已覆盖低优先级命中流量，低优先级策略形成遮蔽冲突。修复方案：提高特例规则优先级或缩小泛化规则范围",
                "metadata": {"id": "case_shadowing_001", "type": "case", "category": "shadowing_conflict"},
            },
            {
                "content": "案例：全局ALLOW策略作用于core_1和agg_1，局部ALLOW策略仅作用于agg_1并携带更细粒度端口范围，但局部策略优先级更低。修复方案：提升局部策略优先级，使特例先匹配；或将全局ALLOW从agg_1作用域中移除",
                "metadata": {"id": "case_shadowing_002", "type": "case", "category": "shadowing_conflict"},
            },
            {
                "content": "案例：switch_1上三条QOS策略分别预留400Mbps、350Mbps和300Mbps，匹配流量在高峰时段可能同时出现，总需求超过1000Mbps阈值。修复方案：降低非关键业务带宽预算，或将部分策略迁移到不同作用域和时段",
                "metadata": {"id": "case_resource_002", "type": "case", "category": "resource_conflict"},
            },
            {
                "content": "案例：视频流策略和备份流策略都部署在access_2，且time_window同为20:00-22:00，bandwidth_mbps分别为600和500。修复方案：将备份流时间窗口延后到22:00后，或将带宽下调到总和不超过链路容量",
                "metadata": {"id": "case_resource_003", "type": "case", "category": "resource_conflict"},
            },
            {
                "content": "案例：一条策略仅作用于switch_1，另一条策略仅作用于switch_2，二者match和action相同。由于scope不相交，不应视为直接冲突。该案例用于说明预筛选应先判断作用域交集",
                "metadata": {"id": "case_prefilter_001", "type": "case", "category": "prefilter"},
            },
            {
                "content": "案例：两条互斥策略的match和scope相同，但一条仅在工作时间08:00-18:00生效，另一条仅在夜间18:00-24:00生效。由于时间窗口不重叠，预筛选阶段应排除该策略对",
                "metadata": {"id": "case_prefilter_002", "type": "case", "category": "prefilter"},
            },
            {
                "content": "案例：修复行为冲突时，直接删除两条冲突策略会丢失业务意图。更合理的方案是保留安全规则，细化业务允许规则的源地址、目标端口或作用域，实现最小修改修复",
                "metadata": {"id": "case_repair_001", "type": "case", "category": "repair_strategy"},
            },
            {
                "content": "案例：在三层Clos拓扑中，汇聚层上的泛化策略覆盖了接入层特定租户策略。修复方案：将租户策略限定在对应access交换机并提高优先级，使其作为特例生效",
                "metadata": {"id": "case_topology_001", "type": "case", "category": "topology_scope"},
            },
        ]
        
        for case in cases:
            self.add_document(case["content"], case["metadata"])

