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

# ==================== 登录 / 注册 / 退出 / 修改密码 ====================
@app.route('/')
def index():
    """首页：根据角色跳转到各自首页"""
    u = current_user()
    if u is None:
        return redirect(url_for('login'))
    if u['role'] == 'student':
        return redirect(url_for('student_exams'))
    if u['role'] == 'teacher':
        return redirect(url_for('teacher_exams'))
    return redirect(url_for('admin_dashboard'))


@app.route('/login', methods=['GET', 'POST'])
def login():
    """登录：校验用户名和密码，错误时给出提示"""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        db = get_db()
        user = db.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        db.close()
        if user is None or not check_password_hash(user['password'], password):
            flash('用户名或密码错误', 'danger')
        else:
            session['user_id'] = user['id']
            session['username'] = user['username']
            session['role'] = user['role']
            flash('欢迎回来，%s！' % user['name'], 'success')
            return redirect(url_for('index'))
    return render_template('login.html')


@app.route('/register', methods=['GET', 'POST'])
def register():
    """学生自助注册：用户名、姓名、密码、班级（教师/管理员不开放注册）"""
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        name = request.form.get('name', '').strip()
        class_name = request.form.get('class_name', '').strip()
        password = request.form.get('password', '')
        password2 = request.form.get('password2', '')
        if not username or not name or not password:
            flash('请填写完整的注册信息', 'danger')
        elif password != password2:
            flash('两次输入的密码不一致', 'danger')
        else:
            db = get_db()
            exists = db.execute('SELECT id FROM users WHERE username=?', (username,)).fetchone()
            if exists:
                db.close()
                flash('该用户名已被注册', 'danger')
            else:
                db.execute(
                    'INSERT INTO users (username, password, name, role, class_name) VALUES (?,?,?,?,?)',
                    (username, generate_password_hash(password), name, 'student', class_name)
                )
                db.commit()
                db.close()
                flash('注册成功，请登录', 'success')
                return redirect(url_for('login'))
    return render_template('register.html')


@app.route('/logout')
def logout():
    """退出登录"""
    session.clear()
    flash('已退出登录', 'success')
    return redirect(url_for('login'))


@app.route('/change_password', methods=['GET', 'POST'])
@login_required
def change_password():
    """修改自己的密码：需要先输入原密码"""
    u = current_user()
    if request.method == 'POST':
        old = request.form.get('old_password', '')
        new = request.form.get('new_password', '')
        new2 = request.form.get('new_password2', '')
        if not check_password_hash(u['password'], old):
            flash('原密码错误', 'danger')
        elif not new or len(new) < 6:
            flash('新密码至少 6 位', 'danger')
        elif new != new2:
            flash('两次输入的新密码不一致', 'danger')
        else:
            db = get_db()
            db.execute('UPDATE users SET password=? WHERE id=?',
                       (generate_password_hash(new), u['id']))
            db.commit()
            db.close()
            flash('密码修改成功', 'success')
            return redirect(url_for('index'))
    return render_template('change_password.html')

# ==================== 学生端 ====================
@app.route('/student/exams')
@role_required('student')
def student_exams():
    """考试列表：分为「进行中」「未开始」「已结束」三类，已完成显示分数"""
    u = current_user()
    db = get_db()
    exams = db.execute(
        'SELECT e.*, s.name AS subject_name FROM exams e '
        'JOIN subjects s ON e.subject_id = s.id '
        'WHERE e.published = 1 ORDER BY e.start_time'
    ).fetchall()

    now = now_str()
    ongoing, upcoming, finished = [], [], []
    for e in exams:
        rec = db.execute(
            'SELECT * FROM exam_records WHERE exam_id=? AND student_id=?',
            (e['id'], u['id'])
        ).fetchone()

        # 已经提交过的考试：放到「已结束」，显示分数
        if rec and rec['status'] != 'ongoing':
            item = dict(e)
            item['record'] = rec
            finished.append(item)
            continue

        # 按时间分类
        if e['start_time'] and now < e['start_time']:
            item = dict(e)
            item['record'] = rec
            upcoming.append(item)
        elif e['end_time'] and now > e['end_time']:
            item = dict(e)
            item['record'] = rec
            finished.append(item)
        else:
            item = dict(e)
            item['record'] = rec
            ongoing.append(item)
    db.close()

    return render_template('student/exam_list.html',
                           ongoing=ongoing, upcoming=upcoming, finished=finished, now=now)


