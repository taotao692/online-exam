# 在线考试系统

一个完整的在线考试系统，使用 **Python 3 + Flask + SQLite** 开发，前端为 **HTML + CSS + 原生 JavaScript + Jinja2 模板**，无需安装任何数据库软件。

## 功能概览

- **学生**：参加考试、答题自动保存、倒计时、查看成绩与解析、历史成绩
- **教师**：题库管理、手动组卷、随机组卷、发布考试、批改简答题、成绩统计
- **管理员**：用户管理、科目管理、全局统计

三种角色登录后进入不同的首页和菜单。

---

## 一、如何安装 Python

1. 打开浏览器，访问 Python 官网：<https://www.python.org/downloads/>
2. 点击黄色的 **Download Python 3.x** 按钮下载安装包
3. 双击运行安装包，**务必勾选最下方的 `Add Python to PATH`**，然后点击 **Install Now**
4. 安装完成后，打开「命令提示符」（按 `Win + R`，输入 `cmd` 回车），输入以下命令验证是否安装成功：

   ```bash
   python --version
   ```

   如果显示 `Python 3.x.x` 就说明安装成功。

> 如果输入 `python` 提示找不到命令，请重新运行安装程序，勾选 `Add Python to PATH`，或搜索“Python 添加环境变量”按教程操作。

## 二、如何安装依赖

进入项目目录（把下面路径换成你实际存放的位置）：

```bash
cd online_exam
```

安装 Flask（只需要一个依赖库）：

```bash
pip install -r requirements.txt
```

如果下载速度慢，可以使用国内镜像：

```bash
pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
```

## 三、如何初始化数据

在项目目录下运行：

```bash
python seed_data.py
```

运行后会自动：
- 创建数据表（`online_exam.db` 文件）
- 写入 3 个测试账号、3 个科目
- 写入「计算机基础」20 余道覆盖全部 5 种题型的题目
- 创建 1 场当前时间可以参加的考试

## 四、如何启动

在项目目录下运行：

```bash
python app.py
```

看到类似 `Running on http://127.0.0.1:5000` 的提示后，打开浏览器访问：

**http://127.0.0.1:5000**

即可开始使用。

## 五、三个测试账号

| 角色 | 用户名 | 密码 |
|------|--------|------|
| 管理员 | `admin` | `123456` |
| 教师 | `teacher` | `123456` |
| 学生 | `student` | `123456` |

> 学生也可以自己在登录页点击「学生注册」创建新账号。

## 六、快速体验流程

1. 用 `student` 登录 → 在「考试列表」找到「计算机基础期中测验」→ 点击「开始考试」
2. 答题（答案会每道题自动保存），顶部有倒计时 → 点击「提交试卷」
3. 提交后：客观题立即出分；因试卷含简答题，会显示「等待老师批改」
4. 退出，用 `teacher` 登录 → 「我的考试」→ 对该考试点「批改」→ 给学生的简答题打分
5. 用 `student` 重新登录 → 「历史成绩」查看批改后的总分；也可进入「成绩详情」查看每题解析
6. 用 `admin` 登录 → 查看全局统计、管理用户和科目

## 七、项目结构

```
online_exam/
├── app.py            # 程序入口，所有路由
├── models.py         # 数据库表结构
├── seed_data.py      # 初始化测试数据
├── wsgi.py           # Vercel / 生产环境入口（导出 app）
├── vercel.json       # Vercel 部署配置
├── requirements.txt  # 依赖库
├── README.md         # 运行说明（本文件）
├── templates/        # 页面模板
│   ├── base.html
│   ├── login.html / register.html / change_password.html
│   ├── student/      # 学生端页面
│   ├── teacher/      # 教师端页面
│   └── admin/        # 管理员端页面
└── static/           # CSS、JS 文件
    ├── css/style.css
    └── js/exam.js
```

## 八、部署到 Vercel（注意事项）

> ⚠️ **重要：本项目默认使用 SQLite 文件数据库。Vercel 的线上文件系统只读且每次冷启动会重置，云端库放在临时目录，学生注册、答题、成绩等数据不能长期保留；仅适合课程演示和页面展示。**

### 导入步骤（网页端）

1. 打开 <https://vercel.com/new> ，未登录时用 **GitHub** 一键登录/注册（授权对应账号 `taotao692`）。
2. 在 **Import Git Repository** 列表里找到 `taotao692/online-exam`，点 **Import**；若列表里没有，点 **Adjust GitHub App Permissions** 把仓库授权给 Vercel GitHub App 后再刷新。
3. 配置页保持默认：Framework Preset 选 **Other**，Root Directory 不改动，Build Command / Output Directory 留空，无需填写环境变量。
4. 点 **Deploy**，等待构建完成后会分配一个 `*.vercel.app` 地址，打开即可使用。

### 部署说明

- 仓库已提供 `wsgi.py`（导出 Flask `app`）和 `vercel.json`（使用 `@vercel/python`，全部路由交给 `wsgi.py`）。
- 云端数据库路径自动改写到系统临时目录；冷启动空库时会自动写入默认演示账号、科目、题目和试卷（账号见第五节）。
- 若要让线上数据真正持久化，需要把 `models.py` 中的 SQLite 替换为外部托管数据库（如 Supabase / Neon / PlanetScale 等），并在 Vercel 环境变量中配置数据库连接串。

## 九、常见问题

- **端口被占用**：修改 `app.py` 末尾的 `port=5000` 为其他端口（如 `5001`），重新运行。
- **想重新初始化数据**：再次运行 `python seed_data.py` 即可（会清空旧数据）。
- **学生账号密码忘了**：用 `admin` 登录后，在「用户管理」中编辑该用户并重置密码。
