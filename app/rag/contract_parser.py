# app/rag/contract_parser.py
"""合同文件解析与条款切分

支持格式：.txt / .md / .docx / .pdf
输出：合同全文 + 按“第X条 / 数字编号 / 段落”切分后的条款列表（含条款号、标题、页码）
"""
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

SUPPORTED_EXTENSIONS = {".txt", ".md", ".docx", ".pdf"}

# “第X条”标题（支持 第一条 / 第1条 / 第十二条，后面可跟【标题】）
CLAUSE_HEADING_RE = re.compile(
    r"^\s*(第[一二三四五六七八九十百零〇\d]+条)(?:\s*[、.．:：])?\s*(.*)$"
)
# “1. / 1.1 / 1、” 数字编号标题
NUMBER_HEADING_RE = re.compile(
    r"^\s*(\d{1,2}(?:\.\d{1,2}){0,2})\s*[、.．)）]\s*(.+)$"
)
# 纯页码/页眉页脚行
PAGE_NOISE_RE = re.compile(
    r"^(第\s*\d+\s*页(\s*[,，/]?\s*共\s*\d+\s*页)?|[-—–]?\s*\d{1,3}\s*[-—–]?|\d+\s*/\s*\d+|page\s+\d+(\s+of\s+\d+)?)$",
    re.IGNORECASE,
)
# 条款标题提取：【标题】 / 《标题》
TITLE_BRACKET_RE = re.compile(r"^[【《\[]([^】》\]]{1,30})[】》\]]")
# 无括号时取“标题：”/“标题 ”前 2~20 字（不含标点）
TITLE_PLAIN_RE = re.compile(r"^([^\s：:，。；;、（）()]{2,20})(?:[：:]|\s|$)")

HEADER_CLAUSE_NO = "合同首部"
MAX_CLAUSE_CHARS = 4000


@dataclass
class ParsedClause:
    """切分后的单条条款"""

    clause_no: str
    title: str
    text: str
    page: Optional[int] = None


@dataclass
class ParsedContract:
    """解析后的合同"""

    filename: str
    file_type: str
    text: str
    pages: List[tuple] = field(default_factory=list)
    clauses: List[ParsedClause] = field(default_factory=list)


def _decode_text(content: bytes) -> str:
    """TXT/MD 解码：优先 UTF-8，失败回退 GBK"""
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("utf-8", errors="replace")


def _extract_docx_pages(content: bytes) -> List[tuple]:
    """读取 Word（.docx）：按段落 + 表格顺序拼接"""
    from docx import Document

    doc = Document(io.BytesIO(content))
    lines: List[str] = []
    for para in doc.paragraphs:
        text = (para.text or "").strip()
        if text:
            lines.append(text)
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells if c.text and c.text.strip()]
            if cells:
                lines.append(" | ".join(cells))
    return [(None, "\n".join(lines))]