@app.route('/student/exam/<int:exam_id>/start', methods=['POST'])
@role_required('student')
def student_start_exam(exam_id):
    """
    ============ 开始考试（核心逻辑） ============
    学生第一次点击「开始考试」时，服务器记录开始时间。
    - 未到开放时间不能进入
    - 超过结束时间不能进入
    - 已提交过不能再进入
    """
    u = current_user()
    db = get_db()
    exam = db.execute('SELECT * FROM exams WHERE id=?', (exam_id,)).fetchone()
    if exam is None or exam['published'] != 1:
        db.close()
        flash('考试不存在', 'danger')
        return redirect(url_for('student_exams'))

    now = now_str()
    if now < exam['start_time']:
        db.close()
        flash('考试尚未开放，请稍后再试', 'danger')
        return redirect(url_for('student_exams'))
    if now > exam['end_time']:
        db.close()
        flash('考试已结束，无法进入', 'danger')
        return redirect(url_for('student_exams'))

    # 查询是否已有考试记录
    rec = db.execute(
        'SELECT * FROM exam_records WHERE exam_id=? AND student_id=?',
        (exam_id, u['id'])
    ).fetchone()

    if rec:
        # 已提交过：不能再进入
        if rec['status'] != 'ongoing':
            db.close()
            flash('你已经提交过这场考试，不能再次进入', 'danger')
            return redirect(url_for('student_result', record_id=rec['id']))
        # 还在进行中：继续考试
        db.close()
        return redirect(url_for('student_take_exam', record_id=rec['id']))

    # 第一次进入：创建考试记录，记录开始时间
    cur = db.execute(
        'INSERT INTO exam_records (exam_id, student_id, start_time, status) VALUES (?,?,?,?)',
        (exam_id, u['id'], now, 'ongoing')
    )
    record_id = cur.lastrowid
    db.commit()
    db.close()
    return redirect(url_for('student_take_exam', record_id=record_id))


@app.route('/student/exam/take/<int:record_id>')
@role_required('student')
def student_take_exam(record_id):
    """
    答题页面。
    ============ 倒计时（核心逻辑） ============
    剩余时间 = 考试时长 - (当前时间 - 开始时间)，由服务器计算后传给页面。
    中途关闭浏览器后再次进入，继续使用剩余时间，已保存的答案还在。
    """
    u = current_user()
    db = get_db()
    rec = db.execute('SELECT * FROM exam_records WHERE id=? AND student_id=?',
                     (record_id, u['id'])).fetchone()
    if rec is None:
        db.close()
        flash('考试记录不存在', 'danger')
        return redirect(url_for('student_exams'))

    # 已经提交的不能再进入答题页
    if rec['status'] != 'ongoing':
        db.close()
        return redirect(url_for('student_result', record_id=record_id))

    exam = db.execute(
        'SELECT e.*, s.name AS subject_name FROM exams e '
        'JOIN subjects s ON e.subject_id = s.id WHERE e.id=?',
        (rec['exam_id'],)
    ).fetchone()

    # 服务器计算剩余秒数
    start = datetime.strptime(rec['start_time'], '%Y-%m-%d %H:%M:%S')
    elapsed = (datetime.now() - start).total_seconds()
    remaining = int(exam['duration'] * 60 - elapsed)
    if remaining < 0:
        remaining = 0

    # 取出试卷所有题目
    eqs = db.execute('''
        SELECT eq.*, q.* FROM exam_questions eq
        JOIN questions q ON eq.question_id = q.id
        WHERE eq.exam_id = ? ORDER BY eq.order_no
    ''', (exam['id'],)).fetchall()

    # 已保存的答案，用字典 {question_id: answer} 方便模板回填
    saved = {}
    for row in db.execute('SELECT * FROM answers WHERE record_id=?', (record_id,)).fetchall():
        saved[row['question_id']] = row['answer']

    # 为每道题准备好已解析的选项列表
    questions = []
    for eq in eqs:
        q = dict(eq)
        # 注意：SELECT eq.*, q.* 两表都有 id 列，dict 取到的是 exam_questions.id，
        # 这里统一改回题目 ID（question_id），保证与 answers.question_id 一致
        q['id'] = q['question_id']
        q['options_list'] = parse_options(q['options'])
        q['saved_answer'] = saved.get(q['question_id'], '')
        questions.append(q)

    db.close()
    return render_template('student/take_exam.html',
                           record=rec, exam=exam, questions=questions,
                           remaining_seconds=remaining)


@app.route('/student/exam/save/<int:record_id>', methods=['POST'])
@role_required('student')
def student_save_answer(record_id):
    """
    每答完一题立即保存到数据库（AJAX 调用）。
    中途关闭浏览器，答案也不会丢失。
    """
    u = current_user()
    db = get_db()
    rec = db.execute('SELECT * FROM exam_records WHERE id=? AND student_id=?',
                     (record_id, u['id'])).fetchone()
    if rec is None or rec['status'] != 'ongoing':
        db.close()
        return jsonify({'ok': False, 'msg': '考试已结束或记录不存在'})

    data = request.get_json(silent=True) or request.form
    question_id = data.get('question_id')
    answer = data.get('answer', '')

    # 校验该题确实属于这场考试
    eq = db.execute('SELECT id FROM exam_questions WHERE exam_id=? AND question_id=?',
                    (rec['exam_id'], question_id)).fetchone()
    if eq is None:
        db.close()
        return jsonify({'ok': False, 'msg': '题目不存在'})

    # 有记录就更新，没有就新增（保存答案）
    existing = db.execute(
        'SELECT id FROM answers WHERE record_id=? AND question_id=?',
        (record_id, question_id)
    ).fetchone()
    if existing:
        db.execute('UPDATE answers SET answer=? WHERE id=?', (answer, existing['id']))
    else:
        db.execute('INSERT INTO answers (record_id, question_id, answer) VALUES (?,?,?)',
                   (record_id, question_id, answer))
    db.commit()
    db.close()
    return jsonify({'ok': True})


