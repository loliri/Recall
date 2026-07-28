import mimetypes
import os
import re
from threading import Thread

from flask import Flask, render_template_string, request, send_from_directory, abort
from jinja2 import BaseLoader

from config import appdata_folder, screenshots_path
from database import create_db, get_all_entries, get_monitor_snapshots, cleanup_orphaned_entries
from screenshot import record_screenshots_thread
from utils import human_readable_time, timestamp_to_human_readable

app = Flask(__name__, static_folder=None)

# Python 的 mimetypes 不一定认识 .avif，显式注册，避免返回 application/octet-stream
mimetypes.add_type("image/avif", ".avif")

app.jinja_env.filters["human_readable_time"] = human_readable_time
app.jinja_env.filters["timestamp_to_human_readable"] = timestamp_to_human_readable

base_template = """
<!DOCTYPE html>
<html lang="zh-CN" class="no-transition">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>Recall</title>
    <link
      rel="icon"
      href="data:image/avif;base64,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"
    />
    <script>
      (function () {
        var t = localStorage.getItem("recall-theme");
        if (t) document.documentElement.setAttribute("data-theme", t);
      })();
    </script>
    <link
      href="https://cdn.jsdelivr.net/npm/bootstrap@4.6.2/dist/css/bootstrap.min.css"
      rel="stylesheet"
    />
    <style>
      :root,
      [data-theme="dark"] {
        --bg: #0f1117;
        --surface: #1a1d27;
        --border: #2a2d3a;
        --muted: #8b8fa3;
        --accent: #6c8cff;
        --text: #e4e6f0;
        --thumb-bg: #1a1d27;
      }

      [data-theme="light"] {
        --bg: #f5f6fa;
        --surface: #ffffff;
        --border: #e0e3eb;
        --muted: #7c8299;
        --accent: #4c6ef5;
        --text: #1a1d27;
        --thumb-bg: #ffffff;
      }

      body {
        background: var(--bg);
        color: var(--text);
        font-family:
          -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
        min-height: 100vh;
        overflow-y: scroll;
        transition:
          background-color 0.35s ease,
          color 0.35s ease;
      }

      .no-transition,
      .no-transition * {
        transition: none !important;
      }

      .topbar,
      .slider-group,
      .monitor-card,
      .img-card,
      .search-box,
      .nav-link,
      .time-label,
      .monitor-card .card-hdr,
      .img-card .meta,
      .empty-state,
      .slider-group input[type="range"],
      .img-card .meta .app-name {
        transition:
          background-color 0.35s ease,
          color 0.35s ease,
          border-color 0.35s ease;
      }

      .topbar {
        background: var(--surface);
        border-bottom: 1px solid var(--border);
        padding: 12px 24px;
      }

      .topbar .brand {
        font-weight: 700;
        font-size: 1.1rem;
        color: var(--text);
        letter-spacing: -0.3px;
      }

      .topbar .nav-link {
        color: var(--muted);
        font-size: 0.9rem;
        padding: 6px 16px;
        border-radius: 6px;
        transition: all 0.15s;
      }

      .topbar .nav-link:hover {
        color: var(--text);
      }

      .topbar .nav-link.active {
        color: var(--text);
        background: rgba(128, 128, 128, 0.12);
      }

      .search-box {
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: 8px;
        color: var(--text);
        padding: 8px 14px;
        font-size: 0.9rem;
        width: 260px;
        outline: none;
        transition: border-color 0.15s;
      }

      .search-box:focus {
        border-color: var(--accent);
      }

      .search-box::placeholder {
        color: var(--muted);
      }

      .theme-toggle {
        background: none;
        border: 1px solid var(--border);
        border-radius: 8px;
        color: var(--muted);
        cursor: pointer;
        font-size: 1.1rem;
        padding: 4px 10px;
        line-height: 1;
        margin-left: 10px;
        transition: all 0.15s;
      }

      .theme-toggle:hover {
        color: var(--text);
        border-color: var(--accent);
      }

      /* timeline */
      .timeline-wrap {
        max-width: 96vw;
        margin: 0 auto;
        padding: 28px 20px 40px;
      }

      .slider-group {
        display: flex;
        align-items: center;
        gap: 14px;
        margin-bottom: 24px;
        padding: 16px 20px;
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: 10px;
      }

      .slider-group input[type="range"] {
        flex: 1;
        -webkit-appearance: none;
        appearance: none;
        height: 6px;
        border-radius: 3px;
        background: var(--border);
        outline: none;
      }

      .slider-group input[type="range"]::-webkit-slider-thumb {
        -webkit-appearance: none;
        width: 18px;
        height: 18px;
        border-radius: 50%;
        background: var(--accent);
        cursor: pointer;
        border: 2px solid var(--thumb-bg);
        box-shadow: 0 0 0 2px var(--accent);
      }

      .slider-group .time-label {
        font-size: 0.82rem;
        color: var(--muted);
        white-space: nowrap;
        min-width: 90px;
        text-align: center;
      }

      .slider-group .time-label.current {
        color: var(--text);
        font-weight: 600;
        font-size: 0.95rem;
        min-width: 170px;
      }

      .monitor-row {
        display: flex;
        gap: 16px;
        justify-content: center;
        align-items: flex-start;
      }

      .monitor-card {
        /* 移除 flex: 1，让宽度由图片决定 */
        min-width: 0;
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: 10px;
        overflow: hidden;
      }

      .monitor-card.full {
        max-width: 100%;
      }

      .monitor-card img {
        width: 100%;
        max-width: 100%;
        height: auto;
        display: block;
      }

      .monitor-card .card-hdr {
        padding: 10px 16px;
        border-bottom: 1px solid var(--border);
        font-size: 0.82rem;
        color: var(--muted);
        display: flex;
        align-items: center;
        gap: 8px;
      }

      .monitor-card .card-hdr .mon-badge {
        display: inline-block;
        background: var(--accent);
        color: #fff;
        font-size: 0.7rem;
        padding: 2px 8px;
        border-radius: 10px;
        font-weight: 600;
      }

      .monitor-card img {
        width: 100%;
        max-width: 100%;
        height: auto;
        display: block;
        cursor: pointer;
        transition: opacity 0.15s;
      }

      .monitor-card img:hover {
        opacity: 0.85;
      }

      .empty-state {
        text-align: center;
        padding: 80px 20px;
        color: var(--muted);
      }

      /* search grid */
      .search-wrap {
        max-width: 1200px;
        margin: 0 auto;
        padding: 28px 20px;
      }

      .card-grid {
        display: grid;
        grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
        gap: 16px;
      }

      .img-card {
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: 10px;
        overflow: hidden;
        transition: border-color 0.15s;
      }

      .img-card:hover {
        border-color: var(--accent);
      }

      .img-card .thumb-wrap {
        aspect-ratio: 16 / 10;
        overflow: hidden;
        cursor: pointer;
        background: #000;
      }

      .img-card .thumb-wrap img {
        width: 100%;
        height: 100%;
        object-fit: cover;
        transition: opacity 0.15s;
      }

      .img-card .thumb-wrap img:hover {
        opacity: 0.85;
      }

      .img-card .meta {
        padding: 10px 14px;
        font-size: 0.82rem;
        color: var(--muted);
        display: flex;
        align-items: center;
        gap: 8px;
      }

      .img-card .meta .mon-badge {
        background: var(--accent);
        color: #fff;
        font-size: 0.68rem;
        padding: 1px 7px;
        border-radius: 10px;
        font-weight: 600;
        flex-shrink: 0;
      }

      .img-card .meta .app-name {
        color: var(--text);
        font-weight: 500;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
      }

      /* lightbox */
      .lightbox {
        display: none;
        position: fixed;
        inset: 0;
        background: rgba(0, 0, 0, 0.92);
        z-index: 9999;
        align-items: center;
        justify-content: center;
        cursor: pointer;
      }

      .lightbox.show {
        display: flex;
      }

      .lightbox img {
        max-width: 95vw;
        max-height: 95vh;
        object-fit: contain;
        border-radius: 4px;
      }

      .lightbox .btn-close-lb {
        position: fixed;
        top: 16px;
        right: 20px;
        background: none;
        border: none;
        color: #fff;
        font-size: 2rem;
        cursor: pointer;
        opacity: 0.7;
        z-index: 10000;
      }

      .lightbox .btn-close-lb:hover {
        opacity: 1;
      }
    </style>
  </head>

  <body>
    <div class="topbar d-flex align-items-center justify-content-between">
      <div class="d-flex align-items-center" style="gap: 24px">
        <span class="brand">Recall</span>
        <a href="/" class="nav-link active" id="navTimeline">时间轴</a>
        <a href="/search" class="nav-link" id="navSearch">搜索</a>
      </div>
      <div class="d-flex align-items-center">
        <input
          type="search"
          id="globalSearch"
          class="search-box"
          placeholder="搜索前台应用或窗口标题…"
          title="搜索截图时的前台应用或窗口标题"
        />
        <button class="theme-toggle" id="themeToggle" title="切换主题">
          🌙
        </button>
      </div>
    </div>

    <div class="lightbox" id="lightbox" onclick="closeLightbox()">
      <button class="btn-close-lb" onclick="closeLightbox()">&times;</button>
      <img id="lightboxImg" src="" alt="" />
    </div>

    {% block content %}{% endblock %}

    <script src="https://code.jquery.com/jquery-3.5.1.slim.min.js"></script>
    <script src="https://cdn.jsdelivr.net/npm/bootstrap@4.6.2/dist/js/bootstrap.bundle.min.js"></script>
    <script>
      function openLightbox(src) {
        document.getElementById("lightboxImg").src = src;
        document.getElementById("lightbox").classList.add("show");
      }
      function closeLightbox() {
        document.getElementById("lightbox").classList.remove("show");
      }
      document.addEventListener("keydown", (e) => {
        if (e.key === "Escape") closeLightbox();
      });

      document
        .getElementById("globalSearch")
        .addEventListener("keydown", function (e) {
          if (e.key === "Enter") {
            const q = encodeURIComponent(this.value.trim());
            window.location.href = "/search" + (q ? "?q=" + q : "");
          }
        });

      (function () {
        const path = window.location.pathname;
        document
          .getElementById("navTimeline")
          .classList.toggle("active", path === "/");
        document
          .getElementById("navSearch")
          .classList.toggle("active", path.startsWith("/search"));
      })();

      // 首帧渲染完成后摘掉 no-transition，之后切换才有动画
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          document.documentElement.classList.remove("no-transition");
        });
      });

      // theme toggle
      (function () {
        const html = document.documentElement;
        const btn = document.getElementById("themeToggle");
        const saved = localStorage.getItem("recall-theme") || "dark";
        html.setAttribute("data-theme", saved);
        btn.textContent = saved === "light" ? "☀️" : "🌙";

        btn.addEventListener("click", function () {
          const next =
            html.getAttribute("data-theme") === "dark" ? "light" : "dark";
          html.setAttribute("data-theme", next);
          btn.textContent = next === "light" ? "☀️" : "🌙";
          localStorage.setItem("recall-theme", next);
        });
      })();
    </script>
  </body>
</html>
"""


