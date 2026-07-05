import io
import re
from pathlib import Path

import numpy as np
from PIL import Image

from backend.logger import logger

_ocr_instance = None


def _get_ocr():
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
    suffix = Path(filename).suffix.lower() if filename else ".jpg"
    if suffix not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
        suffix = ".jpg"

    try:
        img = Image.open(io.BytesIO(image_bytes))
    except Exception:
        raise RuntimeError("无法解析图片，请确认文件是有效的图片格式")

    if img.mode == "RGBA":
        img = img.convert("RGB")

    img_array = np.array(img)

    try:
        ocr = _get_ocr()
        raw_results = ocr.readtext(img_array)
    except Exception as e:
        logger.critical("OCR recognition failed: %s", e, exc_info=True)
        raise RuntimeError(f"OCR 识别失败：{str(e)}")

    if not raw_results:
        return {"names": [], "class_hint": "", "message": "未识别到文字"}

    all_lines = []
    for box, text, confidence in raw_results:
        y_center = sum(p[1] for p in box) / 4
        all_lines.append({
            "text": text.strip(),
            "confidence": confidence,
            "y": y_center,
        })

    names = _extract_names(all_lines)
    class_hint = _extract_class_hint(all_lines)

    return {"names": names, "class_hint": class_hint, "count": len(names)}


def _extract_names(lines: list[dict]) -> list[dict]:
    results = []
    seen = set()

    lines.sort(key=lambda x: (x["y"] // 15, x["y"]))

    chinese_name_pattern = re.compile(r"^[\u4e00-\u9fff]{2,4}$")

    for item in lines:
        text = item["text"]
        cleaned = re.sub(r"[\d\.\-\s、，,\(\)（）\u2022●·]+", "", text).strip()

        if chinese_name_pattern.match(cleaned):
            if cleaned not in seen and not _is_excluded_word(cleaned):
                seen.add(cleaned)
                results.append({"name": cleaned, "class_hint": ""})
                continue

        parts = re.findall(r"[\u4e00-\u9fff]{2,4}", text)
        for part in parts:
            if part not in seen and chinese_name_pattern.match(part) and not _is_excluded_word(part):
                seen.add(part)
                results.append({"name": part, "class_hint": ""})

    return results


def _is_excluded_word(text: str) -> bool:
    excluded = {
        "姓名", "名字", "班级", "学号", "序号", "编号", "备注", "成绩", "分数",
        "语文", "数学", "英语", "物理", "化学", "生物", "政治", "历史", "地理",
        "总分", "平均", "排名", "名次", "科目", "学期", "年级", "日期", "时间",
        "座位", "安排", "考试", "统计", "分析",
    }
    return text in excluded


CLASS_PATTERNS = [
    re.compile(r"([\u4e00-\u9fff]{2,4})(\d+)班"),
    re.compile(r"([\u4e00-\u9fff]+)(级|届)"),
    re.compile(r"(高|初)([一二三])\S*"),
    re.compile(r"(\d+)年\S*班"),
]


def _extract_class_hint(lines: list[dict]) -> str:
    for item in lines:
        text = item["text"]
        for pat in CLASS_PATTERNS:
            m = pat.search(text)
            if m:
                return m.group(0)
    return ""
