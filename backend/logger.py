"""
结构化日志模块
- 同时输出到控制台（StreamHandler）和文件（RotatingFileHandler）
- 日志文件路径：logs/app.log，每个文件最大 10MB，保留 5 个备份
- 日志格式：时间 - 模块名 - 日志级别 - 消息内容
- 提供全局 logger 对象给其他模块直接导入使用
"""

import logging
import os
from logging.handlers import RotatingFileHandler

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "logs")
os.makedirs(LOG_DIR, exist_ok=True)

LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
LOG_FILE = os.path.join(LOG_DIR, "app.log")

logging.basicConfig(
    level=logging.INFO,
    format=LOG_FORMAT,
    handlers=[
        logging.StreamHandler(),
        RotatingFileHandler(
            LOG_FILE,
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        ),
    ],
)

logger = logging.getLogger("student-system")
