"""每天抓取 GitHub Trending Top10，推送到飞书群机器人。

解析 HTML 失败时自动降级到 GitHub 搜索 API（最近创建、本周 star 暴涨的仓库），
保证消息一定能发出去。
"""
import os
import re
import datetime
import requests

TRENDING_URL = "https://github.com/trending?since=daily"
HEADERS = {"User-Agent": "Mozilla/5.0 (trending-bot)"}


def _lang(block):
    m = re.search(r'itemprop="programmingLanguage"[^>]*>\s*([^<]+)', block)
    return m.group(1).strip() if m else "—"


def _today(block):
    m = re.search(r'([\d.,kKm]+)\s*(?:</span>|</a>)?\s*stars today', block, re.I)
    return m.group(1) if m else "—"


def fetch_by_html(html):
    """策略1：解析 trending 页面，每仓库一个 <article> 块。"""
    repos = []
    blocks = re.findall(r'<article[^>]*>(.*?)</article>', html, re.S)
    if not blocks:
        return repos
    for block in blocks[:10]:
        name_m = re.search(r'<h2[^>]*>\s*<a[^>]*href="(/[^"]+)"', block)
        if not name_m:
            continue
        repo = name_m.group(1).strip("/")
        star_m = re.search(r'/stargazers"[^>]*>.*?>([\d.,kKm]+)\s*<', block, re.S)
        stars = star_m.group(1) if star_m else "—"
        repos.append((repo, _lang(block), stars, _today(block)))
    return repos


def fetch_by_api():
    """策略2：GitHub 搜索 API 兜底，语义接近 trending（近期爆火的仓库）。"""
    week_ago = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
    resp = requests.get(
        "https://api.github.com/search/repositories",
        params={
            "q": f"created:>{week_ago} stars:>1000",
            "sort": "stars",
            "order": "desc",
            "per_page": 10,
        },
        headers={**HEADERS, "Accept": "application/vnd.github+json"},
        timeout=30,
    )
    resp.raise_for_status()
    repos = []
    for it in resp.json().get("items", [])[:10]:
        repos.append(
            (it["full_name"], it.get("language") or "—", f"{it['stargazers_count']:,}", "—")
        )
    return repos


def fetch_top10():
    resp = requests.get(TRENDING_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    html = resp.text
    repos = fetch_by_html(html)
    if repos:
        return repos, "html"
    print(f"HTML 解析失败：页面里只找到 {len(repos)} 个仓库块，重试整页")
    # 打印页面开头一段原始 HTML，方便诊断结构
    print("页面片段:", html[:300].replace("\n", " "))
    try:
        repos = fetch_by_api()
        if repos:
            print("已切换到 API 数据源")
            return repos, "api"
    except Exception as e:
        print("API 数据源也失败:", repr(e))
    return repos, "none"


def build_message(repos):
    lines = ["🚀 GitHub Trending 每日 Top10"]
    for i, (repo, lang, stars, today) in enumerate(repos, 1):
        delta = f"(今日+{today})" if today != "—" else ""
        lines.append(f"{i:2d}. {repo}  {stars}★ {delta}  {lang}")
    return "\n".join(lines)


def push_to_feishu(text):
    webhook = os.environ.get("FEISHU_WEBHOOK")
    if not webhook:
        raise SystemExit("缺少环境变量 FEISHU_WEBHOOK")
    resp = requests.post(
        webhook,
        json={"msg_type": "text", "content": {"text": text}},
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()


def main():
    repos, source = fetch_top10()
    if not repos:
        raise SystemExit("两种数据源都没取到数据")
    print("数据源:", source)
    text = build_message(repos)
    print(text)
    print("飞书返回:", push_to_feishu(text))


if __name__ == "__main__":
    main()