@app.route('/student/exam/submit/<int:record_id>', methods=['POST'])
@role_required('student')
def student_submit_exam(record_id):
    """
    提交试卷。提交方式：手动（manual）或倒计时归零自动（auto）。
    提交后调用自动判分函数，客观题立即出分。
    """
    u = current_user()
    db = get_db()
    rec = db.execute('SELECT * FROM exam_records WHERE id=? AND student_id=?',
                     (record_id, u['id'])).fetchone()
    if rec is None:
        db.close()
        return jsonify({'ok': False, 'msg': '记录不存在'})
    if rec['status'] != 'ongoing':
        db.close()
        return jsonify({'ok': False, 'msg': '已提交过'})

    data = request.get_json(silent=True) or request.form
    submit_type = data.get('submit_type', 'manual')
    if submit_type not in ('manual', 'auto'):
        submit_type = 'manual'

    # 记录提交方式
    db.execute('UPDATE exam_records SET submit_type=? WHERE id=?', (submit_type, record_id))
    db.commit()
    db.close()

    # 自动判分（客观题立即判分）
    grade_record(record_id)
    return jsonify({'ok': True, 'redirect': url_for('student_result', record_id=record_id)})


@app.route('/student/exam/result/<int:record_id>')
@role_required('student')
def student_result(record_id):
    """成绩详情页：查看每道题的答案、正确答案、解析和得分"""
    u = current_user()
    db = get_db()
    rec = db.execute('SELECT * FROM exam_records WHERE id=? AND student_id=?',
                     (record_id, u['id'])).fetchone()
    if rec is None or rec['status'] == 'ongoing':
        db.close()
        flash('该考试尚未提交或记录不存在', 'danger')
        return redirect(url_for('student_exams'))

    exam = db.execute('SELECT * FROM exams WHERE id=?', (rec['exam_id'],)).fetchone()
    eqs = db.execute('''
        SELECT eq.*, q.* FROM exam_questions eq
        JOIN questions q ON eq.question_id = q.id
        WHERE eq.exam_id = ? ORDER BY eq.order_no
    ''', (exam['id'],)).fetchall()

    questions = []
    for eq in eqs:
        q = dict(eq)
        # 统一使用题目 ID（见 student_take_exam 中的说明）
        q['id'] = q['question_id']
        q['options_list'] = parse_options(q['options'])
        ans = db.execute('SELECT * FROM answers WHERE record_id=? AND question_id=?',
                         (record_id, q['question_id'])).fetchone()
        q['student_answer'] = ans['answer'] if ans else ''
        q['student_score'] = ans['score'] if ans else 0
        q['is_correct'] = ans['is_correct'] if ans else 0
        q['comment'] = ans['comment'] if ans else ''
        questions.append(q)
    db.close()

    return render_template('student/result.html', record=rec, exam=exam, questions=questions)


@app.route('/student/history')
@role_required('student')
def student_history():
    """历史成绩：列出参加过的所有考试和分数"""
    u = current_user()
    db = get_db()
    records = db.execute('''
        SELECT r.*, e.name AS exam_name, s.name AS subject_name, e.total_score AS full_score
        FROM exam_records r
        JOIN exams e ON r.exam_id = e.id
        JOIN subjects s ON e.subject_id = s.id
        WHERE r.student_id = ? AND r.status != 'ongoing'
        ORDER BY r.submit_time DESC
    ''', (u['id'],)).fetchall()
    db.close()
    return render_template('student/history.html', records=records)

# ==================== 教师端：题库管理 ====================
@app.route('/teacher/questions')
@role_required('teacher')
def teacher_questions():
    """题库管理：按科目查看题目，支持按题型筛选、按关键字搜索（只显示自己创建的题目）"""
    u = current_user()
    subject_id = request.args.get('subject_id', '')
    type_filter = request.args.get('type', '')
    keyword = request.args.get('keyword', '').strip()

    sql = ('SELECT q.*, s.name AS subject_name FROM questions q '
           'JOIN subjects s ON q.subject_id = s.id WHERE q.creator_id = ?')
    params = [u['id']]
    if subject_id:
        sql += ' AND q.subject_id = ?'
        params.append(subject_id)
    if type_filter:
        sql += ' AND q.type = ?'
        params.append(type_filter)
    if keyword:
        sql += ' AND (q.content LIKE ? OR q.answer LIKE ? OR q.analysis LIKE ?)'
        like = '%' + keyword + '%'
        params += [like, like, like]
    sql += ' ORDER BY q.id DESC'

    db = get_db()
    questions = db.execute(sql, params).fetchall()
    subjects = db.execute('SELECT * FROM subjects ORDER BY id').fetchall()
    db.close()

    # 把选项解析好，方便在列表里展示
    qlist = []
    for q in questions:
        item = dict(q)
        item['options_list'] = parse_options(q['options'])
        qlist.append(item)

    return render_template('teacher/questions.html', questions=qlist, subjects=subjects,
                           cur_subject=subject_id, cur_type=type_filter, keyword=keyword)


@app.route('/teacher/question/new', methods=['GET', 'POST'])
@role_required('teacher')
def teacher_question_new():
    """添加题目"""
    return _save_question(None)


@app.route('/teacher/question/<int:qid>/edit', methods=['GET', 'POST'])
@role_required('teacher')
def teacher_question_edit(qid):
    """修改题目（只能修改自己创建的题目）"""
    u = current_user()
    db = get_db()
    q = db.execute('SELECT * FROM questions WHERE id=? AND creator_id=?',
                   (qid, u['id'])).fetchone()
    db.close()
    if q is None:
        flash('题目不存在或无权修改', 'danger')
        return redirect(url_for('teacher_questions'))
    return _save_question(q)