class StringLoader(BaseLoader):
    def get_source(self, environment, template):
        if template == "base_template":
            return base_template, None, lambda: True
        return None, None, None


app.jinja_env.loader = StringLoader()


@app.route("/")
def timeline():
    snapshots = get_monitor_snapshots()  # DESC
    entries = get_all_entries()          # DESC

    # 每个屏幕的变化事件，按时间戳升序
    monitor_events = {}
    for e in entries:
        monitor_events.setdefault(e.monitor_index, []).append({
            "ts": e.timestamp,
            "app": e.app,
            "title": e.title,
        })
    for mi in monitor_events:
        monitor_events[mi].sort(key=lambda x: x["ts"])

    # 时间轴主轴：monitor_snapshots 升序(旧→新)
    snapshots_asc = [{"ts": s.timestamp, "count": s.monitor_count}
                     for s in sorted(snapshots, key=lambda s: s.timestamp)]

    return render_template_string(
        """
{% extends "base_template" %} {% block content %} {% if snapshots|length > 0 %}
<div class="timeline-wrap">
  <div class="slider-group">
    <span class="time-label"
      >{{ snapshots_asc[0].ts | timestamp_to_human_readable }}</span
    >
    <input
      type="range"
      id="slider"
      min="0"
      max="{{ snapshots_asc|length - 1 }}"
      step="1"
      value="0"
    />
    <span class="time-label current" id="currentLabel"
      >{{ snapshots_asc[-1].ts | timestamp_to_human_readable }}</span
    >
  </div>
  <div class="monitor-row" id="monitorRow"></div>
</div>

<script>
  const snapshots = {{ snapshots_asc|tojson }};      // [{ts, count}, ...] 升序
  const monitorEvents = {{ monitor_events|tojson }}; // {mi: [{ts, app, title}, ...] 升序}
  const slider = document.getElementById('slider');
  const currentLabel = document.getElementById('currentLabel');
  const monitorRow = document.getElementById('monitorRow');

  // 二分查找 monitor mi 上 <= ts 的最近一次变化事件
  function findLatestEvent(mi, ts) {
    const events = monitorEvents[mi];
    if (!events || !events.length) return null;
    let lo = 0, hi = events.length - 1, ans = -1;
    while (lo <= hi) {
      const mid = (lo + hi) >> 1;
      if (events[mid].ts <= ts) { ans = mid; lo = mid + 1; }
      else hi = mid - 1;
    }
    return ans >= 0 ? events[ans] : null;
  }

  function render(snapIndex) {
    const snap = snapshots[snapIndex];
    const ts = snap.ts;
    const count = snap.count;
    currentLabel.textContent = new Date(ts * 1000).toLocaleString();

    for (let mi = 0; mi < monitors.length; mi++) {
      const slot = document.getElementById('slot-' + mi);
      if (!slot) continue;
      if (mi < count) {
        slot.style.display = '';
        slot.classList.toggle('full', count === 1);
        const ev = findLatestEvent(mi, ts);
        if (ev) {
          slot.querySelector('.app-name').textContent = ev.app;
          slot.querySelector('.win-title').textContent = ev.title;
          const img = slot.querySelector('img');
          const imgSrc = '/shots/' + ev.ts + '_' + mi;

          // 如果图片路径改变，重新加载并获取尺寸
          if (img.src !== imgSrc) {
            img.src = imgSrc;
            img.onload = function() {
              // 根据图片实际宽度设置flex-basis
              slot.style.flexBasis = this.naturalWidth + 'px';
              slot.style.flexGrow = '0';
              slot.style.flexShrink = '1';
            };
          }
        } else {
          slot.querySelector('.app-name').textContent = '—';
          slot.querySelector('.win-title').textContent = '';
          slot.querySelector('img').removeAttribute('src');
          slot.style.flexBasis = 'auto';
        }
      } else {
        slot.style.display = 'none';
      }
    }
  }

  // 预建最大屏数的槽位
  let maxCount = 0;
  for (const s of snapshots) if (s.count > maxCount) maxCount = s.count;
  const monitors = Array.from({length: maxCount}, (_, i) => i);

  let slotsHtml = '';
  for (const mi of monitors) {
    slotsHtml +=
      '<div class="monitor-card" id="slot-' + mi + '">' +
        '<div class="card-hdr">' +
          '<span class="mon-badge">屏幕 ' + (mi + 1) + '</span>' +
          '<span class="app-name"></span>' +
          '<span class="win-title" style="margin-left:auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;"></span>' +
        '</div>' +
        '<img onclick="openLightbox(this.src)" title="点击放大">' +
      '</div>';
  }
  monitorRow.innerHTML = slotsHtml;

  // 滑块: 0=最旧, max=最新. 默认停在最新.
  slider.value = slider.max;
  render(slider.max);

  slider.addEventListener('input', function() {
    render(parseInt(this.value));
  });

  // 键盘左右切换: ← 往旧, → 往新
  document.addEventListener('keydown', function(e) {
    if (e.target.tagName === 'INPUT') return;
    if (e.key === 'ArrowLeft')  { slider.value = Math.max(0, parseInt(slider.value) - 1); render(parseInt(slider.value)); }
    if (e.key === 'ArrowRight') { slider.value = Math.min(slider.max, parseInt(slider.value) + 1); render(parseInt(slider.value)); }
  });
</script>
{% else %}
<div class="empty-state">
  <p>还没有截图记录，稍等几秒后刷新。</p>
</div>
{% endif %} {% endblock %}
""",
        snapshots=snapshots_asc,
        snapshots_asc=snapshots_asc,
        monitor_events=monitor_events,
    )


