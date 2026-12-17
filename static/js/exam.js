/* exam.js —— 答题页的倒计时、答案保存、自动提交逻辑 */
(function () {
    var cfg = window.EXAM_CONFIG;
    if (!cfg) return;

    var remaining = cfg.remaining;
    var countdownEl = document.getElementById('countdown');
    var tipEl = document.getElementById('countdown-tip');
    var statusEl = document.getElementById('save-status');
    var submitted = false;

    // 把秒数格式化成 HH:MM:SS
    function fmt(s) {
        s = Math.max(0, Math.floor(s));
        var h = Math.floor(s / 3600);
        var m = Math.floor((s % 3600) / 60);
        var sec = s % 60;
        var pad = function (n) { return String(n).padStart(2, '0'); };
        return pad(h) + ':' + pad(m) + ':' + pad(sec);
    }

    function render() {
        if (countdownEl) countdownEl.textContent = fmt(remaining);
        if (remaining <= 300 && countdownEl) {
            // 剩余时间不足 5 分钟：红色提示
            countdownEl.classList.add('urgent');
            if (tipEl) tipEl.style.display = 'block';
        }
    }

    // 倒计时归零：自动提交试卷
    function autoSubmit() {
        if (submitted) return;
        submitted = true;
        fetch(cfg.submitUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ submit_type: 'auto' })
        })
        .then(function (r) { return r.json(); })
        .then(function () { window.location.href = cfg.resultUrl; })
        .catch(function () { window.location.href = cfg.resultUrl; });
    }

    // 每秒刷新一次倒计时
    function tick() {
        if (remaining <= 0) {
            render();
            autoSubmit();
            return;
        }
        render();
        remaining--;
    }

    render();
    setInterval(tick, 1000);

    // 读取某道题的当前答案（根据题型取值）
    window.getAnswer = function (qid) {
        var box = document.getElementById('q-' + qid);
        if (!box) return '';
        var type = box.getAttribute('data-type');
        var val = '';
        if (type === 'multiple') {
            var arr = [];
            box.querySelectorAll('input[type=checkbox]:checked').forEach(function (c) {
                arr.push(c.value);
            });
            val = arr.join(',');
        } else {
            var checked = box.querySelector('input[type=radio]:checked');
            if (checked) {
                val = checked.value;
            } else {
                var text = box.querySelector('input[type=text], textarea');
                if (text) val = text.value;
            }
        }
        return val;
    };

    // 保存答案到服务器（每答完一题立即保存）
    window.saveAnswer = function (qid, answer) {
        fetch(cfg.saveUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ question_id: qid, answer: answer })
        })
        .then(function (r) { return r.json(); })
        .then(function (d) {
            if (d.ok && statusEl) {
                var now = new Date();
                var t = String(now.getHours()).padStart(2, '0') + ':' +
                        String(now.getMinutes()).padStart(2, '0') + ':' +
                        String(now.getSeconds()).padStart(2, '0');
                statusEl.textContent = '已保存答案 ' + t;
            }
        })
        .catch(function () {});
    };

    // 手动提交：先二次确认
    window.manualSubmit = function () {
        if (submitted) return;
        if (!confirm('确定提交试卷吗？提交后不能再修改答案。')) return;
        submitted = true;
        fetch(cfg.submitUrl, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ submit_type: 'manual' })
        })
        .then(function (r) { return r.json(); })
        .then(function (d) {
            window.location.href = d.redirect || cfg.resultUrl;
        })
        .catch(function () { window.location.href = cfg.resultUrl; });
    };
})();