def _save_question(q):
    """添加/编辑题目的共用处理逻辑"""
    db = get_db()
    subjects = db.execute('SELECT * FROM subjects ORDER BY id').fetchall()

    if request.method == 'GET':
        db.close()
        options_map = {}
        if q is not None:
            for item in parse_options(q['options']):
                options_map[item['key']] = item['text']
        return render_template('teacher/question_form.html',
                               q=q, subjects=subjects, options_map=options_map)

    # ---- POST 处理表单提交 ----
    subject_id = request.form.get('subject_id', '')
    qtype = request.form.get('type', 'single')
    content = request.form.get('content', '').strip()
    difficulty = request.form.get('difficulty', 'medium')
    analysis = request.form.get('analysis', '').strip()
    opt_a = request.form.get('option_a', '').strip()
    opt_b = request.form.get('option_b', '').strip()
    opt_c = request.form.get('option_c', '').strip()
    opt_d = request.form.get('option_d', '').strip()

    # 根据题型取答案
    if qtype in ('single', 'multiple'):
        if qtype == 'single':
            answer = request.form.get('answer_single', '')
        else:
            answer = normalize_choices(request.form.get('answer_multiple', ''))
        options = json.dumps({'A': opt_a, 'B': opt_b, 'C': opt_c, 'D': opt_d},
                             ensure_ascii=False)
    elif qtype == 'judge':
        answer = request.form.get('answer_judge', '')
        options = ''
    elif qtype == 'fill':
        answer = request.form.get('answer_fill', '').strip()
        options = ''
    else:  # short
        answer = request.form.get('answer_short', '').strip()
        options = ''

    # 基本校验
    if not subject_id or not content or not answer:
        db.close()
        flash('请填写完整的题目信息（科目、题干、答案）', 'danger')
        return render_template('teacher/question_form.html',
                               q=q, subjects=subjects, options_map={})

    u = current_user()
    if q is None:  # 新增
        db.execute(
            'INSERT INTO questions (subject_id, type, content, options, answer, analysis, difficulty, creator_id) '
            'VALUES (?,?,?,?,?,?,?,?)',
            (subject_id, qtype, content, options, answer, analysis, difficulty, u['id'])
        )
        msg = '题目添加成功'
    else:  # 修改
        db.execute(
            'UPDATE questions SET subject_id=?, type=?, content=?, options=?, answer=?, '
            'analysis=?, difficulty=? WHERE id=? AND creator_id=?',
            (subject_id, qtype, content, options, answer, analysis, difficulty, q['id'], u['id'])
        )
        msg = '题目修改成功'

    db.commit()
    db.close()
    flash(msg, 'success')
    return redirect(url_for('teacher_questions'))


@app.route('/teacher/question/<int:qid>/delete', methods=['POST'])
@role_required('teacher')
def teacher_question_delete(qid):
    """删除题目（只能删除自己创建的题目）"""
    u = current_user()
    db = get_db()
    # 如果题目已经被某场考试使用，不允许直接删除，避免破坏试卷
    used = db.execute('SELECT id FROM exam_questions WHERE question_id=?', (qid,)).fetchone()
    if used:
        db.close()
        flash('该题目已被试卷使用，无法删除', 'danger')
        return redirect(url_for('teacher_questions'))
    db.execute('DELETE FROM questions WHERE id=? AND creator_id=?', (qid, u['id']))
    db.commit()
    db.close()
    flash('题目已删除', 'success')
    return redirect(url_for('teacher_questions'))


# ==================== 教师端：组卷（手动 / 随机） ====================
@app.route('/teacher/exam/manual', methods=['GET', 'POST'])
@role_required('teacher')
def teacher_manual():
    """
    ============ 手动组卷（核心逻辑） ============
    教师从题库中勾选题目，给每道题设置分值，系统自动计算总分。
    """
    u = current_user()
    db = get_db()
    subjects = db.execute('SELECT * FROM subjects ORDER BY id').fetchall()

    if request.method == 'GET':
        subject_id = request.args.get('subject_id', '')
        questions = []
        if subject_id:
            questions = db.execute(
                'SELECT * FROM questions WHERE subject_id=? AND creator_id=? ORDER BY type, id',
                (subject_id, u['id'])
            ).fetchall()
        db.close()
        qlist = [dict(q) for q in questions]
        return render_template('teacher/manual.html', subjects=subjects,
                               questions=qlist, cur_subject=subject_id)

    # ---- POST 创建试卷 ----
    subject_id = request.form.get('subject_id', '')
    selected = request.form.getlist('qid')  # 勾选的题目 ID 列表
    name = request.form.get('name', '').strip()

    if not subject_id or not selected:
        db.close()
        flash('请先选择科目并勾选至少一道题目', 'danger')
        return redirect(url_for('teacher_manual'))

    # 收集每道题的分值，并计算总分
    order = 1
    total = 0
    items = []
    for qid in selected:
        score_str = request.form.get('score_' + qid, '0')
        try:
            score = int(score_str)
        except ValueError:
            score = 0
        if score <= 0:
            db.close()
            flash('每道题的分值必须大于 0', 'danger')
            return redirect(url_for('teacher_manual'))
        items.append((int(qid), score))
        total += score

    if not name:
        subj_name = db.execute('SELECT name FROM subjects WHERE id=?', (subject_id,)).fetchone()['name']
        name = subj_name + '试卷'

    # 创建考试（未发布状态），并把题目写入试卷
    cur = db.execute(
        'INSERT INTO exams (name, subject_id, total_score, published, creator_id) VALUES (?,?,?,0,?)',
        (name, subject_id, total, u['id'])
    )
    exam_id = cur.lastrowid
    for qid, score in items:
        db.execute('INSERT INTO exam_questions (exam_id, question_id, order_no, score) VALUES (?,?,?,?)',
                   (exam_id, qid, order, score))
        order += 1
    db.commit()
    db.close()
    flash('试卷创建成功，总分 %d 分，请继续设置考试信息并发布' % total, 'success')
    return redirect(url_for('teacher_publish', exam_id=exam_id))


