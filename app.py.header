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
    """返回当前时间的字符串，格式：YYYY-MM-DD HH:MM:SS"""
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


def parse_datetime_local(s):
    """
    把 <input type="datetime-local"> 提交的 '2026-12-14T17:30' 转换成
    数据库存储用的 '2026-12-14 17:30:00'
    """
    if not s:
        return ''
    return s.replace('T', ' ') + ':00'


def to_datetime_local(s):
    """
    把数据库里的 '2026-12-14 17:30:00' 转换成 datetime-local 需要的 '2026-12-14T17:30'
    """
    if not s:
        return ''
    return s.replace(' ', 'T')[:16]


def current_user():
    """从 session 读取当前登录用户，未登录返回 None"""
    uid = session.get('user_id')
    if not uid:
        return None
    db = get_db()
    row = db.execute('SELECT * FROM users WHERE id = ?', (uid,)).fetchone()
    db.close()
    return row


# ==================== 权限装饰器 ====================
def login_required(f):
    """要求已登录，否则跳转到登录页（未登录访问任何页面都会被拦下）"""
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get('user_id'):
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return wrapper


def role_required(*roles):
    """要求登录用户属于指定角色，否则提示无权限（服务器端校验，不只是前端隐藏）"""
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            u = current_user()
            if u is None:
                return redirect(url_for('login'))
            if u['role'] not in roles:
                flash('你没有权限访问该页面', 'danger')
                return redirect(url_for('index'))
            return f(*args, **kwargs)
        return wrapper
    return decorator


@app.context_processor
def inject_globals():
    """向所有模板注入通用变量，方便模板里显示当前用户和中文标签"""
    return {
        'current_user': current_user(),
        'TYPE_LABELS': TYPE_LABELS,
        'DIFF_LABELS': DIFF_LABELS,
        'ROLE_LABELS': ROLE_LABELS,
    }


# ==================== 工具函数 ====================
def parse_options(options_str):
    """把数据库中的选项 JSON 字符串解析成 [{'key':'A','text':'...'}, ...] 列表"""
    if not options_str:
        return []
    try:
        data = json.loads(options_str)
    except (ValueError, TypeError):
        return []
    result = []
    for k in ('A', 'B', 'C', 'D'):
        if k in data:
            result.append({'key': k, 'text': data[k]})
    return result


def normalize_choices(ans):
    """
    规范化多选题答案：把 'B,A'、'A, B' 这类写法统一成排序去重后的 'A,B'，
    这样学生答案和标准答案比较时才不会因为顺序不同而误判。
    """
    if not ans:
        return ''
    parts = [p.strip().upper() for p in str(ans).split(',') if p.strip()]
    return ','.join(sorted(set(parts)))


def grade_record(record_id):
    """
    ============ 自动判分（核心逻辑） ============
    规则：
    - 单选题：所选选项与答案一致得满分，否则 0 分
    - 多选题：所选选项与答案完全一致（顺序无关）得满分，否则 0 分
    - 判断题：与答案一致得分
    - 填空题：去掉答案前后空格后与标准答案完全一致得分
    - 简答题：不自动判分，等教师批改
    客观题立即判分；总分 = 客观题得分 + 简答题得分
    """
    db = get_db()
    record = db.execute('SELECT * FROM exam_records WHERE id=?', (record_id,)).fetchone()
    if record is None:
        db.close()
        return

    eqs = db.execute('''
        SELECT eq.*, q.type, q.answer, q.content, q.analysis, q.options
        FROM exam_questions eq
        JOIN questions q ON eq.question_id = q.id
        WHERE eq.exam_id = ?
        ORDER BY eq.order_no
    ''', (record['exam_id'],)).fetchall()

    objective = 0          # 客观题总分
    has_short = False      # 是否包含简答题

    for eq in eqs:
        ans = db.execute(
            'SELECT * FROM answers WHERE record_id=? AND question_id=?',
            (record_id, eq['question_id'])
        ).fetchone()
        student_answer = ans['answer'] if ans else ''
        qtype = eq['type']
        correct = False
        score = 0

        if qtype == 'single':
            # 单选题：选项与答案一致
            correct = student_answer.strip().upper() == eq['answer'].strip().upper()
        elif qtype == 'multiple':
            # 多选题：完全一致（顺序无关）
            correct = normalize_choices(student_answer) == normalize_choices(eq['answer'])
        elif qtype == 'judge':
            # 判断题：与答案一致
            correct = student_answer.strip() == eq['answer'].strip()
        elif qtype == 'fill':
            # 填空题：去首尾空格后完全一致
            correct = student_answer.strip() == eq['answer'].strip()
        elif qtype == 'short':
            # 简答题：不自动判分，标记为待批改
            has_short = True
            correct = False

        if correct:
            score = eq['score']
            objective += score

        if ans:
            db.execute('UPDATE answers SET is_correct=?, score=? WHERE id=?',
                       (1 if correct else 0, score, ans['id']))

    # 有简答题 -> 待批改；没有 -> 已出分
    status = 'pending' if has_short else 'graded'
    total = objective  # 简答题得分先记为 0，等教师批改后再加上

    db.execute(
        '''UPDATE exam_records
           SET objective_score=?, subjective_score=0, total_score=?, status=?, submit_time=?
           WHERE id=?''',
        (objective, total, status, now_str(), record_id)
    )
    db.commit()
    db.close()


def recompute_record(record_id):
    """
    教师批改完简答题后，重新计算该学生的简答题得分和总分。
    客观题得分不变，简答题得分 = 所有简答题批改得分之和。
    """
    db = get_db()
    record = db.execute('SELECT * FROM exam_records WHERE id=?', (record_id,)).fetchone()
    if record is None:
        db.close()
        return
    short_total = db.execute('''
        SELECT COALESCE(SUM(a.score), 0) AS s
        FROM answers a JOIN questions q ON a.question_id = q.id
        WHERE a.record_id = ? AND q.type = 'short'
    ''', (record_id,)).fetchone()['s']
    total = record['objective_score'] + short_total
    db.execute(
        'UPDATE exam_records SET subjective_score=?, total_score=?, status=? WHERE id=?',
        (short_total, total, 'graded', record_id)
    )
    db.commit()
    db.close()

