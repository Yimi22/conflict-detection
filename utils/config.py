"""配置加载工具模块"""

import os
from typing import Dict, Any
from pathlib import Path
from dotenv import load_dotenv


def load_config(config_file: str = ".env") -> Dict[str, Any]:
    """
    加载配置文件。
    
    Args:
        config_file: 配置文件路径（.env文件）
        
    Returns:
        配置字典
    """
    # 加载.env文件
    env_path = Path(config_file).resolve()
    if env_path.exists():
        load_dotenv(env_path, override=True)  # override=True 让 .env 覆盖系统/终端里已有的同名变量

    # 从 .env 直接解析 RYU_CONTROLLER_URL（避免 Windows 下 load_dotenv 未正确解析时仍用 localhost）
    _ryu_url_from_file: str | None = None
    if env_path.exists():
        try:
            with open(env_path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#"):
                        continue
                    if "=" in line:
                        key, _, value = line.partition("=")
                        if key.strip() == "RYU_CONTROLLER_URL":
                            _ryu_url_from_file = value.strip().strip("'\"").strip()
                            break
        except Exception:
            pass

    # 构建配置字典
    config = {
        "siliconflow_api_key": os.getenv("SILICONFLOW_API_KEY", ""),
        "deepseek_api_key": os.getenv("DEEPSEEK_API_KEY", ""),
        "openai_api_key": os.getenv("OPENAI_API_KEY", ""),
        "gemini_api_key": os.getenv("GEMINI_API_KEY", ""),
        "log_level": os.getenv("LOG_LEVEL", "INFO"),
        "log_file": os.getenv("LOG_FILE", "logs/app.log"),
        
        # Agent配置
        "agents": {
            "model_name": os.getenv("AGENT_MODEL_NAME", "deepseek-chat"),  # 默认使用DeepSeek
            "temperature": float(os.getenv("AGENT_TEMPERATURE", "0.1")),
        },
        
        # RAG配置
        "rag": {
            "storage_type": os.getenv("RAG_STORAGE_TYPE", "memory"),
            "embedding_model": os.getenv("RAG_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2"),
            "chroma_persist_dir": os.getenv("CHROMA_PERSIST_DIR", "./chroma_db"),
        },
        
        # 网络模拟配置（优先用从 .env 直接读到的 RYU 地址）
        "simulation": {
            "ryu_controller_url": _ryu_url_from_file or os.getenv("RYU_CONTROLLER_URL") or "http://localhost:8080",
            "mininet_enabled": os.getenv("MININET_ENABLED", "false").lower() == "true",
        },
    }
    
    return config