@app.route('/teacher/exam/random', methods=['GET', 'POST'])
@role_required('teacher')
def teacher_random():
    """
    ============ 随机组卷（核心逻辑） ============
    教师选择科目，设置每种题型的数量和每题分值，
    系统从题库中随机抽取不重复的题；题目数量不够时给出提示。
    """
    u = current_user()
    db = get_db()
    subjects = db.execute('SELECT * FROM subjects ORDER BY id').fetchall()

    if request.method == 'GET':
        db.close()
        return render_template('teacher/random.html', subjects=subjects)

    # ---- POST 随机抽题 ----
    subject_id = request.form.get('subject_id', '')
    name = request.form.get('name', '').strip()

    if not subject_id:
        db.close()
        flash('请选择科目', 'danger')
        return redirect(url_for('teacher_random'))

    # 五种题型的数量和每题分值
    plan = []
    for t in ('single', 'multiple', 'judge', 'fill', 'short'):
        count_str = request.form.get('count_' + t, '0')
        score_str = request.form.get('score_' + t, '0')
        try:
            count = int(count_str)
            score = int(score_str)
        except ValueError:
            count, score = 0, 0
        if count > 0:
            plan.append((t, count, score))

    if not plan:
        db.close()
        flash('请至少设置一种题型的数量', 'danger')
        return redirect(url_for('teacher_random'))

    # 逐个题型随机抽题，数量不够立即提示
    chosen = []  # (question_id, score)
    for t, count, score in plan:
        if score <= 0:
            db.close()
            flash('%s 的每题分值必须大于 0' % TYPE_LABELS[t], 'danger')
            return redirect(url_for('teacher_random'))
        pool = db.execute(
            'SELECT id FROM questions WHERE subject_id=? AND type=? AND creator_id=? ORDER BY RANDOM() LIMIT ?',
            (subject_id, t, u['id'], count)
        ).fetchall()
        if len(pool) < count:
            db.close()
            flash('%s 题库中只有 %d 道题，不够抽取 %d 道' % (TYPE_LABELS[t], len(pool), count), 'danger')
            return redirect(url_for('teacher_random'))
        for row in pool:
            chosen.append((row['id'], score))

    if not name:
        subj_name = db.execute('SELECT name FROM subjects WHERE id=?', (subject_id,)).fetchone()['name']
        name = subj_name + '随机试卷'

    total = sum(s for _, s in chosen)
    cur = db.execute(
        'INSERT INTO exams (name, subject_id, total_score, published, creator_id) VALUES (?,?,?,0,?)',
        (name, subject_id, total, u['id'])
    )
    exam_id = cur.lastrowid
    order = 1
    for qid, score in chosen:
        db.execute('INSERT INTO exam_questions (exam_id, question_id, order_no, score) VALUES (?,?,?,?)',
                   (exam_id, qid, order, score))
        order += 1
    db.commit()
    db.close()
    flash('随机组卷成功，共 %d 题，总分 %d 分，请继续发布考试' % (len(chosen), total), 'success')
    return redirect(url_for('teacher_publish', exam_id=exam_id))


# ==================== 教师端：发布考试 / 考试列表 ====================
@app.route('/teacher/exams')
@role_required('teacher')
def teacher_exams():
    """教师查看自己发布的所有考试及其状态"""
    u = current_user()
    db = get_db()
    exams = db.execute('''
        SELECT e.*, s.name AS subject_name,
               (SELECT COUNT(*) FROM exam_questions eq WHERE eq.exam_id = e.id) AS q_count
        FROM exams e JOIN subjects s ON e.subject_id = s.id
        WHERE e.creator_id = ? ORDER BY e.id DESC
    ''', (u['id'],)).fetchall()
    db.close()
    return render_template('teacher/exams.html', exams=exams, now=now_str())


