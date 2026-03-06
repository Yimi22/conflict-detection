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
                "metadata": {"type": "rule", "category": "action_conflict"},
            },
            {
                "content": "策略优先级应该唯一，避免执行顺序不确定性",
                "metadata": {"type": "rule", "category": "priority_conflict"},
            },
            {
                "content": "资源约束总和不能超过网络容量",
                "metadata": {"type": "rule", "category": "resource_conflict"},
            },
            {
                "content": "QoS策略需要保证足够的带宽和低延迟",
                "metadata": {"type": "rule", "category": "qos"},
            },
        ]
        
        for rule in rules:
            self.add_document(rule["content"], rule["metadata"])
        
        # 添加示例案例
        cases = [
            {
                "content": "案例：两个策略在相同时间段内对同一流量应用ALLOW和DENY，解决方案是调整优先级或修改作用域",
                "metadata": {"type": "case", "category": "action_conflict"},
            },
            {
                "content": "案例：带宽需求总和超过链路容量，解决方案是降低某些策略的带宽限制或调整优先级",
                "metadata": {"type": "case", "category": "resource_conflict"},
            },
        ]
        
        for case in cases:
            self.add_document(case["content"], case["metadata"])

