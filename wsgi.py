# -*- coding: utf-8 -*-
"""
wsgi.py —— Vercel / 生产环境入口
部署平台（如 Vercel）会从这个文件导出 Flask 应用实例 `app`。
"""
import models

# 启动时自动创建数据表（线上只读文件系统下若写库失败，需改用外部数据库）
models.init_db()

from app import app  # noqa: E402

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
