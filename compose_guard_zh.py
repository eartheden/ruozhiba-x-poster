#!/usr/bin/env python3
"""
中文诙谐帖引擎：经典池 + 普通语料 + 原创 三轨并行
======================================================
借鉴：
  - Leymore/ruozhiba (761★)：2.6k 精选标题 + 1.3k 年度佳贴
  - CHATS-lab/verbalized-sampling (828★)：多候选采样，避免模式坍缩
  - FunnySaltyFish/Better-Ruozhiba：正经外壳 + 荒诞内核

三轨：
  classic  经典高赞池（~195 条）——按 n_reply / 楼层筛，剔年度总结等汇总帖
  regular  普通语料池（~1721 条）——过滤后的常规候选
  original 原创——seed + 风格锚 + 结构建议，现场写，audit 时检查语料重合

用法：
  python3 compose_guard_zh.py seed              # 摇 seed（含 source 轨）
  python3 compose_guard_zh.py pick [n] [tier]   # 抽候选 tier=classic|regular|all
  python3 compose_guard_zh.py compose           # 输出原创素材包（seed + 锚 + 结构）
  python3 compose_guard_zh.py audit <file> [--original]  # 审计（原创模式查语料重合）
  python3 compose_guard_zh.py log <file> [tier] # 发布后记入历史 + 已用 hash
  python3 compose_guard_zh.py stats             # 池规模 / 已用数
  python3 compose_guard_zh.py daily [--dry-run] # 全自动：按 seed 的 source 轨执行
"""
import hashlib
import json
import random
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
CORPUS = ROOT / "zh-corpus"
HISTORY = Path.home() / ".local/state/x-poster-zh-history.jsonl"
USED = Path.home() / ".local/state/x-poster-zh-used.jsonl"
SENT = ROOT / "state.json"
DRAFT = Path("/tmp/zh-post-draft.txt")

AXES = {
    "source": ["classic", "regular", "original"],
    "trap": ["字面化", "范畴错误", "自指悖论", "身份错位", "前提偷换", "因果倒置", "定义漂移", "量级错位"],
    "voice": ["第一人称", "第二人称", "第三人称", "无主语句", "对话体"],
    "register": ["新闻播报", "法律条文", "产品说明书", "医生叮嘱", "客服短信", "家长口吻", "学术摘要", "公交广播"],
    "entry": ["名词开头", "数字开头", "直接引语", "条件句", "否定句", "问句", "定义句", "地点开头"],
    "ending": ["戛然而止", "自相矛盾", "具体名词落地", "反问", "无标点收束", "错位敬语"],
    "topic": ["吃与厨房", "通勤与城市", "工作与钱", "家人与朋友", "身体与睡眠", "天气与季节", "旧物与记忆", "手机与网络", "家务与买菜", "楼栋与邻居"],
}

BANNED = [
    "journey", "vibes", "self-care", "you got this", "healing", "blessed", "you should",
    "鸡汤", "人生就是", "生活就是", "愿你", "加油", "你可以的", "你会更好",
    "其实", "说到底", "本质上", "说白了", "换句话说", "也就是说",
    "要知道", "记住", "真正的", "重要的是", "这才是", "不妨", "或许这就是",
    "治愈", "格局", "成长", "内心", "珍惜当下", "活在当下", "正能量",
    "青龙山", "弱智吧", "病友", "吧友",
]

CORPUS_BAN = [
    "吧主", "本吧", "贴吧", "吧务", "吧庆", "楼层", "楼主", "楼中", "顶帖", "申精",
    "http", "https", "www", "@", "加V", "微信", "扫码", "关注", "转发", "抽奖", "淘宝",
    "已阅", "回复", "举报", "删帖", "封号", "签到", "经验", "马甲", "慎入", "直播",
]

SUMMARY_MARKERS = ["年度总结", "年度佳贴", "经典语录", "神回复", "100条", "佳贴", "合集",
                   "盘点", "漫画", "考试", "总结", "第一期", "第二期", "第三期", "语录"]
SLOP = [r"不由得", r"仿佛", r"宛如", r"不禁", r"令人深思", r"耐人寻味",
        r"意味深长", r"令人唏嘘", r"这或许就是", r"细思极恐"]
EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF]")


def load_jsonl(path, n=None):
    if not path.exists():
        return []
    lines = [x for x in path.read_text(encoding="utf-8").strip().splitlines() if x.strip()]
    if n:
        lines = lines[-n:]
    return [json.loads(x) for x in lines]


def text_hash(t):
    return hashlib.sha1(re.sub(r"\s+", "", t).encode("utf-8")).hexdigest()[:16]


def strip_num(raw):
    return re.sub(r"^\d+\s*[、.]?\s*", "", raw).strip()