@app.route("/search")
def search():
    q = request.args.get("q", "").strip()
    entries = get_all_entries()

    if q:
        # normalize：去空格/标点 + 小写，让 "HD R" 匹配 "HDR" 这类
        norm = lambda s: re.sub(r'[\s\W]+', '', (s or '')).lower()
        qn = norm(q)
        entries = [
            e for e in entries
            if qn in norm(e.app) or qn in norm(e.title) or qn in norm(e.text)
        ]

    return render_template_string(
        """
{% extends "base_template" %}
{% block content %}
<div class="search-wrap">
  <div class="mb-3 text-muted" style="font-size:0.88rem;">
    搜索的是截图时的前台应用和前台窗口标题，不是每块屏幕各自独立识别的结果。
  </div>
  {% if entries|length > 0 %}
  <div class="card-grid">
    {% for entry in entries %}
    <div class="img-card">
      <div class="thumb-wrap" onclick="openLightbox('/shots/{{ entry.timestamp }}_{{ entry.monitor_index }}')">
        <img src="/shots/{{ entry.timestamp }}_{{ entry.monitor_index }}" loading="lazy" alt="">
      </div>
      <div class="meta">
        <span class="mon-badge">屏{{ entry.monitor_index + 1 }}</span>
        <span class="app-name">{{ entry.app }}</span>
        <span style="margin-left:auto;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">{{ entry.title[:40] }}</span>
      </div>
    </div>
    {% endfor %}
  </div>
  {% else %}
  <div class="empty-state">
    <p>{{ "没有匹配的截图" if request.args.get("q") else "还没有截图记录" }}</p>
  </div>
  {% endif %}
</div>
{% endblock %}
""",
        entries=entries,
    )