@app.route('/teacher/exam/<int:exam_id>/publish', methods=['GET', 'POST'])
@role_required('teacher')
def teacher_publish(exam_id):
    """
    发布考试：设置考试名称、科目、开放开始/结束时间、考试时长（分钟）。
    只有自己的考试可以发布。
    """
    u = current_user()
    db = get_db()
    exam = db.execute('SELECT * FROM exams WHERE id=? AND creator_id=?',
                      (exam_id, u['id'])).fetchone()
    if exam is None:
        db.close()
        flash('考试不存在或无权操作', 'danger')
        return redirect(url_for('teacher_exams'))
    subjects = db.execute('SELECT * FROM subjects ORDER BY id').fetchall()
    q_count = db.execute('SELECT COUNT(*) AS c FROM exam_questions WHERE exam_id=?',
                         (exam_id,)).fetchone()['c']

    # 渲染发布页的共用函数（把数据库时间转成 datetime-local 需要的格式）
    def _render_publish():
        return render_template('teacher/publish.html', exam=exam, subjects=subjects,
                               q_count=q_count,
                               start_local=to_datetime_local(exam['start_time']),
                               end_local=to_datetime_local(exam['end_time']))

    if request.method == 'POST':
        name = request.form.get('name', '').strip()
        subject_id = request.form.get('subject_id', '')
        start_time = parse_datetime_local(request.form.get('start_time', ''))
        end_time = parse_datetime_local(request.form.get('end_time', ''))
        try:
            duration = int(request.form.get('duration', '60'))
        except ValueError:
            duration = 60

        if not name or not subject_id or not start_time or not end_time:
            db.close()
            flash('请填写完整的考试信息', 'danger')
            return _render_publish()
        if start_time >= end_time:
            db.close()
            flash('结束时间必须晚于开始时间', 'danger')
            return _render_publish()
        if duration <= 0:
            db.close()
            flash('考试时长必须大于 0', 'danger')
            return _render_publish()

        db.execute(
            'UPDATE exams SET name=?, subject_id=?, start_time=?, end_time=?, duration=?, published=1 WHERE id=?',
            (name, subject_id, start_time, end_time, duration, exam_id)
        )
        db.commit()
        db.close()
        flash('考试发布成功', 'success')
        return redirect(url_for('teacher_exams'))

    db.close()
    return _render_publish()


# ==================== 教师端：批改简答题 ====================
@app.route('/teacher/exam/<int:exam_id>/grading')
@role_required('teacher')
def teacher_grading(exam_id):
    """批改列表：查看这场考试所有已提交的学生"""
    u = current_user()
    db = get_db()
    exam = db.execute('SELECT * FROM exams WHERE id=? AND creator_id=?',
                      (exam_id, u['id'])).fetchone()
    if exam is None:
        db.close()
        flash('考试不存在或无权操作', 'danger')
        return redirect(url_for('teacher_exams'))

    records = db.execute('''
        SELECT r.*, us.name AS student_name, us.class_name
        FROM exam_records r JOIN users us ON r.student_id = us.id
        WHERE r.exam_id = ? AND r.status != 'ongoing'
        ORDER BY r.submit_time
    ''', (exam_id,)).fetchall()
    db.close()
    return render_template('teacher/grading.html', exam=exam, records=records)


@app.route('/teacher/exam/grade/<int:record_id>', methods=['GET', 'POST'])
@role_required('teacher')
def teacher_grade(record_id):
    """批改某个学生的简答题：输入得分，批改完成后计算该生总分"""
    db = get_db()
    rec = db.execute('SELECT * FROM exam_records WHERE id=?', (record_id,)).fetchone()
    if rec is None:
        db.close()
        flash('记录不存在', 'danger')
        return redirect(url_for('teacher_exams'))

    # 校验这场考试属于当前教师
    u = current_user()
    exam = db.execute('SELECT * FROM exams WHERE id=? AND creator_id=?',
                      (rec['exam_id'], u['id'])).fetchone()
    if exam is None:
        db.close()
        flash('无权批改该记录', 'danger')
        return redirect(url_for('teacher_exams'))

    student = db.execute('SELECT * FROM users WHERE id=?', (rec['student_id'],)).fetchone()

    # 取出所有简答题及其学生答案
    shorts = db.execute('''
        SELECT eq.*, q.*, a.answer AS student_answer, a.score AS given_score, a.comment AS given_comment
        FROM exam_questions eq
        JOIN questions q ON eq.question_id = q.id
        LEFT JOIN answers a ON a.question_id = q.id AND a.record_id = ?
        WHERE eq.exam_id = ? AND q.type = 'short'
        ORDER BY eq.order_no
    ''', (record_id, rec['exam_id'])).fetchall()

    if request.method == 'POST':
        # 逐个保存简答题得分和评语
        for s in shorts:
            # s['question_id'] 才是题目 ID（SELECT eq.*, q.* 中 id 列被 eq.id 覆盖）
            score_str = request.form.get('score_' + str(s['question_id']), '0')
            comment = request.form.get('comment_' + str(s['question_id']), '').strip()
            try:
                score = int(score_str)
            except ValueError:
                score = 0
            # 得分不能超过该题分值，也不能为负
            score = max(0, min(score, s['score']))
            existing = db.execute(
                'SELECT id FROM answers WHERE record_id=? AND question_id=?',
                (record_id, s['question_id'])
            ).fetchone()
            if existing:
                db.execute('UPDATE answers SET score=?, comment=? WHERE id=?',
                           (score, comment, existing['id']))
            else:
                db.execute('INSERT INTO answers (record_id, question_id, answer, score, comment) VALUES (?,?,?,?,?)',
                           (record_id, s['question_id'], '', score, comment))
        db.commit()
        db.close()

        # 重新计算该学生的简答题得分和总分
        recompute_record(record_id)
        flash('批改完成，该学生总分已更新', 'success')
        return redirect(url_for('teacher_grading', exam_id=rec['exam_id']))

    db.close()
    return render_template('teacher/grade.html', rec=rec, exam=exam, student=student, shorts=shorts)


