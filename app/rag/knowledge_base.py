# app/rag/knowledge_base.py
"""法规 / 合同审查依据库加载（参考 day05 knowledge_base.py 升级版）

支持两种来源：
1. 内置结构化 Markdown（`# 文档名` + 若干 `## 条文标题` + `【分类】...`）
2. 用户追加的普通文件（.txt / .md / .docx / .pdf）：按行/段落/页拆分

每条依据输出 text 与 metadata：
    source / law_name / article / title / category / type=regulation
"""
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List

from app.config import config

CATEGORY_PREFIX = "【分类】"
SUPPORTED_SUFFIXES = {".md", ".txt", ".docx", ".pdf"}


@dataclass
class RegulationEntry:
    """单条法规/审查依据"""

    text: str
    metadata: Dict


class RegulationKnowledgeBase:
    """法规/审查依据库管理类"""

    def __init__(self, kb_dir: str | None = None):
        self.kb_dir = kb_dir or config.REGULATIONS_DIR
        self.entries: List[RegulationEntry] = []

    # ============================================
    # 目录加载
    # ============================================
    def load_from_directory(self) -> int:
        """加载依据库目录下的所有支持文件，返回条目数"""
        self.entries = []
        root = Path(self.kb_dir)
        if not root.exists():
            print(f"⚠️ 依据库目录不存在：{self.kb_dir}")
            return 0

        for filepath in sorted(root.iterdir()):
            if not filepath.is_file():
                continue
            suffix = filepath.suffix.lower()
            if suffix not in SUPPORTED_SUFFIXES:
                continue
            try:
                if suffix in (".md", ".txt"):
                    count = self._load_text_file(filepath)
                elif suffix == ".docx":
                    count = self._load_docx_file(filepath)
                else:
                    count = self._load_pdf_file(filepath)
                print(f"✅ 依据库已加载：{filepath.name}（{count} 条）")
            except Exception as e:
                print(f"❌ 依据库加载失败：{filepath.name} - {e}")

        print(f"📚 依据库共加载 {len(self.entries)} 条依据")
        return len(self.entries)

    def _load_text_file(self, filepath: Path) -> int:
        raw = filepath.read_text(encoding="utf-8-sig", errors="replace")
        doc_title = filepath.stem
        source = filepath.name

        # 先按 markdown 二级标题分块
        blocks: List[tuple] = []
        current_title: str | None = None
        current_lines: List[str] = []
        for line in raw.splitlines():
            stripped = line.strip()
            if stripped.startswith("## "):
                if current_title is not None:
                    blocks.append((current_title, current_lines))
                current_title = stripped[3:].strip()
                current_lines = []
            elif stripped.startswith("# ") and current_title is None:
                doc_title = stripped[2:].strip() or doc_title
            else:
                current_lines.append(line)
        if current_title is not None:
            blocks.append((current_title, current_lines))

        if blocks:
            count = 0
            for article_title, lines in blocks:
                body_lines: List[str] = []
                category = "综合"
                for line in lines:
                    s = line.strip()
                    if not s or s.startswith("#"):
                        continue
                    if s.startswith(CATEGORY_PREFIX):
                        category = s[len(CATEGORY_PREFIX):].strip() or "综合"
                    else:
                        body_lines.append(s)
                if not body_lines:
                    continue
                text = f"{doc_title} {article_title}\n" + "\n".join(body_lines)
                self.entries.append(
                    RegulationEntry(
                        text=text,
                        metadata={
                            "source": source,
                            "law_name": doc_title,
                            "article": article_title,
                            "title": article_title,
                            "category": category,
                            "type": "regulation",
                        },
                    )
                )
                count += 1
            return count

        # 普通文本：去掉标题行，按行拆分
        lines = [
            ln.strip()
            for ln in raw.splitlines()
            if ln.strip() and not ln.strip().startswith("#")
        ]
        for idx, line in enumerate(lines, 1):
            self.entries.append(
                RegulationEntry(
                    text=f"{doc_title}\n{line}",
                    metadata={
                        "source": source,
                        "law_name": doc_title,
                        "article": f"第{idx}条",
                        "title": line[:20],
                        "category": "综合",
                        "type": "regulation",
                    },
                )
            )
        return len(lines)

    def _load_docx_file(self, filepath: Path) -> int:
        from docx import Document

        doc = Document(io.BytesIO(filepath.read_bytes()))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text and p.text.strip()]
        source = filepath.name
        doc_title = filepath.stem
        for idx, para in enumerate(paragraphs, 1):
            self.entries.append(
                RegulationEntry(
                    text=f"{doc_title}\n{para}",
                    metadata={
                        "source": source,
                        "law_name": doc_title,
                        "article": f"第{idx}条",
                        "title": para[:20],
                        "category": "综合",
                        "type": "regulation",
                    },
                )
            )
        return len(paragraphs)

    def _load_pdf_file(self, filepath: Path) -> int:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(filepath.read_bytes()))
        source = filepath.name
        doc_title = filepath.stem
        count = 0
        for idx, page in enumerate(reader.pages, 1):
            text = (page.extract_text() or "").strip()
            if not text:
                continue
            self.entries.append(
                RegulationEntry(
                    text=f"{doc_title}\n{text}",
                    metadata={
                        "source": source,
                        "law_name": doc_title,
                        "article": f"第{idx}页",
                        "title": f"{doc_title} 第{idx}页",
                        "category": "综合",
                        "type": "regulation",
                    },
                )
            )
            count += 1
        return count

    # ============================================
    # 通用方法
    # ============================================
    def get_all(self) -> List[str]:
        return [e.text for e in self.entries]

    def get_metadatas(self) -> List[Dict]:
        return [e.metadata for e in self.entries]

    def size(self) -> int:
        return len(self.entries)