def load_pool():
    """返回 [(text, source_file, tier, heat)]"""
    pool = []
    gp = CORPUS / "rz-good.json"
    if gp.exists():
        for x in json.loads(gp.read_text(encoding="utf-8")):
            txt = strip_num(x.get("title") or "")
            heat = int(x.get("n_reply") or 0)
            tier = "classic" if heat >= 150 and not any(m in txt for m in SUMMARY_MARKERS) else "regular"
            pool.append((txt, "rz-good", tier, heat))
    ap = CORPUS / "rz-annual.json"
    if ap.exists():
        for x in json.loads(ap.read_text(encoding="utf-8")):
            raw = x.get("content") or ""
            txt = strip_num(raw)
            heat = int(x.get("l_num") or 0)
            m = re.match(r"^(\d+)", raw)
            rank = int(m.group(1)) if m else 9999
            tier = "classic" if heat >= 1000 and rank <= 200 else "regular"
            pool.append((txt, "rz-annual", tier, heat))
    return pool


def quality_ok(t):
    if not (15 <= len(t) <= 100):
        return False
    if any(b in t for b in BANNED) or any(b in t for b in CORPUS_BAN):
        return False
    if EMOJI.search(t) or "#" in t or re.search(r"\d{4}年|\d{1,2}月\d{1,2}日", t):
        return False
    clauses = [c for c in re.split(r"[，。！？；：,.!?]", t) if c.strip()]
    return len(clauses) >= 2 and len(set(len(c) for c in clauses)) >= 2


def ngrams(text, n=3):
    t = re.sub(r"[^\u4e00-\u9fa5a-z0-9]", "", text.lower())
    return set(t[i:i + n] for i in range(len(t) - n + 1))


def posted_texts():
    if not SENT.exists():
        return []
    return json.loads(SENT.read_text(encoding="utf-8")).get("sent", [])


def corpus_grams():
    grams = set()
    for txt, _, _, _ in load_pool():
        grams |= ngrams(txt, 4)
    return grams


def do_seed(source=None):
    recent = load_jsonl(HISTORY, 6)
    seed = {}
    for axis, values in AXES.items():
        used = {r.get(axis) for r in recent}
        pool = [v for v in values if v not in used] or values
        if axis == "topic":
            used_topic = {r.get("topic") for r in recent[-3:]}
            pool2 = [v for v in pool if v not in used_topic] or pool
            pool = pool2
        seed[axis] = random.SystemRandom().choice(pool)
    if source:
        seed["source"] = source
    seed["_status"] = "seeded"
    with HISTORY.open("a", encoding="utf-8") as f:
        f.write(json.dumps(seed, ensure_ascii=False) + "\n")
    return seed


def cmd_seed(source=None):
    print(json.dumps(do_seed(source), ensure_ascii=False, indent=2))


def candidates(n=6, tier="all"):
    used = {r.get("hash") for r in load_jsonl(USED)}
    posted_grams = set()
    for s in posted_texts():
        posted_grams |= ngrams(s, 4)
    cand = []
    for txt, src, t, heat in load_pool():
        if tier != "all" and t != tier:
            continue
        if not quality_ok(txt):
            continue
        h = text_hash(txt)
        if h in used:
            continue
        g = ngrams(txt, 4)
        if g and posted_grams and len(g & posted_grams) / len(g) >= 0.2:
            continue
        cand.append((txt, src, t, heat, h))
    return random.SystemRandom().sample(cand, min(n, len(cand)))


def cmd_pick(n=6, tier="all"):
    picks = candidates(n, tier)
    print(f"抽 {len(picks)} 条（tier={tier}）：\n")
    for i, (txt, src, t, heat, h) in enumerate(picks, 1):
        print(f"[{i}] ({len(txt)}字, {t}, heat={heat}, {src}) {txt}")
        print(f"    hash={h}")
    return 0


def cmd_compose(n=5):
    seed = do_seed()
    seed["source"] = "original"
    anchors = random.SystemRandom().sample(
        [t for t, _, _, _ in load_pool() if quality_ok(t)], min(n, 1000))
    print("=== 本次原创素材包 ===")
    print(json.dumps(seed, ensure_ascii=False, indent=2))
    print("\n=== 风格锚（读语感，不抄）===")
    for x in anchors:
        print("-", x)
    print("\n=== 写法要求 ===")
    print(f"陷阱={seed['trap']} / 语域={seed['register']} / 开头={seed['entry']} / 收尾={seed['ending']}")
    print(f"主题={seed['topic']} / 人称={seed['voice']}")
    print("15-100字，≥2分句且长度不齐，戛然而止不解释。写完写到草稿文件再 audit --original。")
    return 0


