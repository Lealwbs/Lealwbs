#!/usr/bin/env python3
"""Fetch GitHub/WakaTime data and generate profile/hero-*.svg, profile/readme-*.svg,
PROFILE.md and llms.txt. The drawing itself (stack, Pac-Man, Activity, WakaTime donut) lives in card.py."""

from __future__ import annotations

import datetime as dt
import http.client
import json
import os
import pathlib
import subprocess
import sys
import urllib.error
import urllib.request
from typing import Any

from card import render_card_svg, render_hero_svg


ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "profile"
OWNER = os.environ.get("GITHUB_REPOSITORY_OWNER", "Lealwbs")
BRT = dt.timezone(dt.timedelta(hours=-3))

# Filter WakaTime noise so only true programming / query / systems languages show prominently
EXCLUDED_WAKA_LANGS = {
    "other",
    "markdown",
    "text",
    "json",
    "json with comments",
    "git config",
    "git",
    "image (png)",
    "image (jpeg)",
    "image (svg)",
    "csv",
    "tsv",
    "ini",
    "toml",
    "yaml",
    "xml",
    "batchfile",
    "dockerfile",
    "docker",
    "makefile",
    "plantuml",
    "restructuredtext",
    "tsconfig",
    "java properties",
    "powershell",
    "tex",
    "latex",
    "standard ml",
}

EXCLUDED_WAKA_EDITORS = {
    "chrome",
    "google chrome",
    "firefox",
    "microsoft edge",
    "edge",
    "safari",
    "brave",
    "opera",
}

EDITOR_COLORS: dict[str, str] = {
    "Antigravity IDE": "#9B72CB",
    "Antigravity Desktop": "#22B8CF",
    "Antigravity": "#9B72CB",
    "VS Code": "#0086E6",
    "Visual Studio": "#854CC7",
    "Copilot CLI": "#3FB950",
    "Copilot": "#8957E5",
    "Codex Vscode": "#10A37F",
    "Codex": "#10A37F",
    "Eclipse": "#F7941E",
    "Cursor": "#22D3EE",
    "Neovim": "#57A143",
    "Vim": "#57A143",
    "IntelliJ IDEA": "#FE315D",
    "PyCharm": "#21D789",
    "Jupyter": "#F37626",
    "JupyterLab": "#F37626",
    "Android Studio": "#3DDC84",
    "Xcode": "#147EFB",
    "SAP GUI": "#008FD3",
}


def get_github_token() -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token.strip()
    return subprocess.check_output(["gh", "auth", "token"], text=True).strip()


def graphql_request(query: str, variables: dict[str, Any], token: str) -> dict[str, Any]:
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Lealwbs-Unified-Readme",
        },
        method="POST",
    )
    import time
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            last_err = e
            if e.code in (502, 503, 504) and attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
            raise
        except (http.client.HTTPException, urllib.error.URLError, ConnectionError, TimeoutError, json.JSONDecodeError) as e:
            # Response cut off or connection dropped halfway: transient, so try again.
            last_err = e
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    else:
        assert last_err is not None
        raise last_err
    if "errors" in body:
        raise RuntimeError(f"GitHub GraphQL error: {body['errors']}")
    return body["data"]


def build_github_query(start_year: int, end_year: int) -> str:
    year_blocks = "\n".join(
        f'    y{y}: contributionsCollection(from: "{y}-01-01T00:00:00Z", to: "{y}-12-31T23:59:59Z") '
        "{ contributionCalendar { totalContributions weeks { contributionDays { contributionCount date } } } "
        "repositoryContributions(first: 100) { nodes { occurredAt } } }"
        for y in range(start_year, end_year + 1)
    )
    return f"""
query($login: String!) {{
  user(login: $login) {{
    createdAt
    followers {{ totalCount }}
    pullRequests(first: 1) {{ totalCount }}
    issues(first: 1) {{ totalCount }}
{year_blocks}
    contributionsCollection {{
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {{
        totalContributions
        weeks {{
          contributionDays {{
            contributionCount
            contributionLevel
            date
            weekday
          }}
        }}
      }}
    }}
    contributedRepos: repositories(
      first: 20
      ownerAffiliations: [OWNER, COLLABORATOR]
      privacy: PUBLIC
      orderBy: {{field: PUSHED_AT, direction: DESC}}
    ) {{
      nodes {{
        name
        nameWithOwner
        isPrivate
        description
        stargazerCount
        forkCount
        pushedAt
        primaryLanguage {{ name color }}
        defaultBranchRef {{
          target {{
            ... on Commit {{
              history(first: 25) {{
                nodes {{
                  committedDate
                  messageHeadline
                  author {{ user {{ login }} }}
                }}
              }}
            }}
          }}
        }}
      }}
    }}
    repositories(
      first: 80
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
      orderBy: {{field: PUSHED_AT, direction: DESC}}
    ) {{
      totalCount
      nodes {{
        name
        description
        stargazerCount
        forkCount
        pushedAt
        primaryLanguage {{ name color }}
        languages(first: 10, orderBy: {{field: SIZE, direction: DESC}}) {{
          edges {{
            size
            node {{ name color }}
          }}
        }}
        defaultBranchRef {{
          target {{
            ... on Commit {{
              history(first: 100) {{
                nodes {{
                  committedDate
                  messageHeadline
                  author {{ user {{ login }} }}
                }}
              }}
            }}
          }}
        }}
      }}
    }}
  }}
}}
"""


def truncate(text: str, max_len: int) -> str:
    clean = " ".join(text.split())
    return clean if len(clean) <= max_len else clean[: max_len - 1].rstrip() + "…"


def fmt_num(n: int) -> str:
    return f"{n:,}"


