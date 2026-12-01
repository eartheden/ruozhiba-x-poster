# 逻辑漏风 · 中文诙谐帖引擎

X 账号 @readmetwt（显示名「逻辑漏风」）的中文内容生产流水线。

## 三轨并行

| 轨 | 占比 | 来源 | 方式 |
|---|---|---|---|
| `classic` | ~1/3 | 弱智吧经典高赞（195 条） | 直选：按 n_reply / 楼层筛，剔年度总结等汇总帖 |
| `regular` | ~1/3 | 常规语料（1526 条） | 直选：过滤后的普通候选 |
| `original` | ~1/3 | 现场原创 | seed + 风格锚 + 结构建议，写完 audit 查语料重合 |

三轨由 `seed` 的 `source` 轴随机决定，`daily` 按轨执行。经典不必原创，原创也不缺席。

## 借鉴项目

- `Leymore/ruozhiba` (761★)：2.6k 精选标题 + 1.3k 年度佳贴
- `CHATS-lab/verbalized-sampling` (828★)：多候选采样，避免模式坍缩
- `FunnySaltyFish/Better-Ruozhiba`：正经外壳 + 荒诞内核

## 安装

```bash
mkdir -p zh-corpus
curl -sL https://raw.githubusercontent.com/Leymore/ruozhiba/main/data/ruozhiba-title-good.json -o zh-corpus/rz-good.json
curl -sL https://raw.githubusercontent.com/Leymore/ruozhiba/main/data/ruozhiba-post-annual.json -o zh-corpus/rz-annual.json

# 发布依赖：Node + playwright-core；Chrome 专用 profile ~/.x-poster-profile
# post.js 走代理 127.0.0.1:1082，端口 9222
```

## 用法

```bash
python3 compose_guard_zh.py stats                       # 池规模 / 已用数
python3 compose_guard_zh.py pick 10 classic             # 手工挑经典
python3 compose_guard_zh.py pick 10 regular             # 手工挑常规
python3 compose_guard_zh.py compose                     # 原创素材包（seed + 锚 + 结构）
python3 compose_guard_zh.py audit draft.txt --original  # 审计原创（查语料重合）
python3 compose_guard_zh.py daily --dry-run             # 全自动试跑
python3 compose_guard_zh.py daily                       # 全自动：按 source 轨执行
```

`daily` 流程：摇 seed → 读 `source` 轨 → 抽 20 条候选 → audit 取首条 PASS
→ 写 `/tmp/zh-post-draft.txt` → `node post.js file ...` → 记 hash。

若 `source=original`：`daily` 只输出「请现场写」提示并停止，不自动发。
跑 `compose` 取素材包 → 写草稿 → `audit --original` → 人工确认 → 发布 → `log draft.txt original`。

## 审计规则

- 长度 15–100 字
- 禁鸡汤 / 解释腔 / 圈内黑话（青龙山、弱智吧、病友等）
- 禁 emoji / hashtag / 日期 / 广告词
- ≥2 分句且长度不齐
- 与已发帖 4-gram 重合 < 20%，hash 不重复
- 原创轨额外：与语料 4-gram 重合 < 25%

## 文件

| 文件 | 用途 |
|---|---|
| `compose_guard_zh.py` | 引擎：seed / pick / compose / audit / log / stats / daily |
| `post.js` | X 发布器（复用原英文账号脚本，未改动） |
| `state.json` | 历史发帖记录（本地，不入库） |
| `zh-corpus/` | 语料（本地下载，不入库） |