# ==================== 教师端：成绩统计 ====================
@app.route('/teacher/exam/<int:exam_id>/stats')
@role_required('teacher')
def teacher_stats(exam_id):
    """
    成绩统计（每场考试）：参考人数、平均分、最高分、最低分、及格率、
    学生成绩列表、每道题正确率。
    """
    u = current_user()
    db = get_db()
    exam = db.execute('SELECT * FROM exams WHERE id=? AND creator_id=?',
                      (exam_id, u['id'])).fetchone()
    if exam is None:
        db.close()
        flash('考试不存在或无权操作', 'danger')
        return redirect(url_for('teacher_exams'))

    # 已提交的成绩（不含进行中）
    records = db.execute('''
        SELECT r.*, us.name AS student_name, us.class_name
        FROM exam_records r JOIN users us ON r.student_id = us.id
        WHERE r.exam_id = ? AND r.status != 'ongoing'
        ORDER BY r.total_score DESC
    ''', (exam_id,)).fetchall()

    total_students = len(records)
    full_score = exam['total_score']
    pass_line = full_score * 0.6  # 达到总分 60% 为及格

    stats = {'count': total_students, 'avg': 0, 'max': 0, 'min': 0, 'pass_rate': 0}
    if total_students > 0:
        scores = [r['total_score'] for r in records]
        stats['avg'] = round(sum(scores) / len(scores), 1)
        stats['max'] = max(scores)
        stats['min'] = min(scores)
        passed = sum(1 for s in scores if s >= pass_line)
        stats['pass_rate'] = round(passed / len(scores) * 100, 1)

    # 每道题的正确率
    eqs = db.execute('''
        SELECT eq.*, q.type, q.content, q.answer
        FROM exam_questions eq JOIN questions q ON eq.question_id = q.id
        WHERE eq.exam_id = ? ORDER BY eq.order_no
    ''', (exam_id,)).fetchall()
    question_stats = []
    for eq in eqs:
        ans_rows = db.execute('SELECT * FROM answers WHERE record_id IN '
                              '(SELECT id FROM exam_records WHERE exam_id=? AND status != "ongoing") '
                              'AND question_id=?',
                              (exam_id, eq['question_id'])).fetchall()
        correct_count = sum(1 for a in ans_rows if a['is_correct'] == 1)
        rate = round(correct_count / total_students * 100, 1) if total_students > 0 else 0
        question_stats.append({
            'order_no': eq['order_no'],
            'type': eq['type'],
            'content': eq['content'],
            'score': eq['score'],
            'correct_count': correct_count,
            'rate': rate,
        })

    db.close()
    return render_template('teacher/stats.html', exam=exam, records=records,
                           stats=stats, pass_line=pass_line,
                           question_stats=question_stats, full_score=full_score)

# ==================== 管理员端 ====================
@app.route('/admin/dashboard')
@role_required('admin')
def admin_dashboard():
    """全局统计：用户总数、题目总数、考试总数"""
    db = get_db()
    user_count = db.execute('SELECT COUNT(*) AS c FROM users').fetchone()['c']
    question_count = db.execute('SELECT COUNT(*) AS c FROM questions').fetchone()['c']
    exam_count = db.execute('SELECT COUNT(*) AS c FROM exams').fetchone()['c']
    record_count = db.execute('SELECT COUNT(*) AS c FROM exam_records').fetchone()['c']
    role_counts = {
        r['role']: r['c']
        for r in db.execute('SELECT role, COUNT(*) AS c FROM users GROUP BY role').fetchall()
    }
    subject_counts = db.execute('''
        SELECT s.name AS name, COUNT(q.id) AS c
        FROM subjects s LEFT JOIN questions q ON q.subject_id = s.id
        GROUP BY s.id ORDER BY s.id
    ''').fetchall()
    db.close()
    return render_template('admin/dashboard.html', user_count=user_count,
                           question_count=question_count, exam_count=exam_count,
                           record_count=record_count, role_counts=role_counts,
                           subject_counts=subject_counts)


@app.route('/admin/users')
@role_required('admin')
def admin_users():
    """用户管理：查看所有用户"""
    db = get_db()
    users = db.execute('SELECT * FROM users ORDER BY id').fetchall()
    db.close()
    return render_template('admin/users.html', users=users)


@app.route('/admin/user/new', methods=['GET', 'POST'])
@role_required('admin')
def admin_user_new():
    """新增用户（教师/管理员由管理员创建）"""
    return _save_user(None)


@app.route('/admin/user/<int:uid>/edit', methods=['GET', 'POST'])
@role_required('admin')
def admin_user_edit(uid):
    """修改用户"""
    db = get_db()
    user = db.execute('SELECT * FROM users WHERE id=?', (uid,)).fetchone()
    db.close()
    if user is None:
        flash('用户不存在', 'danger')
        return redirect(url_for('admin_users'))
    return _save_user(user)