def fmt_dur(seconds: float) -> str:
    mins_total = int(round(seconds / 60.0))
    if mins_total < 1:
        return "1m"
    hrs, mins = divmod(mins_total, 60)
    if hrs == 0:
        return f"{mins}m"
    if mins == 0:
        return f"{hrs}h"
    return f"{hrs}h {mins}m"


def shift_repo_creations_to_brt(days: dict[str, int], created_at: list[str]) -> dict[str, int]:
    """Move repository creations from their UTC day to the Brasilia day.

    The API buckets commits, issues and PRs in local time but repository creations in UTC,
    so a repo created after 21h BRT lands on the next day and can break the streak.
    """
    fixed = dict(days)
    for iso in created_at:
        ts = dt.datetime.fromisoformat(iso.replace("Z", "+00:00"))
        utc_day = ts.astimezone(dt.timezone.utc).strftime("%Y-%m-%d")
        brt_day = ts.astimezone(BRT).strftime("%Y-%m-%d")
        if utc_day != brt_day and fixed.get(utc_day, 0) > 0 and brt_day in fixed:
            fixed[utc_day] -= 1
            fixed[brt_day] += 1
    return fixed


def fetch_github_metrics(login: str, token: str) -> dict[str, Any]:
    meta = graphql_request(
        "query($login: String!) { user(login: $login) { createdAt } }",
        {"login": login},
        token,
    )
    start_year = int(meta["user"]["createdAt"][:4])
    end_year = dt.datetime.now(dt.timezone.utc).year
    data = graphql_request(build_github_query(start_year, end_year), {"login": login}, token)
    u = data["user"]

    all_days: dict[str, int] = {}
    all_time_contributions = 0
    repo_creations: list[str] = []
    for y in range(start_year, end_year + 1):
        cal_y = u[f"y{y}"]["contributionCalendar"]
        all_time_contributions += cal_y["totalContributions"]
        repo_creations += [n["occurredAt"] for n in u[f"y{y}"]["repositoryContributions"]["nodes"] if n]
        for w in cal_y["weeks"]:
            for d in w["contributionDays"]:
                all_days[d["date"]] = d["contributionCount"]

    all_days = shift_repo_creations_to_brt(all_days, repo_creations)

    dates_sorted = sorted(all_days.keys())
    longest_streak = run = 0
    for d in dates_sorted:
        if all_days[d] > 0:
            run += 1
            longest_streak = max(longest_streak, run)
        else:
            run = 0

    today_brt = dt.datetime.now(BRT).strftime("%Y-%m-%d")
    past_dates = [d for d in dates_sorted if d <= today_brt]
    current_streak = 0
    if past_dates:
        idx = len(past_dates) - 1
        if all_days[past_dates[idx]] == 0 and idx > 0 and all_days[past_dates[idx - 1]] > 0:
            idx -= 1
        while idx >= 0 and all_days[past_dates[idx]] > 0:
            current_streak += 1
            idx -= 1

    cc = u["contributionsCollection"]
    cal_1y = cc["contributionCalendar"]
    for w in cal_1y["weeks"]:
        for d in w["contributionDays"]:
            d["contributionCount"] = all_days.get(d["date"], d["contributionCount"])
    days_1y = [d for w in cal_1y["weeks"] for d in w["contributionDays"]]
    days_1y.sort(key=lambda d: d["date"])
    last_30 = days_1y[-30:] if len(days_1y) >= 30 else days_1y

    repo_commit_map: dict[str, tuple[dt.datetime, dict[str, Any]]] = {}
    lang_sizes: dict[str, dict[str, Any]] = {}
    total_stars = 0

    for r in u["repositories"]["nodes"]:
        total_stars += int(r.get("stargazerCount") or 0)
        for edge in r["languages"]["edges"]:
            name = edge["node"]["name"]
            color = edge["node"]["color"] or "#8ab4f8"
            if name not in lang_sizes:
                lang_sizes[name] = {"size": 0, "color": color}
            lang_sizes[name]["size"] += edge["size"]

        ref = r.get("defaultBranchRef")
        latest_user_commit: dt.datetime | None = None
        latest_any_commit: dt.datetime | None = None
        if ref and ref.get("target"):
            for c in ref["target"]["history"]["nodes"]:
                ts_utc = dt.datetime.fromisoformat(c["committedDate"].replace("Z", "+00:00"))
                if latest_any_commit is None or ts_utc > latest_any_commit:
                    latest_any_commit = ts_utc
                au = (c.get("author") or {}).get("user")
                if au and au.get("login", "").lower() != login.lower():
                    continue
                msg = (c.get("messageHeadline") or "").lower()
                if "[skip ci]" not in msg and (latest_user_commit is None or ts_utc > latest_user_commit):
                    latest_user_commit = ts_utc

        if r["name"].lower() != login.lower():
            commit_ts = latest_user_commit or latest_any_commit
            if commit_ts is None and r.get("pushedAt"):
                commit_ts = dt.datetime.fromisoformat(r["pushedAt"].replace("Z", "+00:00"))
            if commit_ts is not None:
                pl = r.get("primaryLanguage") or {}
                lang_lbl = pl.get("name") or "Docs"
                raw_desc = (r.get("description") or "").strip()
                desc_txt = truncate(raw_desc, 52) if raw_desc else f"{lang_lbl} project · active development"
                repo_commit_map[r["name"].lower()] = (
                    commit_ts,
                    {
                        "name": r["name"],
                        "description": desc_txt,
                        "language": lang_lbl,
                        "color": pl.get("color") or "#9aa0a6",
                        "stars": int(r.get("stargazerCount") or 0),
                        "forks": int(r.get("forkCount") or 0),
                        "commit_date": commit_ts.astimezone(BRT).strftime("%d/%m"),
                    },
                )

    for r in (u.get("contributedRepos") or {}).get("nodes", []):
        if r.get("isPrivate") or r["name"].lower() == login.lower():
            continue
        key = r["name"].lower()
        if key in repo_commit_map:
            continue
        ref = r.get("defaultBranchRef")
        latest_user_commit = None
        if ref and ref.get("target"):
            for c in ref["target"]["history"]["nodes"]:
                au = (c.get("author") or {}).get("user")
                if not au or au.get("login", "").lower() != login.lower():
                    continue
                ts_utc = dt.datetime.fromisoformat(c["committedDate"].replace("Z", "+00:00"))
                if latest_user_commit is None or ts_utc > latest_user_commit:
                    latest_user_commit = ts_utc
        if latest_user_commit is not None:
            pl = r.get("primaryLanguage") or {}
            lang_lbl = pl.get("name") or "Docs"
            raw_desc = (r.get("description") or "").strip()
            desc_txt = truncate(raw_desc, 52) if raw_desc else f"{r['nameWithOwner']} · public repository"
            repo_commit_map[key] = (
                latest_user_commit,
                {
                    "name": r["name"],
                    "description": desc_txt,
                    "language": lang_lbl,
                    "color": pl.get("color") or "#9aa0a6",
                    "stars": int(r.get("stargazerCount") or 0),
                    "forks": int(r.get("forkCount") or 0),
                    "commit_date": latest_user_commit.astimezone(BRT).strftime("%d/%m"),
                },
            )

    repo_commit_candidates = sorted(repo_commit_map.values(), key=lambda item: item[0], reverse=True)
    recent_repos = [item[1] for item in repo_commit_candidates[:3]]
    latest_commit_label = ""
    if repo_commit_candidates:
        latest_brt_date = repo_commit_candidates[0][0].astimezone(BRT).date()
        today_brt_date = dt.datetime.now(BRT).date()
        delta_days = max(0, (today_brt_date - latest_brt_date).days)
        if delta_days == 0:
            latest_commit_label = "Today"
        elif delta_days == 1:
            latest_commit_label = "1 day ago"
        else:
            latest_commit_label = f"{delta_days} days ago"

    total_bytes = sum(v["size"] for v in lang_sizes.values()) or 1
    top_gh_langs = sorted(
        (
            {"name": k, "pct": (v["size"] / total_bytes) * 100.0, "color": v["color"]}
            for k, v in lang_sizes.items()
        ),
        key=lambda x: -x["pct"],
    )[:4]

    total_commits_1y = cc["totalCommitContributions"] + cc["restrictedContributionsCount"]
    total_30d = sum(d["contributionCount"] for d in last_30)
    active_30d = sum(1 for d in last_30 if d["contributionCount"] > 0)

    return {
        "all_time_contributions": all_time_contributions,
        "commits_1y": total_commits_1y,
        "current_streak": current_streak,
        "longest_streak": longest_streak,
        "public_repos": u["repositories"]["totalCount"],
        "pull_requests": u["pullRequests"]["totalCount"],
        "issues": u["issues"]["totalCount"],
        "followers": u["followers"]["totalCount"],
        "total_stars": total_stars,
        "top_gh_langs": top_gh_langs,
        "weeks_1y": cal_1y["weeks"],
        "last_30": last_30,
        "total_30d": total_30d,
        "active_30d": active_30d,
        "avg_30d": total_30d / max(len(last_30), 1),
        "recent_repos": recent_repos,
        "latest_commit_label": latest_commit_label,
        "synced_date": dt.datetime.now(BRT).strftime("%d/%m/%Y"),
    }


