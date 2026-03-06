"""
启动API服务器

使用方法:
    python start_api.py
"""
import socket
import uvicorn
from api.main import app
from api.config import API_HOST, API_PORT, API_RELOAD


def find_free_port(start_port: int, max_attempts: int = 10) -> int:
    """
    查找可用端口。
    
    Args:
        start_port: 起始端口号
        max_attempts: 最大尝试次数
        
    Returns:
        找到的可用端口号
    """
    for i in range(max_attempts):
        port = start_port + i
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.bind(('0.0.0.0', port))
                return port
        except OSError:
            continue
    return start_port


def check_port_in_use(port: int) -> bool:
    """检查端口是否被占用"""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(('0.0.0.0', port))
            return False
    except OSError:
        return True


if __name__ == "__main__":
    # 检查端口是否被占用，如果被占用则查找可用端口
    actual_port = API_PORT
    if check_port_in_use(API_PORT):
        print(f"⚠️  警告: 端口 {API_PORT} 已被占用，正在查找可用端口...")
        actual_port = find_free_port(API_PORT)
        if actual_port != API_PORT:
            print(f"✅ 找到可用端口: {actual_port}")
        else:
            print(f"⚠️  警告: 无法找到可用端口，将尝试使用端口 {actual_port}")
    
    # 显示给用户的访问地址使用 localhost（浏览器可以访问）
    # 服务器绑定地址使用 API_HOST（0.0.0.0 表示监听所有接口）
    access_host = "localhost" if API_HOST == "0.0.0.0" else API_HOST
    
    print("=" * 60)
    print("启动网络策略冲突检测与自修复系统 API 服务器")
    print("=" * 60)
    print(f"API地址: http://{access_host}:{actual_port}")
    print(f"API文档: http://{access_host}:{actual_port}/docs")
    print(f"健康检查: http://{access_host}:{actual_port}/api/health")
    print("=" * 60)
    print()
    
    uvicorn.run(
        app,
        host=API_HOST,  # 绑定地址：0.0.0.0（监听所有接口）
        port=actual_port,
        reload=API_RELOAD
    )

