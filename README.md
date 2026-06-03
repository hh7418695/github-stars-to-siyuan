# GitHub Stars → 思源笔记 同步工具 v2

自动将 GitHub Star 项目同步到思源笔记，支持 **AI 智能评价**。

## 功能特性

- ✅ 自动获取 GitHub 所有 Star 项目（分页 + 速率限制处理）
- ✅ 同步到思源笔记文档（Markdown 表格）
- ✅ 增量更新 + **双重去重**（本地缓存 + 思源内容校验）
- ✅ **AI 评价**：为每个新项目自动生成中文短评（可选，需配置 LLM）
- ✅ 原子写入，崩溃不丢数据
- ✅ 指数退避重试，网络抖动自动恢复
- ✅ CLI 参数：dry-run / force-full / no-eval / verbose

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 配置
cp .env.example .env
# 编辑 .env，填入 GITHUB_TOKEN / SIYUAN_AUTH_TOKEN / SIYUAN_DOC_ID

# 3. 运行
python main.py
```

## CLI 用法

```
python main.py                  # 增量同步（默认）
python main.py --dry-run        # 预览模式，不写入
python main.py --force-full     # 全量重新同步
python main.py --no-eval        # 跳过 AI 评价
python main.py --verbose        # 详细日志
```

## 配置说明

| 变量 | 必填 | 说明 |
|------|------|------|
| `GITHUB_TOKEN` | ✅ | GitHub Personal Access Token（`public_repo` 权限） |
| `SIYUAN_AUTH_TOKEN` | ✅ | 思源笔记 API Token（设置 → 关于 → API token） |
| `SIYUAN_DOC_ID` | ✅ | 目标文档块 ID（右键文档标题 → 复制块 ID） |
| `SIYUAN_API_URL` | ❌ | 思源 API 地址，默认 `http://127.0.0.1:6806` |
| `LLM_API_KEY` | ❌ | LLM API Key（不配则跳过 AI 评价） |
| `LLM_API_URL` | ❌ | LLM API 地址（OpenAI 兼容接口） |
| `LLM_MODEL` | ❌ | 模型名，默认 `gpt-4o-mini` |

## 表格结构

| Name | 我的描述 | Description | Language | Topics | Stars | ID |
|------|----------|-------------|----------|--------|-------|----|
| 项目名🔗 | AI 评价 | 简介 | 语言 | 标签 | ⭐数 | RepoID |

## 辅助脚本

```bash
python scripts/get_doc_id.py      # 查看笔记本列表，辅助获取文档 ID
python scripts/test_siyuan_api.py # 诊断思源 API 连接
python scripts/export_to_csv.py   # 导出 Star 列表为 CSV
```

## 项目结构

```
├── main.py                  # CLI 入口
├── src/
│   ├── config.py            # 配置加载与校验
│   ├── github_client.py     # GitHub API 客户端
│   ├── siyuan_client.py     # 思源 API 客户端
│   ├── evaluator.py         # AI 评价模块
│   └── syncer.py            # 同步编排器
├── scripts/                 # 辅助脚本
├── .env.example
├── requirements.txt
└── synced_repos.json        # 同步状态（自动生成）
```