def fmt_ddmm(iso_date: str) -> str:
    parts = iso_date.strip().split("-")
    if len(parts) == 3:
        return f"{parts[2][:2]}/{parts[1]}"
    return iso_date


def _fetch_waka_stats(slug: str, headers: dict[str, str]) -> dict[str, Any] | None:
    req = urllib.request.Request(f"https://wakatime.com/api/v1/users/current/stats/{slug}", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8")).get("data", {})
    except (http.client.HTTPException, urllib.error.URLError, ConnectionError, TimeoutError, json.JSONDecodeError):
        return None


def fetch_wakatime_metrics(api_key: str) -> dict[str, Any] | None:
    api_key = api_key.strip()
    if not api_key:
        return None
    headers = {"User-Agent": "Lealwbs-Unified-Readme"}
    if api_key.startswith("waka_tok_") or not api_key.startswith("waka_"):
        headers["Authorization"] = f"Bearer {api_key}"
    else:
        return None

    selected: dict[str, Any] | None = None
    range_label = "All time"
    for slug, label in (("all_time", "All time"), ("last_year", "Last year"), ("last_30_days", "Last 30 days"), ("last_7_days", "Last 7 days")):
        data = _fetch_waka_stats(slug, headers)
        if data and data.get("languages"):
            selected = data
            range_label = label
            break

    if not selected:
        return None

    # The all-time average is dragged down by the early months, so prefer the last 30 days.
    recent = _fetch_waka_stats("last_30_days", headers) or {}
    daily_avg_sec, daily_avg_label = 0.0, ""
    for stats, label in ((recent, "30d"), (selected, range_label.lower())):
        daily_avg_sec = float(stats.get("daily_average_including_other_language") or stats.get("daily_average") or 0)
        daily_avg_label = label
        if daily_avg_sec > 0:
            break
    best_day = selected.get("best_day") or {}
    return {
        "range_label": range_label,
        "total_sec": float(selected.get("total_seconds_including_other_language") or selected.get("total_seconds") or 0),
        "total_text": selected.get("human_readable_total_including_other_language") or selected.get("human_readable_total") or "",
        "timezone": selected.get("timezone") or "America/Sao_Paulo",
        "daily_avg_label": daily_avg_label,
        "daily_avg_sec": daily_avg_sec,
        "best_day": {
            "date": fmt_ddmm(best_day.get("date") or ""),
            "text": best_day.get("text") or "",
            "total_seconds": float(best_day.get("total_seconds") or 0),
        },
        "categories": sorted((selected.get("categories") or []), key=lambda x: -(x.get("total_seconds") or 0)),
        "languages": sorted((selected.get("languages") or []), key=lambda x: -(x.get("total_seconds") or 0)),
        "editors": _filter_waka_editors(selected.get("editors") or []),
        "operating_systems": sorted((selected.get("operating_systems") or []), key=lambda x: -(x.get("total_seconds") or 0))[:2],
    }


def _filter_waka_editors(editors: list[dict[str, Any]]) -> list[dict[str, Any]]:
    filtered = sorted(
        [
            e for e in editors
            if (e.get("total_seconds") or 0) > 0
            and e.get("name", "").strip().lower() not in EXCLUDED_WAKA_EDITORS
        ],
        key=lambda x: -(x.get("total_seconds") or 0),
    )[:7]
    total_sec = sum(float(e.get("total_seconds") or 0) for e in filtered) or 1.0
    out = []
    for e in filtered:
        sec = float(e.get("total_seconds") or 0)
        item = dict(e)
        item["percent"] = (sec / total_sec) * 100.0
        out.append(item)
    return out


def filter_coding_languages(langs: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], float]:
    filtered = [
        l for l in langs
        if l.get("name", "").strip().lower() not in EXCLUDED_WAKA_LANGS and (l.get("total_seconds") or 0) >= 60
    ]
    if not filtered:
        filtered = langs[:7]
    coding_total_sec = sum(float(l.get("total_seconds") or 0) for l in filtered) or 1.0
    out = []
    for l in filtered[:7]:
        sec = float(l.get("total_seconds") or 0)
        out.append({
            "name": l["name"],
            "total_seconds": sec,
            "coding_pct": (sec / coding_total_sec) * 100.0,
        })
    return out, coding_total_sec


