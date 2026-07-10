"""
本地 OCR 姓名识别模块
- 基于 EasyOCR 实现离线中文姓名识别（ch_sim 中文 + en 英文辅助），无需外部 API
- 从学生名单/座位表/花名册图片中提取所有中文姓名（2-4 个汉字）
- 智能过滤非姓名的干扰词：科目标题（语文/数学）、表头词（姓名/学号/备注）、数字编号等
- 班级信息提取：正则匹配（高三1班 / 高一年级 / 9年2班 等模式）
- 按空间位置排序识别结果（先按行分组再排序），输出姓名列表 + 班级提示
"""

import io
import re
from pathlib import Path

import numpy as np
from PIL import Image

from backend.logger import logger

# 全局单例：避免每次识别都重新加载 OCR 模型（模型加载耗时较大），首次使用时懒初始化
_ocr_instance = None


def _get_ocr():
    """懒初始化并返回 EasyOCR 全局单例实例。
    
    配置：中文简体 + 英文识别，CPU 模式运行（兼容无 GPU 环境），关闭调试输出。
    """
    global _ocr_instance
    if _ocr_instance is None:
        try:
            import easyocr
        except ImportError:
            raise RuntimeError(
                "EasyOCR 未安装，请运行:\n"
                "  pip install easyocr"
            )
        _ocr_instance = easyocr.Reader(
            ["ch_sim", "en"],
            gpu=False,
            verbose=False,
        )
    return _ocr_instance


def recognize_names_from_image_bytes(image_bytes: bytes, filename: str = "image.jpg") -> dict:
    """从图片字节流中识别姓名和班级信息的完整流水线。
    
    流程：
    1. 根据文件名后缀校验图片格式（仅支持 jpg/png/webp/gif/bmp）
    2. 用 PIL 打开图片，若为 RGBA 模式则转换为 RGB
    3. 转为 numpy 数组，传入 EasyOCR 进行文字识别
    4. 从识别结果中提取所有文字行的文本、置信度和 Y 轴中心坐标
    5. 调用 _extract_names 提取姓名列表，调用 _extract_class_hint 提取班级提示
    6. 返回姓名列表 + 班级提示 + 姓名数量
    
    参数:
        image_bytes: 图片文件的字节数据
        filename: 原始文件名，用于判断图片格式
    
    返回:
        dict: {"names": [...], "class_hint": "...", "count": N, "message": "..."}
    """
    suffix = Path(filename).suffix.lower() if filename else ".jpg"
    if suffix not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
        suffix = ".jpg"

    try:
        img = Image.open(io.BytesIO(image_bytes))
    except Exception:
        raise RuntimeError("无法解析图片，请确认文件是有效的图片格式")

    if img.mode == "RGBA":
        img = img.convert("RGB")

    # 转为 numpy 数组供 EasyOCR 使用
    img_array = np.array(img)

    try:
        ocr = _get_ocr()
        # OCR 识别：返回 (边界框, 文本, 置信度) 三元组的列表
        raw_results = ocr.readtext(img_array)
    except Exception as e:
        logger.critical("OCR recognition failed: %s", e, exc_info=True)
        raise RuntimeError(f"OCR 识别失败：{str(e)}")

    # 图片中无文字，直接返回空结果
    if not raw_results:
        return {"names": [], "class_hint": "", "message": "未识别到文字"}

    # 遍历 OCR 原始结果，计算每段文字在图片中的 Y 轴中心坐标（用于后续按行排序）
    all_lines = []
    for box, text, confidence in raw_results:
        # box 是四个角点坐标，取四个点 Y 值的平均值作为文字中心 Y 坐标
        y_center = sum(p[1] for p in box) / 4
        all_lines.append({
            "text": text.strip(),
            "confidence": confidence,
            "y": y_center,
        })

    # 从文字行中提取姓名和班级
    names = _extract_names(all_lines)
    class_hint = _extract_class_hint(all_lines)

    return {"names": names, "class_hint": class_hint, "count": len(names)}


