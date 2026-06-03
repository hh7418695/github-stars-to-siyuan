"""
测试思源笔记 API 连接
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

print("=" * 60)
print("思源笔记 API 连接测试")
print("=" * 60)
print(f"API URL: {SIYUAN_API_URL}")
print(f"Token 已配置: {'是' if SIYUAN_AUTH_TOKEN else '否'}")
print()

# 测试 1: 检查思源笔记是否运行
print("[测试 1] 检查思源笔记服务...")
try:
    response = requests.get(f"{SIYUAN_API_URL}/api/system/version", timeout=5)
    print(f"状态码: {response.status_code}")
    print(f"响应内容: {response.text}")
    if response.status_code == 200:
        print("✅ 思源笔记服务正常运行")
    else:
        print("❌ 思源笔记服务响应异常")
except Exception as e:
    print(f"❌ 无法连接到思源笔记: {e}")
    print("请确保思源笔记正在运行")

print()

# 测试 2: 测试 API 认证
print("[测试 2] 测试 API 认证...")
headers = {
    'Authorization': f'Token {SIYUAN_AUTH_TOKEN}',
    'Content-Type': 'application/json'
}

try:
    response = requests.post(
        f"{SIYUAN_API_URL}/api/notebook/lsNotebooks",
        headers=headers,
        json={},
        timeout=5
    )
    print(f"状态码: {response.status_code}")
    print(f"响应内容: {response.text[:200]}")

    if response.status_code == 200:
        data = response.json()
        if data.get('code') == 0:
            print("✅ API 认证成功")
            notebooks = data.get('data', {}).get('notebooks', [])
            print(f"找到 {len(notebooks)} 个笔记本")
        else:
            print(f"❌ API 返回错误: {data.get('msg')}")
    else:
        print("❌ API 认证失败")
except Exception as e:
    print(f"❌ API 请求失败: {e}")

print()

# 测试 3: 查询文档信息
DOC_ID = os.getenv('SIYUAN_DOC_ID')
if DOC_ID:
    print(f"[测试 3] 查询文档信息 (ID: {DOC_ID})...")
    try:
        response = requests.post(
            f"{SIYUAN_API_URL}/api/block/getBlockInfo",
            headers=headers,
            json={'id': DOC_ID},
            timeout=5
        )
        print(f"状态码: {response.status_code}")
        print(f"响应内容: {response.text[:200]}")

        if response.status_code == 200:
            data = response.json()
            if data.get('code') == 0:
                print("✅ 文档 ID 有效")
            else:
                print(f"❌ 文档查询失败: {data.get('msg')}")
        else:
            print("❌ 文档查询请求失败")
    except Exception as e:
        print(f"❌ 文档查询失败: {e}")
else:
    print("[测试 3] 跳过 - 未配置 SIYUAN_DOC_ID")

print()
print("=" * 60)
print("测试完成")
print("=" * 60)