def _http_json(url: str, data: bytes | None = None, headers: dict[str, str] | None = None, timeout: int = 12) -> Any:
    hdrs = {"User-Agent": "Lealwbs-Unified-Readme/1.0"}
    if headers:
        hdrs.update(headers)
    req = urllib.request.Request(url, data=data, headers=hdrs)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_platform_metrics() -> list[dict[str, Any]]:
    platforms: list[dict[str, Any]] = []

    # 1. Hugging Face (Lealwbs)
    try:
        hf = _http_json("https://huggingface.co/api/users/Lealwbs/overview")
        models = int(hf.get("numModels") or 0)
        datasets = int(hf.get("numDatasets") or 0)
        spaces = int(hf.get("numSpaces") or 0)
        total_hf = models + datasets + spaces
        if total_hf > 0:
            platforms.append({
                "key": "huggingface",
                "name": "Hugging Face",
                "handle": "@Lealwbs",
                "hero_val": str(total_hf),
                "hero_unit": "artifacts",
                "right_meta": f"{int(hf.get('numLikes') or 0)} likes",
                "sub_text": f"{models} models · {datasets} datasets · {spaces} spaces",
                "dot_color": "#FFD21E",
            })
    except Exception:
        pass

    # 2. Kaggle (lealwbs)
    try:
        ds_list = _http_json("https://www.kaggle.com/api/v1/datasets/list?user=lealwbs")
        ds_cnt = len(ds_list) if isinstance(ds_list, list) else 0
        nb_cnt = 0
        k_user = os.environ.get("KAGGLE_USERNAME", "").strip()
        k_key = os.environ.get("KAGGLE_KEY", "").strip()
        if k_user and k_key:
            import base64
            tok = base64.b64encode(f"{k_user}:{k_key}".encode("utf-8")).decode("ascii")
            k_list = _http_json(
                f"https://www.kaggle.com/api/v1/kernels/list?user={k_user}",
                headers={"Authorization": f"Basic {tok}"},
            )
            nb_cnt = len(k_list) if isinstance(k_list, list) else 0
        if ds_cnt + nb_cnt > 0:
            platforms.append({
                "key": "kaggle",
                "name": "Kaggle",
                "handle": "@lealwbs",
                "hero_val": str(ds_cnt + nb_cnt),
                "hero_unit": "published",
                "right_meta": "",
                "sub_text": f"{nb_cnt} notebooks · {ds_cnt} datasets",
                "dot_color": "#20BEFF",
            })
    except Exception:
        pass

    # 3. LeetCode (italoleallanasantos)
    try:
        payload = json.dumps({
            "query": (
                "query($u:String!){matchedUser(username:$u){username "
                "profile{ranking} "
                "submitStats:submitStatsGlobal{acSubmissionNum{difficulty count}} "
                "userCalendar{streak totalActiveDays}}}"
            ),
            "variables": {"u": "italoleallanasantos"},
        }).encode("utf-8")
        lc = _http_json(
            "https://leetcode.com/graphql",
            data=payload,
            headers={"Content-Type": "application/json", "Referer": "https://leetcode.com"},
        )
        mu = (lc.get("data") or {}).get("matchedUser") or {}
        ac = {x["difficulty"]: int(x["count"]) for x in ((mu.get("submitStats") or {}).get("acSubmissionNum") or [])}
        solved = ac.get("All", 0)
        if solved > 0:
            cal = mu.get("userCalendar") or {}
            platforms.append({
                "key": "leetcode",
                "name": "LeetCode",
                "handle": "@italoleallanasantos",
                "hero_val": str(solved),
                "hero_unit": "solved",
                "right_meta": f"{int(cal.get('totalActiveDays') or 0)}d active",
                "sub_text": f"{ac.get('Easy', 0)}E · {ac.get('Medium', 0)}M · {ac.get('Hard', 0)}H",
                "dot_color": "#FFA116",
            })
    except Exception:
        pass

    # 4. Chess.com (lealz)
    try:
        cs = _http_json("https://api.chess.com/pub/player/lealz/stats")
        rapid = int(((cs.get("chess_rapid") or {}).get("last") or {}).get("rating") or 0)
        bullet = int(((cs.get("chess_bullet") or {}).get("last") or {}).get("rating") or 0)
        blitz = int(((cs.get("chess_blitz") or {}).get("last") or {}).get("rating") or 0)
        tactics = int(((cs.get("tactics") or {}).get("highest") or {}).get("rating") or 0)
        total_g = sum(
            int(((cs.get(m) or {}).get("record") or {}).get(k) or 0)
            for m in ("chess_rapid", "chess_bullet", "chess_blitz")
            for k in ("win", "loss", "draw")
        )
        if rapid or blitz or bullet:
            platforms.append({
                "key": "chesscom",
                "name": "Chess.com",
                "handle": "@lealz",
                "hero_val": fmt_num(rapid or blitz or bullet),
                "hero_unit": "Rapid" if rapid else ("Blitz" if blitz else "Bullet"),
                "right_meta": f"Tactics {fmt_num(tactics)}" if tactics else f"{fmt_num(total_g)} games",
                "sub_text": f"Bullet {bullet} · Blitz {blitz} · {fmt_num(total_g)}g",
                "dot_color": "#81B64C",
            })
    except Exception:
        pass

    # 5. Lichess (Lealz)
    try:
        li = _http_json("https://lichess.org/api/user/Lealz")
        perfs = li.get("perfs") or {}
        bullet = int((perfs.get("bullet") or {}).get("rating") or 0)
        blitz = int((perfs.get("blitz") or {}).get("rating") or 0)
        rapid = int((perfs.get("rapid") or {}).get("rating") or 0)
        total_g = int((li.get("count") or {}).get("all") or 0)
        if blitz or bullet or rapid:
            platforms.append({
                "key": "lichess",
                "name": "Lichess",
                "handle": "@Lealz",
                "hero_val": fmt_num(bullet or blitz or rapid),
                "hero_unit": "Bullet" if bullet else ("Blitz" if blitz else "Rapid"),
                "right_meta": f"{fmt_num(total_g)} games" if total_g else "",
                "sub_text": f"Rapid {rapid} · Blitz {blitz}",
                "dot_color": "#e3e3e3",
            })
    except Exception:
        pass

    # 6. Brainly (@Leallana) — static verified metrics (Brainly has no public API)
    platforms.append({
        "key": "brainly",
        "name": "Brainly",
        "handle": "@Leallana",
        "hero_val": "1,007",
        "hero_unit": "answers",
        "right_meta": "65,036 pts",
        "sub_text": "194 best · 8.1k thanks · 866 Math",
        "dot_color": "#57D782",
    })

    return platforms


