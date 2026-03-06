"""
启动前端服务器

使用方法:
    python start_frontend.py
"""
import sys
import os

# 添加frontend目录到路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from frontend.app import main

if __name__ == "__main__":
    main()

