"""
AI 评价模块：读取仓库信息 → 调用 LLM → 生成中文短评 → 缓存
"""

import json
import logging
from typing import Dict, Optional

import requests

from .config import Config, EVALUATIONS_FILE

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """你是一个技术评测助手。根据给定的 GitHub 仓库信息，用一句中文（30-60字）评价这个项目：

- 它是什么、解决什么问题
- 有什么亮点或特色
- 适合什么人群/场景

要求：
- 只输出一句评价，不要编号、不要换行、不要前缀
- 语气简洁客观，像一条推荐语
- 如果信息不足，就根据已有信息合理推断"""

USER_PROMPT_TEMPLATE = """请评价以下 GitHub 项目：

项目名称：{name}
描述：{description}
语言：{language}
标签：{topics}

README 摘要：
{readme}"""


class Evaluator:
    """AI 评价器：生成中文短评并缓存"""

    def __init__(self, config: Config):
        self.config = config
        self.enabled = bool(config.llm_api_key and config.llm_api_url)
        self._cache: Dict[str, str] = {}
        self._loaded = False

        if not self.enabled:
            logger.info(
                "LLM 未配置 (LLM_API_KEY / LLM_API_URL)，将跳过 AI 评价"
            )

    # ── 缓存管理 ────────────────────────────────────────

    def _load_cache(self):
        """加载评价缓存"""
        if self._loaded:
            return
        self._loaded = True

        if EVALUATIONS_FILE.exists():
            try:
                with open(EVALUATIONS_FILE, "r", encoding="utf-8") as f:
                    self._cache = json.load(f)
                logger.debug("已加载 %d 条评价缓存", len(self._cache))
            except Exception:
                logger.warning("评价缓存文件损坏，将重新生成")
                self._cache = {}
        else:
            self._cache = {}
            logger.debug("评价缓存不存在，将新建")

    def _save_cache(self):
        """持久化评价缓存（原子写入）"""
        tmp = EVALUATIONS_FILE.with_suffix(".tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._cache, f, ensure_ascii=False, indent=2)
            tmp.replace(EVALUATIONS_FILE)
        except Exception as e:
            logger.warning("保存评价缓存失败: %s", e)

    # ── 评价生成 ────────────────────────────────────────

    def evaluate(self, repo: Dict, readme_text: Optional[str] = None) -> str:
        """为一个仓库生成中文评价

        Args:
            repo: 仓库信息 (name, description, language, topics)
            readme_text: README 摘要文本

        Returns:
            中文评价字符串，失败返回空字符串
        """
        if not self.enabled:
            return ""

        repo_id = repo["id"]
        self._load_cache()

        # 命中缓存
        if repo_id in self._cache:
            logger.debug("评价缓存命中: %s", repo["name"])
            return self._cache[repo_id]

        # 构造 prompt
        readme = (readme_text or repo.get("description", ""))[:self.config.readme_max_chars]
        user_prompt = USER_PROMPT_TEMPLATE.format(
            name=repo["name"],
            description=repo.get("description", "无"),
            language=repo.get("language", "Unknown"),
            topics=", ".join(repo.get("topics", [])[:10]),
            readme=readme if readme else "无",
        )

        try:
            resp = requests.post(
                self.config.llm_api_url,
                headers={
                    "Authorization": f"Bearer {self.config.llm_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.config.llm_model,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_prompt},
                    ],
                    "temperature": 0.7,
                    "max_tokens": 120,
                },
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()

            content = data["choices"][0]["message"]["content"].strip()
            # 清理引号和多余空白
            content = content.strip("\"' \n")

            if content:
                self._cache[repo_id] = content
                self._save_cache()
                logger.info("✅ 评价: %s → %s", repo["name"], content)
                return content
            else:
                logger.warning("LLM 返回空内容: %s", repo["name"])
                return ""

        except Exception as e:
            logger.warning("评价生成失败 [%s]: %s", repo["name"], e)
            return ""

    def has(self, repo_id: str) -> bool:
        """检查是否已有该 repo 的评价（含缓存）"""
        if not self.enabled:
            return False
        self._load_cache()
        return repo_id in self._cache
