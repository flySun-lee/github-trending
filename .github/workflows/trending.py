"""GitHub Trending 每日 Top10 -> 飞书群机器人  (v6)

主数据源：trending 页面 HTML（今日新增 star、语言、简介从 API 补足）
兜底：GitHub 官方搜索 API
"""
import os
import re
import datetime
import requests

TRENDING_URL = "https://github.com/trending?since=daily"
HEADERS = {"User-Agent": "Mozilla/5.0 (trending-bot)"}
API_URL = "https://api.github.com/search/repositories"
REPO_URL = "https://api.github.com/repos/"
TODAY = datetime.date.today().isoformat()

assert "v6" in __doc__


def _pick(block, pattern, default="—"):
    m = re.search(pattern, block, re.I)
    return m.group(1).strip() if m else default


def fetch_by_html(html):
    """主策略：解析 trending 页面，每个仓库一个 <article> 块。"""
    repos = []
    blocks = re.findall(r'<article[^>]*>(.*?)</article>', html, re.S)
    for block in blocks[:10]:
        name = _pick(block, r'<a[^>]+href="(/[^"/]+/[^"/]+)"')
        if not name or name in ("/search", "/trending"):
            continue
        repo = name.strip("/")
        repos.append({
            "repo": repo,
            "repo_url": "https://github.com/" + repo,
            "stars": _pick(block, r'/stargazers"[^>]*>\s*([\d.,kKm]+)'),
            "today": _pick(block, r'([\d.,kKm]+)\s*(?:</span>\s*)*stars today', ""),
            "lang": _pick(block, r'itemprop="programmingLanguage">([^<]+)'),
            "desc": "",
        })
    return repos


def enrich_descriptions(repos):
    """为每个仓库批量抓取项目简介（GitHub repos API，不改动主数据源）。"""
    for r in repos:
        if r["desc"]:
            continue
        try:
            resp = requests.get(
                REPO_URL + r["repo"],
                headers={**HEADERS, "Accept": "application/vnd.github+json"},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            r["desc"] = (data.get("description") or "").strip() or "（暂无简介）"
        except Exception as e:
            r["desc"] = f"（简介获取失败: {type(e).__name__}）"
    return repos


def fetch_by_api():
    """兜底：官方搜索 API，周内新建、star>1000 的仓库。"""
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
        repos.append({
            "repo": it["full_name"],
            "repo_url": it["html_url"],
            "stars": f"{it['stargazers_count']:,}",
            "today": "",
            "lang": it.get("language") or "—",
            "desc": (it.get("description") or "").strip() or "（暂无简介）",
        })
    return repos


def fetch_top10():
    try:
        resp = requests.get(TRENDING_URL, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        repos = fetch_by_html(resp.text)
        if repos:
            repos = enrich_descriptions(repos)
            print(f"数据源: html（{TODAY}，解析到 {len(repos)} 个，简介已补抓）")
            return repos
        print(f"HTML 解析失败：整页只找到 {len(repos)} 个仓库块")
    except Exception as e:
        print("HTML 失败:", repr(e))

    try:
        repos = fetch_by_api()
        if repos:
            print(f"数据源: api（{TODAY}兜底）")
            return repos
    except Exception as e:
        print("API 失败:", repr(e))
    return []


def build_card(repos):
    """生成飞书富文本卡片：仓库名链接 + 简介 + star/语言。"""
    elements = []
    for i, r in enumerate(repos, 1):
        today = f"（今日+{r['today']}）" if r["today"] else ""
        line = (
            f"**{i}. [{r['repo']}]({r['repo_url']})**\n"
            f"{r['stars']}★ {today} · 语言：{r['lang']}\n"
            f"{r['desc']}"
        )
        elements.append({"tag": "div", "text": {"tag": "lark_md", "content": line}})
        if i < len(repos):
            elements.append({"tag": "hr"})
    return {
        "msg_type": "interactive",
        "card": {
            "header": {
                "title": {"tag": "plain_text", "content": f"🚀 GitHub Trending Top10（{TODAY}）"},
                "template": "blue",
            },
            "elements": elements,
        },
    }


def push_to_feishu(payload):
    webhook = os.environ.get("FEISHU_WEBHOOK")
    if not webhook:
        raise SystemExit("缺少环境变量 FEISHU_WEBHOOK")
    resp = requests.post(webhook, json=payload, timeout=15)
    resp.raise_for_status()
    return resp.json()


def main():
    repos = fetch_top10()
    if not repos:
        raise SystemExit("数据源全部失败：没有取到任何仓库")
    for r in repos:
        print(r)
    print("飞书返回:", push_to_feishu(build_card(repos)))


if __name__ == "__main__":
    main()