def _extract_names(lines: list[dict]) -> list[dict]:
    """从 OCR 识别的文字行中提取中文姓名。
    
    提取策略：
    1. 按 Y 坐标排序（以 15 像素为一个行组，确保同行文字聚在一起）
    2. 先用正则 ^[一-龥]{2,4}$ 匹配纯中文姓名（2-4 个汉字）
    3. 去重（seen 集合记录已提取的姓名）
    4. 过滤排除词表中的非姓名单词
    5. 对未匹配的行，再用 re.findall 从中提取 2-4 汉字片段（处理姓名与其他文字混排的情况）
    
    参数:
        lines: OCR 识别的文字行列表，每项含 text/y/confidence
    
    返回:
        list[dict]: 姓名结果列表，每项含 name 和 class_hint 字段
    """
    results = []
    seen = set()

    # 先按 Y 坐标分档（每 15 像素一行），再按 Y 坐标排序，确保按行逐行提取姓名
    lines.sort(key=lambda x: (x["y"] // 15, x["y"]))

    # 匹配纯中文姓名：2-4 个汉字
    chinese_name_pattern = re.compile(r"^[\u4e00-\u9fff]{2,4}$")

    for item in lines:
        text = item["text"]
        # 清理数字、标点符号等非汉字干扰字符
        cleaned = re.sub(r"[\d\.\-\s、，,\(\)（）\u2022●·]+", "", text).strip()

        # 优先匹配纯姓名：清洗后刚好是 2-4 个汉字且不在排除词表
        if chinese_name_pattern.match(cleaned):
            if cleaned not in seen and not _is_excluded_word(cleaned):
                seen.add(cleaned)
                results.append({"name": cleaned, "class_hint": ""})
                continue

        # 从混合文本中提取 2-4 汉字的连续片段（如 "张三 学号01" → 提取 "张三"）
        parts = re.findall(r"[\u4e00-\u9fff]{2,4}", text)
        for part in parts:
            if part not in seen and chinese_name_pattern.match(part) and not _is_excluded_word(part):
                seen.add(part)
                results.append({"name": part, "class_hint": ""})

    return results


def _is_excluded_word(text: str) -> bool:
    """判断文本是否为应排除的非姓名单词。
    
    排除词集合包含：
    - 表头词：姓名/学号/班级/编号/备注
    - 科目标题：语文/数学/英语/物理/化学/生物/政治/历史/地理
    - 统计类：总分/平均/排名/名次
    - 其他：座位/安排/考试/学期/年级等
    """
    excluded = {
        "姓名", "名字", "班级", "学号", "序号", "编号", "备注", "成绩", "分数",
        "语文", "数学", "英语", "物理", "化学", "生物", "政治", "历史", "地理",
        "总分", "平均", "排名", "名次", "科目", "学期", "年级", "日期", "时间",
        "座位", "安排", "考试", "统计", "分析",
    }
    return text in excluded


# 班级名称正则模式表：按优先级依次匹配
# 1. "XX班" 模式，如 "高三1班"、"9年2班"
# 2. "XX级/届" 模式，如 "2024级"、"高一年级"
# 3. "高/初X" 模式，如 "高三"、"初三"
# 4. "X年X班" 模式，如 "9年2班"
CLASS_PATTERNS = [
    re.compile(r"([\u4e00-\u9fff]{2,4})(\d+)班"),
    re.compile(r"([\u4e00-\u9fff]+)(级|届)"),
    re.compile(r"(高|初)([一二三])\S*"),
    re.compile(r"(\d+)年\S*班"),
]


def _extract_class_hint(lines: list[dict]) -> str:
    """从所有 OCR 文字行中扫描并提取班级提示信息。
    
    按 CLASS_PATTERNS 中定义的 4 种正则模式依次匹配每条文字，
    返回第一个匹配到的班级描述（如 "高三1班"、"高一年级"）。
    若未匹配到任何班级信息则返回空字符串。
    """
    for item in lines:
        text = item["text"]
        for pat in CLASS_PATTERNS:
            m = pat.search(text)
            if m:
                return m.group(0)
    return ""
