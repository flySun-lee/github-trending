"""每天抓取 GitHub Trending Top10，推送到飞书群机器人。"""
import os
import re
import requests

TRENDING_URL = "https://github.com/trending?since=daily"
HEADERS = {"User-Agent": "Mozilla/5.0 (trending-bot)"}


def fetch_top10():
    resp = requests.get(TRENDING_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    html = resp.text

    # 每个 trending 仓库都在 <article class="Box-row"> 里
    blocks = re.findall(
        r'<article class="Box-row">(.*?)</article>', html, re.S
    )

    repos = []
    for block in blocks[:10]:
        # 仓库名：第一个 h2 里的链接，形如 "/owner/repo"
        name_match = re.search(
            r'<h2 class="d-inline-block">(.*?)</h2>', block, re.S
        )
        if not name_match:
            continue
        link_match = re.search(r'href="(/[^"]+)"', name_match.group(1))
        if not link_match:
            continue
        repo = link_match.group(1).strip("/")

        # 语言：span class="color-fg-default text-bold mr-1" 里的文字
        lang_match = re.search(
            r'<span itemprop="programmingLanguage">(.*?)</span>', block
        )
        lang = lang_match.group(1) if lang_match else "—"

        # star 数：class="text-small" 的 Link 里形如 "1.2k" 的数字
        star_match = re.search(
            r'href="%s/stargazers"[^>]*>\s*([0-9.kKMm+]+)\s*</a>'
            % re.escape(repo),
            block,
        )
        stars = star_match.group(1) if star_match else "—"

        today_match = re.search(r'([0-9.kKMm+]+)\s*</span>\s*stars\s*today', block)
        today = today_match.group(1) if today_match else "—"

        repos.append((repo, lang, stars, today))

    return repos


def build_message(repos):
    today = repos and "今天" or ""
    lines = [f"🚀 GitHub Trending 每日 Top10（{today}）"]
    for i, (repo, lang, stars, today_add) in enumerate(repos, 1):
        lines.append(f"{i:2d}. {repo}  {stars}★(今日+{today_add})  {lang}")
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
        raise SystemExit("没有解析到 trending 数据")
    text = build_message(repos)
    print(text)
    result = push_to_feishu(text)
    print("飞书返回:", result)


if __name__ == "__main__":
    main()
