# -*- coding: utf-8 -*-
"""
wsgi.py —— Vercel / 生产环境入口
部署平台（如 Vercel）会从这个文件导出 Flask 应用实例 `app`。
"""
import models

# 启动时自动创建数据表（线上只读文件系统下若写库失败，需改用外部数据库）
models.init_db()

# 云端冷启动后若为空库，写入默认演示账号、科目、题目和试卷；本地已有数据则跳过
try:
    _db = models.get_db()
    _user_count = _db.execute('SELECT COUNT(*) AS c FROM users').fetchone()['c']
    _db.close()
    if _user_count == 0:
        import seed_data
        seed_data.main()
except Exception as _e:  # 演示数据缺失不应阻断应用启动
    print('seed skipped:', _e)

from app import app  # noqa: E402

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
