#!/usr/bin/env python
"""
启动Ryu控制器脚本

使用方法:
    python scripts/start_ryu.py
"""
import subprocess
import sys

def main():
    """启动Ryu控制器"""
    print("=" * 60)
    print("启动Ryu SDN控制器")
    print("=" * 60)
    
    try:
        # simple_switch_13 提供基础学习交换，ofctl_rest 提供 /stats REST API。
        apps = ["ryu.app.simple_switch_13", "ryu.app.ofctl_rest"]
        print("正在启动Ryu控制器...")
        print("控制器地址: http://localhost:8080")
        print("OpenFlow端口: 6633")
        print(f"Ryu应用: {', '.join(apps)}")
        print("=" * 60)
        print()
        
        process = subprocess.Popen(
            ["ryu-manager", *apps],
            stdout=sys.stdout,
            stderr=sys.stderr
        )
        
        print("Ryu控制器已启动（按Ctrl+C停止）")
        
        try:
            process.wait()
        except KeyboardInterrupt:
            print("\n正在停止Ryu控制器...")
            process.terminate()
            process.wait()
            print("Ryu控制器已停止")
            
    except FileNotFoundError:
        print("错误: 未找到ryu-manager命令")
        print("请确保Ryu已安装:")
        print("  pip install ryu")
        sys.exit(1)
    except Exception as e:
        print(f"错误: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