def _extract_pdf_pages(content: bytes) -> List[tuple]:
    """读取 PDF（.pdf）：按页提取文本"""
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    pages: List[tuple] = []
    for idx, page in enumerate(reader.pages, 1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append((idx, text))
    return pages


def extract_pages(filename: str, content: bytes) -> List[tuple]:
    """按扩展名提取 (页码, 文本) 列表；页码为 None 表示无分页概念"""
    suffix = Path(filename).suffix.lower()
    if suffix in (".txt", ".md"):
        return [(None, _decode_text(content))]
    if suffix == ".docx":
        return _extract_docx_pages(content)
    if suffix == ".pdf":
        return _extract_pdf_pages(content)
    raise ValueError(f"不支持的文件类型：{suffix}（仅支持 {', '.join(sorted(SUPPORTED_EXTENSIONS))}）")


def _extract_title(rest: str) -> str:
    """从条款标题行剩余文本中提取标题"""
    rest = rest.strip()
    if not rest:
        return ""
    match = TITLE_BRACKET_RE.match(rest)
    if match:
        return match.group(1).strip()
    match = TITLE_PLAIN_RE.match(rest)
    if match:
        title = match.group(1).strip()
        # 过滤明显是句子开头的情况（含“的/了/应/须/双方”等常见虚词时保留短标题也可）
        return title[:20]
    return ""


def _normalize_lines(pages: List[tuple]) -> List[tuple]:
    """把页面文本拆成 (页码, 行) 列表，并去掉纯页码噪声行"""
    lines: List[tuple] = []
    for page_no, text in pages:
        norm = (text or "").replace("\r\n", "\n").replace("\r", "\n")
        page_lines = [ln.strip() for ln in norm.split("\n") if ln.strip()]
        # 仅当页面还有其他内容时才过滤页码噪声行
        filtered = [ln for ln in page_lines if not PAGE_NOISE_RE.match(ln)]
        if filtered:
            page_lines = filtered
        for line in page_lines:
            lines.append((page_no, line))
    return lines


def _build_blocks_article(lines: List[tuple]) -> List[dict]:
    """按“第X条”切分条款"""
    blocks: List[dict] = []
    header_lines: List[str] = []
    current: Optional[dict] = None

    for page_no, line in lines:
        match = CLAUSE_HEADING_RE.match(line)
        if match:
            if current is not None:
                blocks.append(current)
            clause_no = match.group(1).strip()
            rest = match.group(2).strip()
            title = _extract_title(rest)
            current = {
                "clause_no": clause_no,
                "title": title,
                "lines": [line],
                "page": page_no,
            }
        elif current is not None:
            current["lines"].append(line)
        else:
            header_lines.append(line)

    if current is not None:
        blocks.append(current)

    # 开头的合同标题、当事人等信息作为“合同首部”
    if header_lines:
        blocks.insert(
            0,
            {
                "clause_no": HEADER_CLAUSE_NO,
                "title": "合同首部信息",
                "lines": header_lines,
                "page": lines[0][0] if lines else None,
            },
        )
    return blocks


def _build_blocks_numbered(lines: List[tuple]) -> List[dict]:
    """按数字编号（1. / 1.1 / 1、）切分条款"""
    blocks: List[dict] = []
    header_lines: List[str] = []
    current: Optional[dict] = None

    for page_no, line in lines:
        match = NUMBER_HEADING_RE.match(line)
        if match:
            if current is not None:
                blocks.append(current)
            number = match.group(1).strip()
            rest = match.group(2).strip()
            current = {
                "clause_no": f"第{number}条",
                "title": _extract_title(rest),
                "lines": [line],
                "page": page_no,
            }
        elif current is not None:
            current["lines"].append(line)
        else:
            header_lines.append(line)

    if current is not None:
        blocks.append(current)

    if header_lines:
        blocks.insert(
            0,
            {
                "clause_no": HEADER_CLAUSE_NO,
                "title": "合同首部信息",
                "lines": header_lines,
                "page": lines[0][0] if lines else None,
            },
        )
    return blocks


def _build_blocks_paragraphs(lines: List[tuple]) -> List[dict]:
    """无条款编号时按行/段落切分"""
    blocks: List[dict] = []
    for idx, (page_no, line) in enumerate(lines, 1):
        blocks.append(
            {
                "clause_no": f"第{idx}段",
                "title": _extract_title(line),
                "lines": [line],
                "page": page_no,
            }
        )
    return blocks


def _finalize_blocks(blocks: List[dict]) -> List[ParsedClause]:
    """把 block 整理为 ParsedClause，并合并过短的碎片条款"""
    clauses: List[ParsedClause] = []
    for block in blocks:
        text = "\n".join(block["lines"]).strip()
        if not text:
            continue
        if len(text) > MAX_CLAUSE_CHARS:
            text = text[:MAX_CLAUSE_CHARS] + "……"
        clause = ParsedClause(
            clause_no=block["clause_no"],
            title=block.get("title", ""),
            text=text,
            page=block.get("page"),
        )
        # 合并过短碎片（保留“合同首部”独立）
        if (
            clauses
            and clause.clause_no != HEADER_CLAUSE_NO
            and len(clause.text) < 8
            and clauses[-1].clause_no != HEADER_CLAUSE_NO
        ):
            clauses[-1].text = (clauses[-1].text + "\n" + clause.text).strip()
            clauses[-1].text = clauses[-1].text[:MAX_CLAUSE_CHARS]
        else:
            clauses.append(clause)
    return clauses


def split_clauses(pages: List[tuple]) -> List[ParsedClause]:
    """按优先级切分条款：第X条 → 数字编号 → 段落"""
    lines = _normalize_lines(pages)
    if not lines:
        return []

    article_count = sum(1 for _, ln in lines if CLAUSE_HEADING_RE.match(ln))
    if article_count >= 1:
        blocks = _build_blocks_article(lines)
    else:
        number_count = sum(1 for _, ln in lines if NUMBER_HEADING_RE.match(ln))
        if number_count >= 2:
            blocks = _build_blocks_numbered(lines)
        else:
            blocks = _build_blocks_paragraphs(lines)

    return _finalize_blocks(blocks)


def parse_contract(filename: str, content: bytes) -> ParsedContract:
    """解析合同文件：返回全文、分页文本与切分后的条款"""
    if not content:
        raise ValueError("文件内容为空")
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"不支持的文件类型：{suffix or '无扩展名'}（仅支持 {', '.join(sorted(SUPPORTED_EXTENSIONS))}）"
        )

    pages = extract_pages(filename, content)
    full_text = "\n".join((text or "").strip() for _, text in pages if (text or "").strip()).strip()
    if not full_text:
        raise ValueError("未能从文件中提取到文本（可能是扫描件 PDF，需要 OCR）")

    clauses = split_clauses(pages)
    if not clauses:
        raise ValueError("未能从合同中切分出有效条款")

    return ParsedContract(
        filename=Path(filename).name,
        file_type=suffix.lstrip("."),
        text=full_text,
        pages=pages,
        clauses=clauses,
    )
