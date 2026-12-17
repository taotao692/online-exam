# -*- coding: utf-8 -*-
"""
seed_data.py —— 初始化测试数据
运行方式：python seed_data.py

功能：
1. 创建数据表
2. 写入三个测试账号（admin / teacher / student，密码都是 123456）
3. 写入 3 个科目
4. 写入「计算机基础」科目下至少 20 道覆盖全部 5 种题型的真实题目
5. 写入 1 场当前时间可以参加的已发布考试
"""
import os
import json
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

import models

# 如果已经存在旧的数据库文件，先删除，保证每次初始化都是全新数据
def reset_db():
    if os.path.exists(models.DB_PATH):
        os.remove(models.DB_PATH)


def main():
    reset_db()
    models.init_db()
    db = models.get_db()
    c = db.cursor()

    # ==================== 1. 创建测试账号 ====================
    # 密码统一为 123456，用 generate_password_hash 加密后保存
    password_hash = generate_password_hash('123456')
    users = [
        ('admin', password_hash, '系统管理员', 'admin', ''),
        ('teacher', password_hash, '张老师', 'teacher', ''),
        ('student', password_hash, '李同学', 'student', '计算机1班'),
    ]
    for username, pwd, name, role, cls in users:
        c.execute(
            'INSERT INTO users (username, password, name, role, class_name) VALUES (?,?,?,?,?)',
            (username, pwd, name, role, cls)
        )

    # ==================== 2. 创建科目 ====================
    subjects = [
        ('计算机基础', '计算机基础入门知识，涵盖硬件、软件、网络等'),
        ('高等数学', '高等数学课程，涵盖函数、极限、微积分等'),
        ('大学英语', '大学英语课程，涵盖词汇、语法、阅读等'),
    ]
    for name, desc in subjects:
        c.execute('INSERT INTO subjects (name, description) VALUES (?,?)', (name, desc))

    # 获取科目 ID
    subject_ids = {row['name']: row['id'] for row in c.execute('SELECT id, name FROM subjects')}
    # 获取教师 ID（题目和考试的创建人）
    teacher_id = c.execute("SELECT id FROM users WHERE username='teacher'").fetchone()['id']

    # ==================== 3. 创建题目 ====================
    # 每道题：type, content(题干), options(A-D), answer(答案), analysis(解析), difficulty
    # 题型：single 单选 / multiple 多选 / judge 判断 / fill 填空 / short 简答
    questions = [
        # ---------- 单选题（8 道） ----------
        {
            'type': 'single',
            'content': '计算机中最小的数据单位是（　）。',
            'options': {'A': '字节', 'B': '位', 'C': '字', 'D': '字长'},
            'answer': 'B',
            'analysis': '位（bit）是计算机中表示数据的最小单位，一个二进制位只能表示 0 或 1。',
            'difficulty': 'easy',
        },
        {
            'type': 'single',
            'content': '一个字节（Byte）等于多少个二进制位（bit）？（　）',
            'options': {'A': '4', 'B': '8', 'C': '16', 'D': '32'},
            'answer': 'B',
            'analysis': '1 字节 = 8 位，这是计算机存储容量的基本换算关系。',
            'difficulty': 'easy',
        },
        {
            'type': 'single',
            'content': '下列设备中，属于输入设备的是（　）。',
            'options': {'A': '显示器', 'B': '打印机', 'C': '键盘', 'D': '音箱'},
            'answer': 'C',
            'analysis': '键盘用于向计算机输入数据，属于输入设备；显示器、打印机、音箱属于输出设备。',
            'difficulty': 'easy',
        },
        {
            'type': 'single',
            'content': 'CPU 的中文名称是（　）。',
            'options': {'A': '内存', 'B': '中央处理器', 'C': '硬盘', 'D': '主板'},
            'answer': 'B',
            'analysis': 'CPU（Central Processing Unit）即中央处理器，是计算机的核心部件。',
            'difficulty': 'easy',
        },
        {
            'type': 'single',
            'content': '计算机病毒本质上是一种（　）。',
            'options': {'A': '生物病毒', 'B': '程序', 'C': '硬件故障', 'D': '细菌'},
            'answer': 'B',
            'analysis': '计算机病毒是人为编写的、具有破坏性和传染性的程序代码。',
            'difficulty': 'medium',
        },
        {
            'type': 'single',
            'content': '下列软件中，属于操作系统的是（　）。',
            'options': {'A': 'Word', 'B': 'Excel', 'C': 'Windows', 'D': 'Chrome'},
            'answer': 'C',
            'analysis': 'Windows 是操作系统；Word、Excel 是办公应用软件，Chrome 是浏览器。',
            'difficulty': 'easy',
        },
        {
            'type': 'single',
            'content': '十进制数 10 转换成二进制数是（　）。',
            'options': {'A': '1000', 'B': '1010', 'C': '1100', 'D': '1110'},
            'answer': 'B',
            'analysis': '10 = 8 + 2 = 2^3 + 2^1，所以二进制为 1010。',
            'difficulty': 'medium',
        },
        {
            'type': 'single',
            'content': '1GB 等于多少 MB？（　）',
            'options': {'A': '100', 'B': '512', 'C': '1024', 'D': '2048'},
            'answer': 'C',
            'analysis': '1GB = 1024MB = 1024×1024KB，换算采用 1024 进制。',
            'difficulty': 'easy',
        },

        # ---------- 多选题（4 道） ----------
        {
            'type': 'multiple',
            'content': '下列属于计算机硬件的有（　）。',
            'options': {'A': 'CPU', 'B': '内存', 'C': '操作系统', 'D': '硬盘'},
            'answer': 'A,B,D',
            'analysis': 'CPU、内存、硬盘属于硬件；操作系统属于软件。',
            'difficulty': 'easy',
        },
        {
            'type': 'multiple',
            'content': '下列属于操作系统的有（　）。',
            'options': {'A': 'Windows', 'B': 'Linux', 'C': 'Python', 'D': 'macOS'},
            'answer': 'A,B,D',
            'analysis': 'Windows、Linux、macOS 都是操作系统；Python 是编程语言。',
            'difficulty': 'easy',
        },
        {
            'type': 'multiple',
            'content': '下列属于输入设备的有（　）。',
            'options': {'A': '键盘', 'B': '鼠标', 'C': '显示器', 'D': '扫描仪'},
            'answer': 'A,B,D',
            'analysis': '键盘、鼠标、扫描仪都是输入设备；显示器是输出设备。',
            'difficulty': 'medium',
        },
        {
            'type': 'multiple',
            'content': '下列属于计算机病毒传播途径的有（　）。',
            'options': {'A': '移动存储设备', 'B': '网络下载', 'C': '电子邮件', 'D': '空气传播'},
            'answer': 'A,B,C',
            'analysis': '计算机病毒通过存储介质和网络传播，不能通过空气传播。',
            'difficulty': 'medium',
        },

        # ---------- 判断题（4 道） ----------
        {
            'type': 'judge',
            'content': '计算机内部只能直接识别二进制数。',
            'options': None,
            'answer': '对',
            'analysis': '计算机内部的数据和指令都以二进制形式存储和处理。',
            'difficulty': 'easy',
        },
        {
            'type': 'judge',
            'content': '内存（RAM）中的数据在断电后不会丢失。',
            'options': None,
            'answer': '错',
            'analysis': 'RAM 是易失性存储器，断电后数据会丢失；断电后不丢失的是 ROM 或硬盘。',
            'difficulty': 'easy',
        },
        {
            'type': 'judge',
            'content': '计算机病毒可以自我复制并传播。',
            'options': None,
            'answer': '对',
            'analysis': '自我复制和传播是计算机病毒的重要特征。',
            'difficulty': 'easy',
        },
        {
            'type': 'judge',
            'content': '显示器属于输出设备。',
            'options': None,
            'answer': '对',
            'analysis': '显示器负责把计算机处理的结果展示出来，属于输出设备。',
            'difficulty': 'easy',
        },

        # ---------- 填空题（3 道） ----------
        {
            'type': 'fill',
            'content': '计算机的核心部件 CPU 由运算器和（　）两部分组成。',
            'options': None,
            'answer': '控制器',
            'analysis': 'CPU 主要由运算器和控制器组成，运算器负责计算，控制器负责指挥协调。',
            'difficulty': 'medium',
        },
        {
            'type': 'fill',
            'content': '存储容量单位中，1KB 等于（　）字节。',
            'options': None,
            'answer': '1024',
            'analysis': '1KB = 1024 字节（Byte）。',
            'difficulty': 'easy',
        },
        {
            'type': 'fill',
            'content': '计算机软件系统分为系统软件和（　）两大类。',
            'options': None,
            'answer': '应用软件',
            'analysis': '软件系统分为系统软件（如操作系统）和应用软件（如 Word）。',
            'difficulty': 'medium',
        },

        # ---------- 简答题（2 道） ----------
        {
            'type': 'short',
            'content': '请简述计算机病毒的主要特征。',
            'options': None,
            'answer': '计算机病毒的主要特征包括：传染性、隐蔽性、潜伏性、破坏性和可触发性等。'
                     '它能通过复制自身传染到其他程序或存储介质，在特定条件触发时发作并造成破坏。',
            'analysis': '答出传染性、隐蔽性、潜伏性、破坏性等关键特征即可得分。',
            'difficulty': 'medium',
        },
        {
            'type': 'short',
            'content': '请简述什么是操作系统，并列举它的主要功能。',
            'options': None,
            'answer': '操作系统是管理和控制计算机硬件与软件资源的系统软件。'
                     '其主要功能包括：处理机管理、存储管理、设备管理、文件管理和作业（任务）管理等。',
            'analysis': '能说明操作系统是系统软件，并列出 2~3 项主要功能即可。',
            'difficulty': 'hard',
        },
    ]

    # 把题目写入数据库，选项用 JSON 字符串保存
    for q in questions:
        options_json = json.dumps(q['options'], ensure_ascii=False) if q['options'] else ''
        c.execute(
            'INSERT INTO questions (subject_id, type, content, options, answer, analysis, difficulty, creator_id) '
            'VALUES (?,?,?,?,?,?,?,?)',
            (subject_ids['计算机基础'], q['type'], q['content'], options_json,
             q['answer'], q['analysis'], q['difficulty'], teacher_id)
        )

    # 给其他两个科目也各加几道题，方便教师在其他科目组卷
    extra_questions = [
        ('高等数学', 'single', '函数 f(x)=x^2 的导数是（　）。',
         {'A': '2x', 'B': 'x', 'C': 'x^2', 'D': '2'}, 'A', 'f(x)=x^n 的导数为 nx^(n-1)，所以 x^2 的导数为 2x。', 'medium'),
        ('高等数学', 'judge', '可导函数在极值点处的导数一定为 0。', None, '对',
         '根据费马引理，可导函数在极值点处导数为 0。', 'medium'),
        ('大学英语', 'single', 'The word "book" means（　）。',
         {'A': '书', 'B': '桌子', 'C': '椅子', 'D': '电脑'}, 'A', 'book 的中文意思是"书"。', 'easy'),
        ('大学英语', 'fill', 'The plural form of "apple" is（　）。', None, 'apples',
         '一般可数名词变复数在词尾加 s。', 'easy'),
    ]
    for subj, qtype, content, opts, ans, analysis, diff in extra_questions:
        options_json = json.dumps(opts, ensure_ascii=False) if opts else ''
        c.execute(
            'INSERT INTO questions (subject_id, type, content, options, answer, analysis, difficulty, creator_id) '
            'VALUES (?,?,?,?,?,?,?,?)',
            (subject_ids[subj], qtype, content, options_json, ans, analysis, diff, teacher_id)
        )

    # ==================== 4. 创建一场当前可参加的已发布考试 ====================
    now = datetime.now()
    start_time = (now - timedelta(days=1)).strftime('%Y-%m-%d %H:%M:%S')   # 昨天已开放
    end_time = (now + timedelta(days=7)).strftime('%Y-%m-%d %H:%M:%S')     # 7 天后结束
    duration = 60  # 考试时长 60 分钟

    c.execute(
        'INSERT INTO exams (name, subject_id, start_time, end_time, duration, total_score, published, creator_id) '
        'VALUES (?,?,?,?,?,?,?,?)',
        ('计算机基础期中测验', subject_ids['计算机基础'], start_time, end_time, duration, 0, 1, teacher_id)
    )
    exam_id = c.lastrowid

    # 从题库中挑选题目组成试卷：单选题 4 道、多选题 2 道、判断题 2 道、填空题 2 道、简答题 1 道
    def pick(question_type, limit):
        rows = c.execute(
            "SELECT id FROM questions WHERE subject_id=? AND type=? ORDER BY id",
            (subject_ids['计算机基础'], question_type)
        ).fetchall()
        return [r['id'] for r in rows[:limit]]

    # 每道题的分值：单选 5 分、多选 10 分、判断 5 分、填空 5 分、简答 20 分
    exam_paper = [
        (pick('single', 4), 5),
        (pick('multiple', 2), 10),
        (pick('judge', 2), 5),
        (pick('fill', 2), 5),
        (pick('short', 1), 20),
    ]

    total_score = 0
    order = 1
    for ids, score in exam_paper:
        for qid in ids:
            c.execute(
                'INSERT INTO exam_questions (exam_id, question_id, order_no, score) VALUES (?,?,?,?)',
                (exam_id, qid, order, score)
            )
            total_score += score
            order += 1

    # 回写试卷总分
    c.execute('UPDATE exams SET total_score=? WHERE id=?', (total_score, exam_id))

    db.commit()
    db.close()

    print('=' * 50)
    print('初始化完成！')
    print('测试账号（密码均为 123456）：')
    print('  管理员：admin / 123456')
    print('  教师：teacher / 123456')
    print('  学生：student / 123456')
    print('科目：计算机基础、高等数学、大学英语')
    print('题目：计算机基础共 %d 道（覆盖全部 5 种题型）' % len(questions))
    print('已创建 1 场可参加的考试：计算机基础期中测验（总分 %d 分）' % total_score)
    print('=' * 50)


if __name__ == '__main__':
    main()
