"""
思源笔记 API 客户端：文档校验 + 已有内容查询 + 逐行追加 + 重试
"""

import time
import re
import logging
from typing import List, Dict, Set, Optional

import requests

from .config import Config

logger = logging.getLogger(__name__)


class SiYuanError(Exception):
    """思源笔记 API 错误"""


class SiYuanClient:
    """思源笔记本地 API 客户端"""

    def __init__(self, config: Config):
        self.config = config
        self.base_url = config.siyuan_api_url.rstrip("/")

    # ── 底层请求 ────────────────────────────────────────

    def _request(self, endpoint: str, data: Dict) -> Dict:
        """发送 POST 请求到思源 API，带重试"""
        url = f"{self.base_url}{endpoint}"
        last_error: Optional[Exception] = None

        for attempt in range(1, self.config.max_retries + 1):
            try:
                resp = requests.post(
                    url,
                    headers=self.config.siyuan_headers,
                    json=data,
                    timeout=self.config.request_timeout,
                )
                resp.raise_for_status()

                if not resp.text:
                    raise SiYuanError(f"API 返回空响应: {endpoint}")

                result = resp.json()
                if result.get("code") != 0:
                    raise SiYuanError(
                        f"思源 API 错误 [{endpoint}]: {result.get('msg', '未知错误')}"
                    )

                return result

            except requests.ConnectionError as e:
                last_error = e
                if attempt < self.config.max_retries:
                    delay = 2 ** attempt
                    logger.warning(
                        "思源笔记连接失败 (尝试 %d/%d)，%ds 后重试",
                        attempt, self.config.max_retries, delay,
                    )
                    time.sleep(delay)
                else:
                    raise SiYuanError(
                        "无法连接到思源笔记，请确认思源正在运行 "
                        f"({self.base_url})"
                    ) from e

            except (requests.Timeout, SiYuanError) as e:
                last_error = e
                if attempt < self.config.max_retries:
                    delay = 2 ** attempt
                    logger.warning(
                        "思源 API 请求失败 (尝试 %d/%d): %s，%ds 后重试",
                        attempt, self.config.max_retries, e, delay,
                    )
                    time.sleep(delay)
                else:
                    raise

            except requests.RequestException as e:
                raise SiYuanError(f"思源 API 请求异常: {e}") from e

        raise last_error  # type: ignore[misc]

    # ── 健康检查 ────────────────────────────────────────

    def health_check(self) -> bool:
        """检查思源笔记是否运行且 Token 有效"""
        try:
            resp = requests.get(
                f"{self.base_url}/api/system/version",
                headers=self.config.siyuan_headers,
                timeout=5,
            )
            if resp.status_code == 200:
                logger.info("✅ 思源笔记服务运行正常")
                return True
        except Exception:
            pass

        logger.error("❌ 无法连接到思源笔记 (%s)", self.base_url)
        return False

    # ── 文档校验 ────────────────────────────────────────

    def validate_document(self) -> bool:
        """验证目标文档 ID 是否存在且为有效块"""
        try:
            result = self._request(
                "/api/block/getBlockInfo",
                {"id": self.config.siyuan_doc_id},
            )
            data = result.get("data", {})
            root_id = data.get("rootID", "")
            root_title = data.get("rootTitle", "未知标题")

            if root_id:
                logger.info("✅ 文档验证成功: 「%s」", root_title)
                return True
            else:
                logger.error("❌ 文档 ID 无效，未找到对应的文档块")
                return False

        except SiYuanError as e:
            logger.error("❌ 文档 ID 无效: %s", e)
            return False

    # ── 已有内容查询（去重用）────────────────────────────

    def get_existing_repo_ids(self) -> Set[str]:
        """查询文档中已经包含的 GitHub repo ID

        通过读取文档的 Markdown 内容，提取所有 `ID` 列中的值。
        """
        try:
            result = self._request(
                "/api/block/getBlockKramdown",
                {"id": self.config.siyuan_doc_id},
            )
            kramdown = result.get("data", {}).get("kramdown", "")

            # 匹配 Markdown 行内代码中的数字 ID：`12345678`
            ids = set()
            # 表格行的最后一列是 ID，格式为 `数字`
            for match in re.finditer(r"`(\d+)`", kramdown):
                ids.add(match.group(1))

            logger.debug("文档中已有 %d 个 repo ID", len(ids))
            return ids

        except SiYuanError:
            logger.warning("无法读取文档内容进行去重，仅依赖本地缓存")
            return set()

    # ── 整表写入 ────────────────────────────────────────

    def _escape(self, text: str) -> str:
        """转义 Markdown 表格中的特殊字符"""
        return text.replace("|", "\\|").replace("\n", " ")

    def append_table(
        self,
        repos: List[Dict],
        notes: Optional[Dict[str, str]] = None,
        batch_label: str = "",
    ) -> bool:
        """将一批仓库作为一张完整的 Markdown 表格追加到文档

        思源笔记的表格语法要求表头和数据行必须在同一个 markdown 块中，
        才能被正确识别和渲染为表格。

        Args:
            repos: 仓库信息列表
            notes: repo_id → 评价文本 的映射
            batch_label: 批次标签（如 "第 1-50 个"），作为表格前的小标题

        Returns:
            True 表示写入成功
        """
        notes = notes or {}
        lines: List[str] = []

        # 批次标签
        if batch_label:
            lines.append(f"\n**{batch_label}**\n")

        # 表头
        lines.append(
            "| Name | 我的描述 | Description | Language | Topics | Stars | ID |"
        )
        lines.append(
            "|------|----------|-------------|----------|--------|-------|----|"
        )

        # 数据行
        for repo in repos:
            name = self._escape(repo["name"])
            url = repo["url"]
            desc = self._escape(repo["description"])[:100]
            lang = self._escape(repo["language"])
            topics = self._escape(", ".join(repo["topics"][:5]))
            note = self._escape(notes.get(repo["id"], ""))
            stars = repo["stars"]
            rid = repo["id"]

            lines.append(
                f"| [{name}]({url}) | {note} | {desc} | {lang} | "
                f"{topics} | {stars} | `{rid}` |"
            )

        table_md = "\n".join(lines) + "\n"

        try:
            self._request(
                "/api/block/appendBlock",
                {
                    "dataType": "markdown",
                    "data": table_md,
                    "parentID": self.config.siyuan_doc_id,
                },
            )
            logger.debug("已写入表格: %d 行, %d 字节", len(repos), len(table_md))
            return True

        except SiYuanError as e:
            logger.error("表格写入失败: %s", e)
            return False

    def clear_document(self) -> bool:
        """清空文档中的所有子块

        Returns:
            True 表示清空成功
        """
        try:
            resp = requests.post(
                f"{self.base_url}/api/block/getChildBlocks",
                headers=self.config.siyuan_headers,
                json={"id": self.config.siyuan_doc_id},
                timeout=30,
            )
            data = resp.json()
            if data.get("code") != 0:
                logger.error("获取子块失败: %s", data.get("msg"))
                return False

            children = data.get("data", [])
            if not children:
                logger.debug("文档已为空")
                return True

            child_ids = [c["id"] for c in children]
            logger.info("正在清空文档 (%d 个子块)...", len(child_ids))

            fail = 0
            for bid in child_ids:
                r = requests.post(
                    f"{self.base_url}/api/block/deleteBlock",
                    headers=self.config.siyuan_headers,
                    json={"id": bid},
                    timeout=10,
                )
                if r.status_code != 200 or r.json().get("code") != 0:
                    fail += 1

            if fail > 0:
                logger.warning("清空文档: %d 个块删除失败", fail)
            else:
                logger.info("✅ 文档已清空")

            return fail == 0

        except Exception as e:
            logger.error("清空文档失败: %s", e)
            return False
