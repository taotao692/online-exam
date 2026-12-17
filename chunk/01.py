# -*- coding: utf-8 -*-
"""
app.py —— 在线考试系统程序入口，包含所有路由和核心业务逻辑
运行方式：python app.py
浏览器访问：http://127.0.0.1:5000

核心业务逻辑说明（本文件重点）：
1. 组卷（手动 / 随机）：见 teacher_manual、teacher_random 两个路由
2. 自动判分：见 grade_record 函数，被提交试卷时调用
3. 倒计时：开始考试时服务器记录开始时间，剩余时间 = 时长 - (当前时间 - 开始时间)
"""
import json
import random
from datetime import datetime
from functools import wraps

from flask import (Flask, render_template, request, redirect, url_for,
                   session, flash, jsonify)
from werkzeug.security import generate_password_hash, check_password_hash

import models
from models import get_db

app = Flask(__name__)
# session 需要密钥，这里使用固定值（生产环境可改为随机值）
app.secret_key = 'online-exam-system-secret-key-2024'

# ==================== 常量定义 ====================
TYPE_LABELS = {
    'single': '单选题',
    'multiple': '多选题',
    'judge': '判断题',
    'fill': '填空题',
    'short': '简答题',
}
DIFF_LABELS = {'easy': '简单', 'medium': '中等', 'hard': '困难'}
ROLE_LABELS = {'student': '学生', 'teacher': '教师', 'admin': '管理员'}


def now_str():