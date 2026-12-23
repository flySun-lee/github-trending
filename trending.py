"""GitHub Trending 每日 Top10 -> 飞书群机器人  (v4)

主数据源：GitHub 官方搜索 API（稳定，不依赖网页结构）
兜底：trending 页面 HTML 解析
"""
import os
import re
import datetime
import requests

TRENDING_URL = "https://github.com/trending?since=daily"
HEADERS = {"User-Agent": "Mozilla/5.0 (trending-bot)"}
API_URL = "https://api.github.com/search/repositories"
TODAY = datetime.date.today().isoformat()

# 一行版本标记，仓库里能看到 v4 就说明是新代码
assert "v4" in __doc__


def fetch_by_api():
    """主策略：官方搜索 API，找一周内创建、star 超过 1000 的仓库，按 star 排序。"""
    week_ago = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
    resp = requests.get(
        API_URL,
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
            (it["full_name"], it.get("language") or "—",
             f"{it['stargazers_count']:,}", "—")
        )
    return repos


def fetch_by_html(html):
    """兜底：解析 trending 页面。"""
    repos = []
    blocks = re.findall(r'<article[^>]*>(.*?)</article>', html, re.S)
    for block in blocks[:10]:
        name_m = re.search(r'<h2[^>]*>\s*<a[^>]*href="(/[^"]+)"', block)
        if not name_m:
            continue
        repo = name_m.group(1).strip("/")
        star_m = re.search(r'/stargazers"[^>]*>.*?>([\d.,kKm]+)\s*<', block, re.S)
        lang_m = re.search(r'itemprop="programmingLanguage"[^>]*>\s*([^<]+)', block)
        today_m = re.search(r'([\d.,kKm]+)\s*(?:</span>|</a>)?\s*stars today', block, re.I)
        repos.append((
            repo,
            lang_m.group(1).strip() if lang_m else "—",
            star_m.group(1) if star_m else "—",
            today_m.group(1) if today_m else "—",
        ))
    return repos


def fetch_top10():
    # 主策略：API
    try:
        repos = fetch_by_api()
        if repos:
            print(f"数据源: api（{TODAY}，周内新建高星仓库）")
            return repos
        print("API 返回空列表")
    except Exception as e:
        print("API 失败:", repr(e))

    # 兜底：HTML
    try:
        resp = requests.get(TRENDING_URL, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        repos = fetch_by_html(resp.text)
        if repos:
            print(f"数据源: html（trending 页面，解析到 {len(repos)} 个）")
            return repos
        print(f"HTML 解析失败：整页只找到 {len(repos)} 个仓库块")
        print("页面片段:", resp.text[:200].replace("\n", " "))
    except Exception as e:
        print("HTML 失败:", repr(e))

    return []


def build_message(repos):
    lines = ["🚀 GitHub Trending 每日 Top10"]
    for i, (repo, lang, stars, today) in enumerate(repos, 1):
        delta = f"（今日+{today}）" if today != "—" else ""
        lines.append(f"{i:2d}. {repo}  {stars}★{delta}  {lang}")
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
    repos = fetch_top10()
    if not repos:
        raise SystemExit("数据源全部失败：没有取到任何仓库")
    print(build_message(repos))
    print("飞书返回:", push_to_feishu(build_message(repos)))


if __name__ == "__main__":
    main()
