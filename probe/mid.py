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