PLAT_ICON_PATHS = {
    "leetcode": (
        "M13.483 0a1.374 1.374 0 0 0-.961.438L7.116 6.226l-3.854 4.126a5.266 5.266 0 0 0-1.209 2.104 "
        "5.35 5.35 0 0 0-.125.513 5.527 5.527 0 0 0 .062 2.362 5.83 5.83 0 0 0 .349 1.017 5.938 5.938 0 0 0 "
        "1.271 1.818l4.277 4.193.039.038c2.248 2.165 5.852 2.133 8.063-.074l2.396-2.392c.54-.54.54-1.414.003-1.955a1.378 "
        "1.378 0 0 0-1.951-.003l-2.396 2.392a3.021 3.021 0 0 1-4.205.038l-.02-.019-4.276-4.193c-.652-.64-.972-1.469-.948-2.263a2.68 "
        "2.68 0 0 1 .066-.523 2.545 2.545 0 0 1 .619-1.164L9.13 8.114c1.058-1.134 3.204-1.27 4.43-.278l3.501 "
        "2.831c.593.48 1.461.387 1.94-.207a1.384 1.384 0 0 0-.207-1.943l-3.5-2.831c-.8-.647-1.766-1.045-2.774-1.202l2.015-2.158A1.384 "
        "1.384 0 0 0 13.483 0zm-2.866 12.815a1.38 1.38 0 0 0-1.38 1.382 1.38 1.38 0 0 0 1.38 1.382H20.79a1.38 "
        "1.38 0 0 0 1.38-1.382 1.38 1.38 0 0 0-1.38-1.382z"
    ),
    "chesscom": (
        "M12 0a3.85 3.85 0 0 0-3.875 3.846A3.84 3.84 0 0 0 9.73 6.969l-2.79 1.85c0 .622.144 1.114.434 "
        "1.649H9.83c-.014.245-.014.549-.014.925 0 .025.003.048.006.071-.064 1.353-.507 3.472-3.62 5.842-.816.625-1.423 "
        "1.495-1.806 2.533a.33.33 0 0 0-.045.084 8.124 8.124 0 0 0-.39 2.516c0 .1.216 1.561 8.038 1.561s8.038-1.46 "
        "8.038-1.561c0-2.227-.824-4.048-2.24-5.133-4.034-3.08-3.586-5.74-3.644-6.838h2.458c.29-.535.434-1.027.434-1.649l-2.79-1.836a3.86 "
        "3.86 0 0 0 1.604-3.123A3.873 3.873 0 0 0 13.445.275c-.004-.002-.01.004-.015.004A3.76 3.76 0 0 0 12 0Z"
    ),
    "lichess": (
        "M10.457 6.161a.237.237 0 0 0-.296.165c-.8 2.785 2.819 5.579 5.214 7.428.653.504 1.216.939 1.591 1.292 "
        "1.745 1.642 2.564 2.851 2.733 3.178a.24.24 0 0 0 .275.122c.047-.013 4.726-1.3 3.934-4.574a.257.257 0 0 0-.023-.06L18.204 "
        "3.407 18.93.295a.24.24 0 0 0-.262-.293c-1.7.201-3.115.435-4.5 1.425-4.844-.323-8.718.9-11.213 3.539C.334 7.737-.246 "
        "11.515.085 14.128c.763 5.655 5.191 8.631 9.081 9.532.993.229 1.974.34 2.923.34 3.344 0 6.297-1.381 7.946-3.85a.24.24 "
        "0 0 0-.372-.3c-3.411 3.527-9.002 4.134-13.296 1.444-4.485-2.81-6.202-8.41-3.91-12.749C4.741 4.221 8.801 2.362 13.888 "
        "3.31c.056.01.115 0 .165-.029l.335-.197c.926-.546 1.961-1.157 2.873-1.279l-.694 1.993a.243.243 0 0 0 .02.202l6.082 "
        "10.192c-.193 2.028-1.706 2.506-2.226 2.611-.287-.645-.814-1.364-2.306-2.803-.422-.407-1.21-.941-2.124-1.56-2.364-1.601-5.937-4.02-5.391-5.984a.239.239 "
        "0 0 0-.165-.295z"
    ),
    "huggingface": (
        "M12.025 1.13c-5.77 0-10.449 4.647-10.449 10.378 0 1.112.178 2.181.503 3.185.064-.222.203-.444.416-.577a.96.96 "
        "0 0 1 .524-.15c.293 0 .584.124.84.284.278.173.48.408.71.694.226.282.458.611.684.951v-.014c.017-.324.106-.622.264-.874s.403-.487.762-.543c.3-.047.596.06.787.203s.31.313.4.467c.15.257.212.468.233.542.01.026.653 "
        "1.552 1.657 2.54.616.605 1.01 1.223 1.082 1.912.055.537-.096 1.059-.38 1.572.637.121 1.294.187 1.967.187.657 0 1.298-.063 "
        "1.921-.178-.287-.517-.44-1.041-.384-1.581.07-.69.465-1.307 1.081-1.913 1.004-.987 1.647-2.513 1.657-2.539.021-.074.083-.285.233-.542.09-.154.208-.323.4-.467a1.08 "
        "1.08 0 0 1 .787-.203c.359.056.604.29.762.543s.247.55.265.874v.015c.225-.34.457-.67.683-.952.23-.286.432-.52.71-.694.257-.16.547-.284.84-.285a.97 "
        ".97 0 0 1 .524.151c.228.143.373.388.43.625l.006.04a10.3 10.3 0 0 0 .534-3.273c0-5.731-4.678-10.378-10.449-10.378M8.327 "
        "6.583a1.5 1.5 0 0 1 .713.174 1.487 1.487 0 0 1 .617 2.013c-.183.343-.762-.214-1.102-.094-.38.134-.532.914-.917.71a1.487 "
        "1.487 0 0 1 .69-2.803m7.486 0a1.487 1.487 0 0 1 .689 2.803c-.385.204-.536-.576-.916-.71-.34-.12-.92.437-1.103.094a1.487 "
        "1.487 0 0 1 .617-2.013 1.5 1.5 0 0 1 .713-.174m-10.68 1.55a.96.96 0 1 1 0 1.921.96.96 0 0 1 0-1.92m13.838 0a.96.96 0 1 1 0 1.92.96.96 0 0 1 0-1.92"
    ),
    "kaggle": (
        "M5.4 2.5v19h2.9v-5.3l1.7-1.6 5.9 6.9h3.7l-7.5-8.9L18.9 6h-3.6l-7 6.8V2.5z"
    ),
    "brainly": (
        "M4 2.5h16a2.5 2.5 0 0 1 2.5 2.5v11a2.5 2.5 0 0 1-2.5 2.5H9.2L4.5 22v-3.5H4A2.5 2.5 0 0 1 1.5 16V5A2.5 2.5 0 0 1 4 2.5Zm4.5 3.7v8.6h4.2c1.9 0 3.1-.95 3.1-2.45 0-1.05-.62-1.78-1.58-2.05.75-.32 1.23-.96 1.23-1.85 0-1.35-1.08-2.25-2.85-2.25H8.5Zm2.1 1.65h1.75c.72 0 1.15.32 1.15.88 0 .58-.43.92-1.15.92H10.6V7.85Zm0 3.35h1.95c.82 0 1.28.34 1.28.96 0 .64-.46 1.0-1.28 1.0H10.6V11.2Z"
    ),
}