def audit_text(text, original=False):
    report = {"chars": len(text), "mode": "original" if original else "corpus", "problems": []}
    if not (15 <= len(text) <= 100):
        report["problems"].append(f"长度 {len(text)} 不在 15-100 字")
    for w in BANNED:
        if w in text:
            report["problems"].append("禁用词: " + w)
    for pat in SLOP:
        if re.search(pat, text):
            report["problems"].append("AI/解释腔: " + pat)
    if EMOJI.search(text):
        report["problems"].append("emoji")
    if "#" in text:
        report["problems"].append("hashtag")

    clauses = [c for c in re.split(r"[，。！？；：,.!?]", text) if c.strip()]
    lens = [len(c) for c in clauses]
    report["clause_lengths"] = lens
    if len(clauses) < 2:
        report["problems"].append("单句到底，缺节奏")
    if len(set(lens)) < 2:
        report["problems"].append("节奏平坦")

    h = text_hash(text)
    report["hash"] = h
    if h in {r.get("hash") for r in load_jsonl(USED)}:
        report["problems"].append("该条已用过")
    sg = set()
    for s in posted_texts():
        sg |= ngrams(s, 4)
    grams = ngrams(text, 4)
    if sg and grams:
        shit = len(grams & sg) / max(len(grams), 1)
        report["sent_overlap"] = round(shit, 3)
        if shit >= 0.20:
            report["problems"].append(f"与自己历史帖重合 {shit:.0%}")
    if original and grams:
        cg = corpus_grams()
        hit = len(grams & cg) / max(len(grams), 1)
        report["corpus_overlap"] = round(hit, 3)
        if hit >= 0.25:
            report["problems"].append(f"与语料重合 {hit:.0%}，原创性不足")
    report["verdict"] = "PASS" if not report["problems"] else "REJECT"
    return report


def cmd_audit(path, original=False):
    report = audit_text(Path(path).read_text(encoding="utf-8").strip(), original)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["verdict"] == "PASS" else 1


def do_log(text, tier=None):
    lines = [x for x in HISTORY.read_text(encoding="utf-8").strip().splitlines() if x.strip()] if HISTORY.exists() else []
    if not lines:
        print("无 seed 历史，先跑 seed", file=sys.stderr)
        return None
    last = json.loads(lines[-1])
    last["_status"] = "published"
    last["text"] = text
    if tier:
        last["tier"] = tier
    lines[-1] = json.dumps(last, ensure_ascii=False)
    HISTORY.write_text("\n".join(lines) + "\n", encoding="utf-8")
    with USED.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"hash": text_hash(text), "text": text, "tier": tier}, ensure_ascii=False) + "\n")
    return last


def cmd_log(path, tier=None):
    last = do_log(Path(path).read_text(encoding="utf-8").strip(), tier)
    if last:
        print("已记录:", json.dumps(last, ensure_ascii=False))
        return 0
    return 1


def cmd_daily(dry_run=False):
    seed = do_seed()
    tier = seed["source"]
    if tier == "original":
        print("本轨 = original：原创需现场写。运行 `compose` 取素材包，写草稿后 `audit --original`，再 `log original`。")
        print("seed:", json.dumps(seed, ensure_ascii=False))
        return 0
    picks = candidates(20, tier)
    chosen = None
    report = None
    for txt, src, t, heat, h in picks:
        r = audit_text(txt)
        if r["verdict"] == "PASS":
            chosen, report = (txt, t), r
            break
    if not chosen:
        print(f"{tier} 池 20 条候选均未通过审计，停止。", file=sys.stderr)
        return 1
    txt, t = chosen
    DRAFT.write_text(txt, encoding="utf-8")
    print("轨:", t, "| 选中:", txt)
    print("审计:", json.dumps(report, ensure_ascii=False))
    print("seed:", json.dumps(seed, ensure_ascii=False))
    if dry_run:
        print("[dry-run] 未发布，草稿:", DRAFT)
        return 0
    p = subprocess.run(["node", "post.js", "file", str(DRAFT)], cwd=ROOT,
                       capture_output=True, text=True, timeout=180)
    print("发布输出:", p.stdout[-800:], p.stderr[-400:])
    if p.returncode != 0:
        print("发布失败，未记入已用。", file=sys.stderr)
        return 1
    do_log(txt, t)
    print("已发布并记录。")
    return 0


def cmd_stats():
    pool = load_pool()
    ok = [(t, src, t2, h) for t, src, t2, h in pool if quality_ok(t)]
    used = load_jsonl(USED)
    hist = load_jsonl(HISTORY)
    print(json.dumps({
        "corpus_total": len(pool),
        "classic_ok": sum(1 for _, _, t2, _ in ok if t2 == "classic"),
        "regular_ok": sum(1 for _, _, t2, _ in ok if t2 == "regular"),
        "used": len(used),
        "history_total": len(hist),
        "history_published": sum(1 for h in hist if h.get("_status") == "published"),
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "seed":
        cmd_seed(a[1] if len(a) > 1 else None)
    elif a and a[0] == "pick":
        tier = a[2] if len(a) > 2 else "all"
        sys.exit(cmd_pick(int(a[1]) if len(a) > 1 else 6, tier))
    elif a and a[0] == "compose":
        sys.exit(cmd_compose(int(a[1]) if len(a) > 1 else 5))
    elif a and a[0] == "audit":
        rest = [x for x in a[1:] if x != "--original"]
        sys.exit(cmd_audit(rest[0], "--original" in a))
    elif a and a[0] == "log":
        sys.exit(cmd_log(a[1], a[2] if len(a) > 2 else None))
    elif a == ["stats"]:
        cmd_stats()
    elif a and a[0] == "daily":
        sys.exit(cmd_daily("--dry-run" in a))
    else:
        print(__doc__)
