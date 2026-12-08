# 部署说明

仓库：`brightfuture-elaine/ozon-blue-ocean-monitor`

## 自动运行

- 每天北京时间 06:00（UTC 22:00，莫斯科 01:00）由 GitHub Actions 自动采集、分析并更新数据。
- 也可在仓库 Actions 页面手动点击 **Run workflow**，选择 `demo` 或 `full`。
- 定时任务配置在 `.github/workflows/monitor.yml`，cron 表达式为 `0 22 * * *`。

## GitHub Pages

- Source 选择 **Deploy from a branch** → **`gh-pages`** 分支 → **/ (root)**。
- 访问地址：`https://brightfuture-elaine.github.io/ozon-blue-ocean-monitor/`
- `gh-pages` 分支由 Actions 自动把 `dashboard/` 目录发布为站点根目录。
- 看板会自动读取同目录下的 `data.json` 和 `daily-picks.json`，无需再手动配置远程数据源。

## 本地运行

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
python3 run.py --demo   # 演示数据
python3 run.py          # 正式采集
python3 serve.py        # 本地预览 http://localhost:8080
```

> 本地首次运行 `--demo` 前若缺目录，先执行 `mkdir -p data/history data/analysis_history`。