def load_pacman_raw(theme_name: str) -> str:
    fn = "pacman-contribution-graph-dark.svg" if theme_name == "dark" else "pacman-contribution-graph.svg"
    url = f"https://raw.githubusercontent.com/{OWNER}/{OWNER}/output/{fn}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Lealwbs-Unified-Readme"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.read().decode("utf-8")
    except Exception:
        try:
            return subprocess.check_output(["git", "show", f"origin/output:{fn}"], cwd=ROOT, text=True)
        except Exception:
            return ""


def activity_stats(gh: dict[str, Any], waka: dict[str, Any] | None) -> list[tuple[str, str, str]]:
    """Activity cards: (label, value, detail shown in parentheses)."""
    stats = [
        ("Contributions", fmt_num(gh["all_time_contributions"]), "all time"),
        ("Streak", f"{gh['current_streak']}d", f"best {gh['longest_streak']}d"),
        ("Issues / PRs", f"{gh['issues']} / {gh['pull_requests']}", ""),
    ]
    if waka:
        best = waka.get("best_day") or {}
        stats += [
            ("Tracked time", fmt_dur(waka["total_sec"]) if waka["total_sec"] else "-", waka["range_label"].lower()),
            ("Daily average", fmt_dur(waka["daily_avg_sec"]) if waka["daily_avg_sec"] else "-", waka["daily_avg_label"]),
            ("Best day", fmt_dur(best["total_seconds"]) if best.get("total_seconds") else "-", best.get("date") or ""),
        ]
    return stats


