# 逻辑漏风 · 中文诙谐帖引擎

X 账号 @readmetwt（显示名「逻辑漏风」）的中文内容生产流水线。

## 策略

不原创。从真实弱智吧语料中直选候选，去重 + 审计后发布。
语料是发布池，不是风格参考——省去「模拟风格」带来的 AI 腔和同质化。

## 借鉴项目

- `Leymore/ruozhiba` (761★)：2.6k 精选标题 + 1.3k 年度佳贴
- `CHATS-lab/verbalized-sampling` (828★)：多候选采样，避免模式坍缩
- `FunnySaltyFish/Better-Ruozhiba`：人工审核 QA，正经外壳 + 荒诞内核

## 安装

```bash
# 1. 拉语料（数据来自 Leymore/ruozhiba，本仓库不内嵌）
mkdir -p zh-corpus
curl -sL https://raw.githubusercontent.com/Leymore/ruozhiba/main/data/ruozhiba-title-good.json -o zh-corpus/rz-good.json
curl -sL https://raw.githubusercontent.com/Leymore/ruozhiba/main/data/ruozhiba-post-annual.json -o zh-corpus/rz-annual.json

# 2. 发布依赖：Node + playwright-core，Chrome 专用 profile ~/.x-poster-profile
#    post.js 走代理 127.0.0.1:1082，端口 9222
```

## 用法

```bash
python3 compose_guard_zh.py stats              # 池规模 / 已用数
python3 compose_guard_zh.py pick 10            # 手工挑候选
python3 compose_guard_zh.py daily --dry-run    # 全自动试跑（不发布）
python3 compose_guard_zh.py daily              # 全自动：seed→pick→audit→发布→log
```

`daily` 流程：摇 seed → 抽 20 条候选 → audit 取第一条 PASS → 写 `/tmp/zh-post-draft.txt`
→ `node post.js file ...` → 记录 hash 到 `~/.local/state/x-poster-zh-used.jsonl`。

## 审计规则

- 长度 15–100 字
- 禁鸡汤/解释腔/圈内黑话（青龙山、弱智吧、病友等）
- 禁 emoji / hashtag / 日期 / 广告词
- 至少 2 个分句且长度不齐
- 与已发帖 4-gram 重合 < 20%，hash 不重复

## 文件

| 文件 | 用途 |
|---|---|
| `compose_guard_zh.py` | 引擎：seed / pick / audit / log / daily |
| `post.js` | X 发布器（复用原英文账号脚本，未改动） |
| `state.json` | 历史发帖记录（本地，不入库） |
| `zh-corpus/` | 语料（本地下载，不入库） |