@app.route("/shots/<name>")
def serve_image(name):
    # name 是不带扩展名的 key（{ts}_{mi}）：优先返回 AVIF，找不到回退历史 WebP
    for ext in ("avif", "webp"):
        candidate = f"{name}.{ext}"
        if os.path.isfile(os.path.join(screenshots_path, candidate)):
            return send_from_directory(screenshots_path, candidate)
    abort(404)


if __name__ == "__main__":
    import sys
    import os
    from datetime import datetime
    
    # 创建 logs 文件夹
    logs_folder = os.path.join(appdata_folder, "logs")
    if not os.path.exists(logs_folder):
        os.makedirs(logs_folder)
    
    # 自定义输出类，每行前面加时间戳
    class TimestampedWriter:
        def __init__(self, file):
            self.file = file
            self.newline = True
            
        def write(self, message):
            # 处理字节类型
            if isinstance(message, bytes):
                message = message.decode('utf-8', errors='replace')
            
            if message.strip():  # 只有非空消息才加时间戳
                if self.newline:
                    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                    self.file.write(f"[{timestamp}] {message}")
                    self.newline = message.endswith('\n')
                else:
                    self.file.write(message)
                    self.newline = message.endswith('\n')
                self.file.flush()
            elif message == '\n':
                self.file.write(message)
                self.newline = True
                self.file.flush()
                
        def flush(self):
            self.file.flush()
    
    # 重定向所有输出到日志文件
    log_file_path = os.path.join(logs_folder, f"recall_{datetime.now().strftime('%Y%m%d')}.log")
    log_file = open(log_file_path, 'a', encoding='utf-8')
    
    sys.stdout = TimestampedWriter(log_file)
    sys.stderr = TimestampedWriter(log_file)
    
    print(f"{'='*50}")
    print(f"Recall started")
    print(f"{'='*50}")
    
    create_db()
    
    # 清理孤立的数据库记录（文件不存在的记录）
    cleanup_orphaned_entries(screenshots_path)

    print(f"Appdata folder: {appdata_folder}")
    print(f"Log file: {log_file_path}")

    # Start the thread to record screenshots
    t = Thread(target=record_screenshots_thread)
    t.start()

    app.run(port=8082)