def render_unified_readme_svg(gh: dict[str, Any], waka: dict[str, Any] | None, theme_name: str) -> str:
    langs = filter_coding_languages(waka["languages"])[0] if waka and waka.get("languages") else []
    return render_card_svg(theme_name, activity_stats(gh, waka), langs, load_pacman_raw(theme_name), gh["weeks_1y"])


def render_plain_profile_md(
    gh: dict[str, Any],
    waka: dict[str, Any] | None,
    platforms: list[dict[str, Any]],
) -> str:
    days = gh.get("last_30") or []
    peak_day = max(days, key=lambda d: d["contributionCount"]) if days else {"date": "", "contributionCount": 0}

    lines = [
        "# Ítalo Leal (`@Lealwbs`)",
        "",
        "> Machine-readable plain-text mirror of the live GitHub Profile (`README.md`). Auto-synced by GitHub Actions.",
        "",
        f"- **Synced:** {gh['synced_date']}",
        "- **Taglines:** Information Systems · UFMG | SAP ABAP Consultant · Seidor Brasil | AI Agents, Automation & Systems Engineering",
        "- **Location:** Contagem / Belo Horizonte, MG, Brazil",
        "",
        "## Links & Socials",
        "- **GitHub:** https://github.com/Lealwbs",
        "- **LinkedIn:** https://www.linkedin.com/in/lealwbs",
        "- **Email:** mailto:italoleallanasantos@gmail.com",
        "- **Lattes CNPq:** http://lattes.cnpq.br/4756437356720090",
        "- **Hugging Face:** https://huggingface.co/Lealwbs",
        "- **Kaggle:** https://www.kaggle.com/lealwbs",
        "- **LeetCode:** https://leetcode.com/u/italoleallanasantos",
        "- **Lichess:** https://lichess.org/@/Lealz",
        "- **Chess.com:** https://www.chess.com/member/lealz",
        "",
        "## Overview",
        "- **Academic Average (NSG):** 85.1 / 100",
        "- **Student:** Undergraduate 7th Semester (Information Systems, UFMG)",
        "- **Founder:** Coletivo Voa Voa ENEM Prep",
        "- **Alumni:** Aspire Leaders Program '25",
        "- **Member:** Stanford LC Talent Network",
        "- **President:** Liga ISMART UFMG",
        "",
        "## Tech Stack (33 Tools)",
        "- **AI, ML & Data:** Python, NumPy, scikit-learn, Pandas, Gradio, Apache Spark, PyTorch, LightGBM, FastAPI",
        "- **Databases & Cloud:** MySQL, PostgreSQL, DuckDB, Redis, Supabase, Amazon Web Services (AWS), Azure, Docker",
        "- **Systems, Web/Mobile & Enterprise:** C, C++, Java, JavaScript, TypeScript, Tailwind CSS, React, Next.js, Expo, Vercel, Node.js, Render, Git, RISC-V, ABAP, SAP",
        "",
        "## GitHub Activity",
        f"- **All-Time Contributions:** {gh['all_time_contributions']:,}",
        f"- **Commits (1y):** {gh['commits_1y']:,}",
        f"- **Current Streak / Longest Streak:** {gh['current_streak']}d / {gh['longest_streak']}d",
        f"- **Public Repositories:** {gh['public_repos']}",
        f"- **Issues / Pull Requests:** {gh['issues']} / {gh['pull_requests']}",
        f"- **30d Daily Average:** {gh['avg_30d']:.1f}",
        f"- **Stars / Followers:** {gh['total_stars']} / {gh['followers']}",
        f"- **Last 30 Days:** {gh['total_30d']} total, {peak_day['contributionCount']} peak ({fmt_ddmm(peak_day['date'])}), {gh['active_30d']}/30 active days",
        "- **Top Repository Languages:** " + ", ".join(f"{l['name']} ({l['pct']:.0f}%)" for l in gh["top_gh_langs"]),
        "",
        "## Recently Committed Repositories",
    ]
    for r in gh["recent_repos"]:
        star_s = f" | ★{r['stars']}" if r["stars"] > 0 else ""
        fork_s = f" | {r['forks']} forks" if r.get("forks", 0) > 0 else ""
        lines.append(f"- **{r['name']}** ({r['language']}{star_s}{fork_s}, {r['commit_date']}): {r['description']}")

    if waka and waka.get("languages"):
        coding_langs, _ = filter_coding_languages(waka["languages"])
        lines.extend(["", "## WakaTime Telemetry"])
        all_time_sec = float(waka.get("total_sec") or 0)
        all_time_lbl = fmt_dur(all_time_sec) if all_time_sec > 0 else (waka.get("total_text") or "")
        daily_avg_lbl = fmt_dur(float(waka.get("daily_avg_sec") or 0))
        bd = waka.get("best_day") or {}
        best_lbl = fmt_dur(float(bd.get("total_seconds") or 0))
        lines.append(f"- **Pace:** All time: {all_time_lbl} | Daily avg ({waka['daily_avg_label']}): {daily_avg_lbl} | Best day: {best_lbl} ({bd.get('date') or ''})")
        lines.append("- **Coding Languages:** " + ", ".join(f"{x['name']} ({fmt_dur(x['total_seconds'])}, {x['coding_pct']:.1f}%)" for x in coding_langs))
        if waka.get("editors"):
            lines.append("- **Editors & AI Tools:** " + ", ".join(f"{e['name']} ({fmt_dur(float(e.get('total_seconds') or 0))}, {float(e.get('percent') or 0):.1f}%)" for e in waka["editors"]))

    if platforms:
        lines.extend(["", "## External Platforms"])
        for p in platforms:
            meta = f" | {p['right_meta']}" if p.get("right_meta") else ""
            lines.append(f"- **{p['name']} (`{p['handle']}`):** {p['hero_val']} {p['hero_unit']}{meta} ({p['sub_text']})")

    lines.append("")
    return "\n".join(lines)