def _save_user(user):
    """新增/编辑用户的共用处理逻辑"""
    if request.method == 'GET':
        return render_template('admin/user_form.html', user=user)

    username = request.form.get('username', '').strip()
    name = request.form.get('name', '').strip()
    role = request.form.get('role', 'student')
    class_name = request.form.get('class_name', '').strip()
    password = request.form.get('password', '')
    new_password = request.form.get('new_password', '')

    db = get_db()
    if user is None:  # 新增，必须填初始密码
        if not username or not name or not password:
            db.close()
            flash('请填写用户名、姓名和密码', 'danger')
            return render_template('admin/user_form.html', user=None)
        if db.execute('SELECT id FROM users WHERE username=?', (username,)).fetchone():
            db.close()
            flash('用户名已存在', 'danger')
            return render_template('admin/user_form.html', user=None)
        db.execute('INSERT INTO users (username, password, name, role, class_name) VALUES (?,?,?,?,?)',
                   (username, generate_password_hash(password), name, role, class_name))
        msg = '用户创建成功'
    else:  # 编辑
        if not username or not name:
            db.close()
            flash('用户名和姓名不能为空', 'danger')
            return render_template('admin/user_form.html', user=user)
        exists = db.execute('SELECT id FROM users WHERE username=? AND id!=?',
                            (username, user['id'])).fetchone()
        if exists:
            db.close()
            flash('用户名已存在', 'danger')
            return render_template('admin/user_form.html', user=user)
        # 如果填了新密码就更新密码，否则保持原密码
        if new_password:
            db.execute('UPDATE users SET username=?, name=?, role=?, class_name=?, password=? WHERE id=?',
                       (username, name, role, class_name, generate_password_hash(new_password), user['id']))
        else:
            db.execute('UPDATE users SET username=?, name=?, role=?, class_name=? WHERE id=?',
                       (username, name, role, class_name, user['id']))
        msg = '用户信息已更新'

    db.commit()
    db.close()
    flash(msg, 'success')
    return redirect(url_for('admin_users'))


@app.route('/admin/user/<int:uid>/delete', methods=['POST'])
@role_required('admin')
def admin_user_delete(uid):
    """删除用户（不能删除自己）"""
    if uid == current_user()['id']:
        flash('不能删除当前登录的账号', 'danger')
        return redirect(url_for('admin_users'))
    db = get_db()
    db.execute('DELETE FROM users WHERE id=?', (uid,))
    db.commit()
    db.close()
    flash('用户已删除', 'success')
    return redirect(url_for('admin_users'))


@app.route('/admin/subjects')
@role_required('admin')
def admin_subjects():
    """科目管理：查看所有科目"""
    db = get_db()
    subjects = db.execute('''
        SELECT s.*, COUNT(q.id) AS q_count
        FROM subjects s LEFT JOIN questions q ON q.subject_id = s.id
        GROUP BY s.id ORDER BY s.id
    ''').fetchall()
    db.close()
    return render_template('admin/subjects.html', subjects=subjects)


@app.route('/admin/subject/new', methods=['GET', 'POST'])
@role_required('admin')
def admin_subject_new():
    """新增科目"""
    return _save_subject(None)


@app.route('/admin/subject/<int:sid>/edit', methods=['GET', 'POST'])
@role_required('admin')
def admin_subject_edit(sid):
    """修改科目"""
    db = get_db()
    subject = db.execute('SELECT * FROM subjects WHERE id=?', (sid,)).fetchone()
    db.close()
    if subject is None:
        flash('科目不存在', 'danger')
        return redirect(url_for('admin_subjects'))
    return _save_subject(subject)


def _save_subject(subject):
    """新增/编辑科目的共用处理逻辑"""
    if request.method == 'GET':
        return render_template('admin/subject_form.html', subject=subject)

    name = request.form.get('name', '').strip()
    description = request.form.get('description', '').strip()
    if not name:
        flash('科目名称不能为空', 'danger')
        return render_template('admin/subject_form.html', subject=subject)

    db = get_db()
    if subject is None:
        if db.execute('SELECT id FROM subjects WHERE name=?', (name,)).fetchone():
            db.close()
            flash('科目名称已存在', 'danger')
            return render_template('admin/subject_form.html', subject=None)
        db.execute('INSERT INTO subjects (name, description) VALUES (?,?)', (name, description))
        msg = '科目创建成功'
    else:
        exists = db.execute('SELECT id FROM subjects WHERE name=? AND id!=?',
                            (name, subject['id'])).fetchone()
        if exists:
            db.close()
            flash('科目名称已存在', 'danger')
            return render_template('admin/subject_form.html', subject=subject)
        db.execute('UPDATE subjects SET name=?, description=? WHERE id=?',
                   (name, description, subject['id']))
        msg = '科目已更新'

    db.commit()
    db.close()
    flash(msg, 'success')
    return redirect(url_for('admin_subjects'))


@app.route('/admin/subject/<int:sid>/delete', methods=['POST'])
@role_required('admin')
def admin_subject_delete(sid):
    """删除科目（有题目或考试的科目不能删除）"""
    db = get_db()
    has_q = db.execute('SELECT id FROM questions WHERE subject_id=?', (sid,)).fetchone()
    has_e = db.execute('SELECT id FROM exams WHERE subject_id=?', (sid,)).fetchone()
    if has_q or has_e:
        db.close()
        flash('该科目下已有题目或考试，无法删除', 'danger')
        return redirect(url_for('admin_subjects'))
    db.execute('DELETE FROM subjects WHERE id=?', (sid,))
    db.commit()
    db.close()
    flash('科目已删除', 'success')
    return redirect(url_for('admin_subjects'))


if __name__ == '__main__':
    # 启动前自动创建数据表（如果还没初始化过，也可以先运行 python seed_data.py）
    models.init_db()
    app.run(debug=True, host='127.0.0.1', port=5000)