"""
帮助获取思源笔记文档 ID
"""

import os
import sys
import requests
from dotenv import load_dotenv

# 从项目根目录加载 .env
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
load_dotenv(os.path.join(project_root, '.env'))

SIYUAN_API_URL = os.getenv('SIYUAN_API_URL', 'http://127.0.0.1:6806')
SIYUAN_AUTH_TOKEN = os.getenv('SIYUAN_AUTH_TOKEN')

headers = {
    'Authorization': f'Token {SIYUAN_AUTH_TOKEN}',
    'Content-Type': 'application/json'
}

print("=" * 60)
print("思源笔记文档 ID 获取助手")
print("=" * 60)
print()

# 1. 获取所有笔记本
print("[步骤 1] 获取所有笔记本...")
try:
    response = requests.post(
        f"{SIYUAN_API_URL}/api/notebook/lsNotebooks",
        headers=headers,
        json={},
        timeout=5
    )

    if response.status_code == 200:
        data = response.json()
        if data.get('code') == 0:
            notebooks = data.get('data', {}).get('notebooks', [])
            print(f"找到 {len(notebooks)} 个笔记本:\n")

            for i, nb in enumerate(notebooks, 1):
                print(f"{i}. {nb['name']} (ID: {nb['id']})")

            print()
            print("=" * 60)
            print("如何获取文档 ID:")
            print("=" * 60)
            print()
            print("1. 在思源笔记中打开任意一个笔记本")
            print("2. 创建一个新文档，或打开已有文档")
            print("3. 右键点击文档标题")
            print("4. 选择 '复制块引用' 或 '复制块 ID'")
            print("5. 粘贴到 .env 文件的 SIYUAN_DOC_ID 中")
            print()
            print("示例:")
            print("  SIYUAN_DOC_ID=20250119123456-abcdefg")
            print()
            print("注意: 文档 ID 通常是 20 位数字加 7 位字母数字的组合")
            print()

        else:
            print(f"获取笔记本失败: {data.get('msg')}")
    else:
        print(f"请求失败，状态码: {response.status_code}")

except Exception as e:
    print(f"错误: {e}")
    print("请确保思源笔记正在运行")

print("=" * 60)