def render_llms_txt(
    gh: dict[str, Any],
    waka: dict[str, Any] | None,
    platforms: list[dict[str, Any]],
) -> str:
    plat_summary = " | ".join(f"{p['name']}: {p['hero_val']} {p['hero_unit']} ({p['sub_text']})" for p in platforms)
    return "\n".join([
        "# Ítalo Leal (@Lealwbs)",
        "",
        "> Information Systems Undergraduate (7th Semester, UFMG, NSG 85.1/100), SAP ABAP Consultant at Seidor Brasil, President of Liga ISMART UFMG, Founder of Coletivo Voa Voa ENEM Prep, Harvard Aspire Leaders '25 Alumni, and Stanford LC Talent Network Member.",
        "",
        "## Primary Text Dossier",
        "- [PROFILE.md](https://github.com/Lealwbs/Lealwbs/blob/main/PROFILE.md): Full machine-readable markdown telemetry (Overview, 33-tool Tech Stack, GitHub stats, Recent repos, WakaTime, ML/Coding platforms, Chess & Brainly).",
        "- [README.md](https://github.com/Lealwbs/Lealwbs/blob/main/README.md): Visual SVG GitHub profile dashboard.",
        "",
        "## Live Snapshot",
        f"- Synced: {gh['synced_date']}",
        f"- GitHub: {gh['all_time_contributions']:,} all-time contributions, {gh['commits_1y']:,} commits (1y), {gh['current_streak']}d streak (best {gh['longest_streak']}d), {gh['public_repos']} public repos",
        f"- Platforms: {plat_summary}" if plat_summary else "- Platforms: GitHub",
        "- Handles: GitHub @Lealwbs | Hugging Face @Lealwbs | LeetCode @italoleallanasantos | Kaggle @lealwbs | Lichess @Lealz | Chess.com @lealz | Brainly @Leallana",
        "",
    ])


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    gh_token = get_github_token()
    gh_metrics = fetch_github_metrics(OWNER, gh_token)

    waka_key = os.environ.get("WAKATIME_API_KEY", "").strip()
    waka_metrics = fetch_wakatime_metrics(waka_key) if waka_key else None
    platforms = fetch_platform_metrics()

    if "--preview-waka" in sys.argv and waka_metrics is None:
        waka_metrics = {
            "range_label": "All time",
            "total_text": "247 hrs 3 mins",
            "timezone": "America/Sao_Paulo",
            "total_sec": 889380,
            "daily_avg_label": "30d",
            "daily_avg_sec": 6480,
            "best_day": {"date": "16/10", "text": "6 hrs 32 mins", "total_seconds": 23520},
            "categories": [
                {"name": "Coding", "total_seconds": 394200, "percent": 44.3},
            ],
            "languages": [
                {"name": "Markdown", "total_seconds": 232260},
                {"name": "Other", "total_seconds": 127080},
                {"name": "Python", "total_seconds": 99720},
                {"name": "C", "total_seconds": 97560},
                {"name": "ABAP", "total_seconds": 64500},
                {"name": "JavaScript", "total_seconds": 60600},
                {"name": "TypeScript", "total_seconds": 30480},
                {"name": "Standard ML", "total_seconds": 11880},
                {"name": "Java", "total_seconds": 11100},
            ],
            "editors": [
                {"name": "Antigravity IDE", "total_seconds": 485040, "percent": 54.5},
                {"name": "VS Code", "total_seconds": 221400, "percent": 24.9},
                {"name": "Antigravity Desktop", "total_seconds": 120360, "percent": 13.5},
                {"name": "Copilot CLI", "total_seconds": 37560, "percent": 4.2},
                {"name": "Codex Vscode", "total_seconds": 17580, "percent": 2.0},
                {"name": "Eclipse", "total_seconds": 5640, "percent": 0.6},
                {"name": "Copilot", "total_seconds": 1020, "percent": 0.1},
            ],
            "operating_systems": [
                {"name": "Windows", "total_seconds": 890000, "percent": 100.0},
            ],
        }
        for theme in ("dark", "light"):
            (pathlib.Path("/tmp") / f"preview-hero-{theme}.svg").write_text(
                render_hero_svg(theme), encoding="utf-8"
            )
            (pathlib.Path("/tmp") / f"preview-v2-{theme}.svg").write_text(
                render_unified_readme_svg(gh_metrics, waka_metrics, theme), encoding="utf-8"
            )
        (pathlib.Path("/tmp") / "preview-PROFILE.md").write_text(
            render_plain_profile_md(gh_metrics, waka_metrics, platforms), encoding="utf-8"
        )
        print(f"Wrote local QA preview SVGs + markdown to /tmp/preview-* (platforms={len(platforms)})")
        return

    for theme in ("dark", "light"):
        (OUT_DIR / f"hero-{theme}.svg").write_text(
            render_hero_svg(theme), encoding="utf-8"
        )
        (OUT_DIR / f"readme-{theme}.svg").write_text(
            render_unified_readme_svg(gh_metrics, waka_metrics, theme), encoding="utf-8"
        )

    (ROOT / "PROFILE.md").write_text(
        render_plain_profile_md(gh_metrics, waka_metrics, platforms), encoding="utf-8"
    )
    (ROOT / "llms.txt").write_text(
        render_llms_txt(gh_metrics, waka_metrics, platforms), encoding="utf-8"
    )

    print(
        f"Generated Hero + Unified dashboard SVGs + PROFILE.md/llms.txt for {OWNER}: "
        f"{gh_metrics['all_time_contributions']} all-time contribs, "
        f"streak {gh_metrics['current_streak']}d (best {gh_metrics['longest_streak']}d), "
        f"waka={'yes' if waka_metrics else 'no'}, platforms={len(platforms)}."
    )


if __name__ == "__main__":
    main()
