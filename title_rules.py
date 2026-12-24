"""動画の題名（hook_title）の決まり。正規表現だけの軽いモジュール.

題名に【】は付けない（2026-12-25 ユーザー決定）。以前は「【衝撃】」のような頭ラベルを許していた。
"""

from __future__ import annotations

import re

# 目を引くためだけの頭ラベル。消しても意味が変わらないので、そのまま捨てる
_HYPE_LABELS = frozenset(
    "衝撃 朗報 悲報 速報 超速報 警告 緊急 注目 必見 驚愕 驚き 激震 独自 話題 最新 重要".split())
_LEADING_LABEL_RE = re.compile(r"\s*【([^【】]*)】\s*")


def has_title_brackets(text) -> bool:
    """題名に【 か 】が入っているか."""
    return any(ch in str(text or "") for ch in "【】")


def strip_title_brackets(text) -> str:
    """題名から【】をなくす.

    - 先頭の飾りのラベル（【衝撃】など）は捨てる。それ以外（【架空の話】【試算】【OpenAI】など）は
      捨てると意味が変わるので「架空の話：…」の形で残す
    - 文中の【…】は「…」に置き換える
    - 飾りのラベルだけの題名は空文字になる（呼び出し側が記事タイトルから作り直す）
    """
    t = str(text or "").strip()
    if not has_title_brackets(t):
        return t
    heads: list[str] = []
    while m := _LEADING_LABEL_RE.match(t):
        label = m.group(1).strip()
        if label and label not in _HYPE_LABELS:
            heads.append(label)
        t = t[m.end():].lstrip("、。・:：！!？? ")
    t = re.sub(r"【([^【】]*)】", r"「\1」", t)
    t = re.sub(r"[【】]", "", t).strip()
    return "：".join([*heads, t] if t else heads)
