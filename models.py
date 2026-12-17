# -*- coding: utf-8 -*-
"""
models.py —— 数据库表结构定义
职责：
1. 定义 SQLite 数据库文件的存放位置（以文件形式保存，无需额外安装数据库软件）
2. 创建所有数据表
3. 提供获取数据库连接的函数
"""
import os
import sqlite3

# 数据库文件路径：
# - 本地开发：保存在项目根目录 online_exam.db
# - 云端（Vercel / 服务器less）：项目目录只读，改写到系统临时目录 /tmp
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if os.environ.get('VERCEL'):
    DB_PATH = '/tmp/online_exam.db'
else:
    DB_PATH = os.path.join(BASE_DIR, 'online_exam.db')


def get_db():
    """
    获取数据库连接。
    row_factory 设置为 sqlite3.Row，这样查询结果可以用 row['字段名'] 的方式取值，
    比用数字下标 row[0] 更直观、不容易出错。
    """
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    # 开启外键约束，保证数据的引用关系正确
    conn.execute('PRAGMA foreign_keys = ON')
    return conn


def init_db():
    """初始化数据库：如果数据表不存在就创建它们。"""
    conn = get_db()
    c = conn.cursor()

    # 1. 用户表：用户名、密码（哈希）、姓名、角色、班级、创建时间
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,          -- 登录用户名，唯一
            password TEXT NOT NULL,                 -- 密码哈希（不是明文）
            name TEXT NOT NULL,                     -- 姓名
            role TEXT NOT NULL DEFAULT 'student',   -- 角色：student/teacher/admin
            class_name TEXT DEFAULT '',             -- 班级（仅学生有意义）
            created_at TEXT DEFAULT (datetime('now', 'localtime'))
        )
    ''')

    # 2. 科目表：科目名称、描述
    c.execute('''
        CREATE TABLE IF NOT EXISTS subjects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            description TEXT DEFAULT ''
        )
    ''')

    # 3. 题目表：所属科目、题型、题干、选项、答案、解析、难度、创建人、创建时间
    c.execute('''
        CREATE TABLE IF NOT EXISTS questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL,            -- 所属科目
            type TEXT NOT NULL,                     -- 题型：single/multiple/judge/fill/short
            content TEXT NOT NULL,                  -- 题干
            options TEXT DEFAULT '',                -- 选项（JSON 字符串，仅选择题用）
            answer TEXT NOT NULL,                   -- 正确答案
            analysis TEXT DEFAULT '',               -- 解析
            difficulty TEXT DEFAULT 'medium',       -- 难度：easy/medium/hard
            creator_id INTEGER NOT NULL,            -- 创建人（教师）
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (subject_id) REFERENCES subjects(id),
            FOREIGN KEY (creator_id) REFERENCES users(id)
        )
    ''')

    # 4. 考试表：名称、科目、开始时间、结束时间、时长、总分、创建人、发布状态
    c.execute('''
        CREATE TABLE IF NOT EXISTS exams (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            subject_id INTEGER NOT NULL,
            start_time TEXT,                        -- 开放开始时间
            end_time TEXT,                          -- 开放结束时间
            duration INTEGER DEFAULT 60,            -- 考试时长（分钟）
            total_score INTEGER DEFAULT 0,          -- 试卷总分
            published INTEGER DEFAULT 0,            -- 0=未发布，1=已发布
            creator_id INTEGER NOT NULL,
            created_at TEXT DEFAULT (datetime('now', 'localtime')),
            FOREIGN KEY (subject_id) REFERENCES subjects(id),
            FOREIGN KEY (creator_id) REFERENCES users(id)
        )
    ''')

    # 5. 试卷题目表：考试 ID、题目 ID、题号顺序、分值
    c.execute('''
        CREATE TABLE IF NOT EXISTS exam_questions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_id INTEGER NOT NULL,
            question_id INTEGER NOT NULL,
            order_no INTEGER DEFAULT 1,             -- 题目在试卷中的顺序号
            score INTEGER DEFAULT 0,                -- 该题分值
            FOREIGN KEY (exam_id) REFERENCES exams(id),
            FOREIGN KEY (question_id) REFERENCES questions(id)
        )
    ''')

    # 6. 考试记录表：考试 ID、学生 ID、开始/提交时间、提交方式、状态、各类得分
    c.execute('''
        CREATE TABLE IF NOT EXISTS exam_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            exam_id INTEGER NOT NULL,
            student_id INTEGER NOT NULL,
            start_time TEXT,                        -- 开始考试时间（服务器记录）
            submit_time TEXT,                       -- 提交时间
            submit_type TEXT DEFAULT 'manual',      -- 提交方式：manual=手动 / auto=自动
            status TEXT DEFAULT 'ongoing',          -- 状态：ongoing=进行中 / pending=待批改 / graded=已出分
            objective_score INTEGER DEFAULT 0,      -- 客观题得分
            subjective_score INTEGER DEFAULT 0,     -- 简答题得分
            total_score INTEGER DEFAULT 0,          -- 总分
            FOREIGN KEY (exam_id) REFERENCES exams(id),
            FOREIGN KEY (student_id) REFERENCES users(id)
        )
    ''')

    # 7. 答题表：考试记录 ID、题目 ID、学生答案、是否正确、得分、批改评语
    c.execute('''
        CREATE TABLE IF NOT EXISTS answers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id INTEGER NOT NULL,             -- 对应考试记录
            question_id INTEGER NOT NULL,           -- 对应题目
            answer TEXT DEFAULT '',                 -- 学生答案
            is_correct INTEGER DEFAULT 0,           -- 是否正确（客观题自动判定）
            score INTEGER DEFAULT 0,                -- 该题得分
            comment TEXT DEFAULT '',                -- 批改评语（简答题用）
            FOREIGN KEY (record_id) REFERENCES exam_records(id),
            FOREIGN KEY (question_id) REFERENCES questions(id)
        )
    ''')

    conn.commit()
    conn.close()
