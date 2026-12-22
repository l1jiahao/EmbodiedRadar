# arXiv 具身智能日报混合流水线：完整架构与迭代设计文档

> [!NOTE]
> 本文档完整记录 `EmbodiedRadar/` 当前版本的端到端流程、论文筛选与打分规则、论文数据结构、**本地 Python / DeepSeek API / 主模型三层分工**、实测基准与后续迭代切入点。所有密钥均仅存于本地受保护的 `.env`（`chmod 600`，已在 `.gitignore` 中忽略），本文档与代码不含任何明文密钥。

---

## 一、目录结构与运行方式

```text
EmbodiedRadar/
├── .env                        # 本地私有密钥（chmod 600，自动加载，不入库）
├── .gitignore                  # 忽略 .env / cache / outputs / __pycache__
├── config.json                 # 全局参数：板块、模型、并发、截断上限、输出路径
├── whitelist.json              # 可编辑白名单：机构、邮箱域名、知名 PI、顶会、关键词、排除词
├── pipeline.py                 # 主流水线（Stage 1 → 5）
├── render_report.py            # JSON → Markdown / HTML / A4 PDF（Chrome + Playwright）
├── PIPELINE_ARCHITECTURE.md    # 本文档
├── README.md                   # 快速上手说明
├── cache/                      # 中间缓存：arxiv_new_all.json、affiliations_cache.json、HTML
└── outputs/                    # 每日产物：digest_*.json / .md / .pdf、usage_report_*.json
```

**常用命令：**

```bash
# 1. 全量运行（自动加载 .env 中的 DEEPSEEK_API_KEY）
python3 EmbodiedRadar/pipeline.py

# 2. 跳过抓取，复用缓存重跑筛选与渲染
python3 EmbodiedRadar/pipeline.py --skip-fetch \
  --raw-json EmbodiedRadar/cache/arxiv_new_all.json \
  --aff-cache EmbodiedRadar/cache/affiliations_cache.json

# 3. 纯规则模式（0 LLM Token）
python3 EmbodiedRadar/pipeline.py --no-llm

# 4. 趋势归纳改用 deepseek-v4-pro（单篇抽取仍用 deepseek-flash）
python3 EmbodiedRadar/pipeline.py --use-pro-trends

# 5. 只生成 JSON 与 Markdown，跳过 Chrome PDF 渲染
python3 EmbodiedRadar/pipeline.py --no-pdf
```

---

## 二、端到端总流程

```mermaid
flowchart TD
    S1["Stage 1 · 本地抓取 (0 Token)<br/>arXiv /list/{cat}/new<br/>RO / CV / AI / LG / CL"] --> D1["去重合并 (new &gt; cross &gt; replacement)<br/>cache/arxiv_new_all.json"]
    D1 --> S2["Stage 2 · 预过滤 &amp; 单位解析 (0 Token)<br/>cs.RO 全量 + 其他板块关键词命中<br/>抓 /html/{id} 前 120KB"]
    S2 --> D2["cache/affiliations_cache.json<br/>作者块 / 邮箱域名 / 项目链接"]
    D2 --> S3["Stage 3 · 确定性规则打分 (0 Token)<br/>匹配 whitelist.json<br/>计算 rule_score 与排除旧文"]
    S3 --> S4A["Stage 4a · DeepSeek 并发 Map<br/>deepseek-flash (thinking: disabled)<br/>Top 95 新投/交叉 + Top 25 更新"]
    S4A --> V1["Python 反幻觉回验 (0 Token)<br/>key_numbers 原文子串比对<br/>词转数字 (zero..twenty)"]
    V1 --> M1["分层合并 (Tier 1 / 2 / Supp / Repl)<br/>final_score = rule_score + 0.6 × value_score"]
    M1 --> S4B["Stage 4b · 趋势与阅读路线归纳<br/>仅输入精简摘要 (1 次调用)"]
    S4B --> S5["Stage 5 · 模板渲染 (0 Token)<br/>render_report.py"]
    S5 --> O1["digest_*.json + usage_report_*.json<br/>digest_*.md + digest_*.pdf"]
    O1 --> L3["主模型抽检复核（可选）<br/>仅查预警项 / 边界论文 / 维护迭代"]
```

---

## 三、论文筛选与分层打分方式（精确规则）

### 3.1 抓取与去重（Stage 1）
- **覆盖板块**：`cs.RO`、`cs.CV`、`cs.AI`、`cs.LG`、`cs.CL`（在 [config.json](../config.json) 中配置）。
- **解析分区**：`New submissions`（`new`）、`Cross submissions` / `Cross-lists`（`cross`）、`Replacement submissions`（`replacement`）。
- **去重优先级**：同一 `arXiv ID` 跨板块出现时保留在 `seen_in`，主类别与分区按 `new` (0) < `cross` (1) < `replacement` (2) 取最高优先级。

### 3.2 具身候选预过滤（Stage 2）
- **标题排除黑名单**（`exclude_title_regex`）：先剔除明显非具身噪音（如 `\bBIM\b`、`\bfrom CT\b`、`\bMRI\b`、`\bconcept erasure\b`、`\bdrone delivery fleets\b`、`\bcardiac\b`、`\bangiograph`、`\bsurgical oncology\b`）。
- **新投 / 交叉入选**：
  - 凡在 `cs.RO` 中为 `new` 或 `cross` 的论文**默认全量进入候选池**；
  - 非 `cs.RO` 论文需标题或摘要匹配 `non_cs_ro_embodied_keywords`（含 `embodied`、`vla`、`vision-language-action`、`visuomotor`、`robot/robotic/robotics`、`manipulation`、`dexterous`、`grasp`、`bimanual`、`humanoid`、`quadruped`、`locomotion`、`whole-body`、`sim-to-real`、`vln`、`teleop`、`diffusion policy`、`world action model`、`affordance`、`tactile`、`physical ai`、`hand-object`、`spatial reasoning`、`spatial intelligence`、`world model`、`imitation learning` 等）。
- **更新稿（Replacement）候选**：单独进入 `cs.RO:replacement` 队列，不与当日首发混排。
- **HTML 单位抓取**：对候选论文请求 `https://arxiv.org/html/{id}` 前 `120,000` 字节，提取 `<div class="ltx_authors">`（若字符过短则回退截取 `<article>` 至 `Abstract` 之前的正文头部），同时用正则提取邮箱域名与项目/GitHub 链接（过滤 `arxiv.org`、`doi.org`、`orcid.org`、`openreview.net`），结果持久化到 `cache/affiliations_cache.json`。

### 3.3 确定性规则打分 `rule_score`（Stage 3）

从 [whitelist.json](../whitelist.json) 读取规则，匹配范围：`authors_block + comments`（机构、会议）、`email_domains`（机构邮箱后缀）、`authors`（重点学者姓名，采用**严格词边界正则**避免如 `Richeng Jin` 误命中 `Heng Ji` 或 `Ningyue Wang` 误命中 `Yue Wang`）：

| 命中条件 | 分值计算 | 说明 |
| :--- | :--- | :--- |
| **Tier 1 机构或邮箱域名** | `+4`（每多命中 1 个 +1，上限 `+6`） | 如 Meta、NVIDIA、CMU、UC Berkeley、ETH、清华、北大、上交、浙大、NTU、NUS、HKUST、MBZUAI、Galbot、卓驭、CASIA、TRI 等 |
| **Tier 2 机构或邮箱域名** | `+2`（每多命中 1 个 +1，上限 `+3`） | 如 Imperial、MIT CSAIL、UMich、UCSD、UCLA、USC、UCI、TUM、LAAS-CNRS、IIT、SNU、KAIST、Huawei、Xiaomi、Sony、Honda、BIGAI、ShanghaiTech、HIT 等 |
| **重点学者 PI 命中** | `+3`（每多命中 1 位 +1，上限 `+6`） | 约 140+ 位机器人/视觉/具身领域知名学者 |
| **顶会 / 顶刊录用** | `+3` | 仅在 `comments` **不含** `submitted` / `under review` / `preprint` 时识别（`ICLR/ICML/NeurIPS/CoRL/RSS/ICRA/IROS/CVPR/HRI/AAAI/RA-L/IJRR/T-RO/Science Robotics` 等） |
| **附带项目页 / 代码链接** | `+0.5` | 从 HTML 作者栏或摘要抽取 |
| **位于 `cs.RO` 板块** | `+1` | 主板块或交叉含 `cs.RO` |
| **疑似往年旧文重投** | 直接剔除 | `comments` 同时命中 `200x–2024` 与 `published/proceedings/rss/icra/iros/cvpr` |

### 3.4 送入 DeepSeek 的截断与最终分层（Stage 4 & 5）
- **送入 LLM 预算上限**（在 [config.json](../config.json) 控制）：
  - 新投/交叉：按 `rule_score` 降序取前 `max_new_cross_for_llm = 95` 篇；
  - 更新稿：筛选 `rule_score >= 3.0` 后取前 `max_repl_for_llm = 25` 篇。
- **LLM 过滤与综合分**：
  - 若 DeepSeek 返回 `is_embodied == false` 或 `is_reprint == true`，直接剔除；
  - 综合分：`final_score = rule_score + 0.6 × value_score`（`value_score` 为 DeepSeek 1–5 分评估）。
- **最终四档分流**（按 `final_score` 降序分配）：
  - **Tier 1（上限 `28` 篇）**：`(命中 T1 机构/邮箱 且 (命中 PI 或 顶会 或 rule_score ≥ 8.0))` **或** `(命中 PI 数 ≥ 2)`；
  - **Tier 2（上限 `28` 篇）**：`(命中 T1 机构/邮箱 或 顶会 或 PI)` **或** `(命中 T2 机构/邮箱 且 final_score ≥ 5.0)`；
  - **补充关注 Supplementary（上限 `16` 篇）**：`命中 T2 机构/邮箱` **或** `value_score ≥ 4`；
  - **重要更新 Replacements（上限 `16` 篇）**：独立来自 `cs.RO:replacement` 候选池并按 `final_score` 取 Top 16。

---

## 四、每篇论文采集与产出的信息结构

### 4.1 原始与 HTML 增强信息（本地 0 Token）
- **arXiv 列表字段**：`id`、`url`、`title`、`authors[]`、`subjects`、`comments`、`abstract`、`section`、`source_cat`、`seen_in[]`
- **HTML 增强字段**（`affiliations_cache.json`）：`status`（`ok` / `http_404` / `err_*`）、`authors_block`（前 1400 字符）、`email_domains[]`（最多 10 个）、`links[]`（最多 3 个非 arXiv 项目/GitHub 链接）
- **规则打分字段**：`rule_score`、`matched_t1_orgs[]`、`matched_t2_orgs[]`、`matched_emails[]`、`matched_pis[]`、`venue`、`is_likely_old`

### 4.2 DeepSeek 单篇结构化输出 Schema
调用参数：`model="deepseek-flash"`、`response_format={"type":"json_object"}`、`temperature=0.1`、`max_tokens=500`、**`thinking={"type":"disabled"}`**（关键：默认思考模式会吃光 `max_tokens` 导致截断！）。

输入给 DeepSeek 的精简 Prompt 字段（控制长度省 Token）：`ID`、`Title`、`Authors`（前 12 人）、`Comments`、`EmailDomains`、`HTMLHeaderSnippet`（前 650 字符）、`Abstract`（前 1800 字符）。

严格 JSON 输出字段：

```json
{
  "is_embodied": true,
  "is_reprint": false,
  "sub_topic": "VLA 与通用策略 | 世界模型与 WAM | 灵巧手与触觉 | 人形与腿式控制 | Agentic 与具身导航 | 3D 感知与评测基准 | 具身安全与诊断 | 其他具身方向",
  "title_short": "简短英文标题或缩写 (<=42 字符)",
  "affiliations_norm": ["规范化机构名（最多 5 个，原文无则留空）"],
  "highlight_cn": "1-2 句中文方法创新 + 关键定量结果 (<=115 字)",
  "key_numbers": ["99.1%", "45.5 ms", "3.9x"],
  "value_score": 4
}
```

### 4.3 反幻觉校验与最终输出 Schema
- **数字回验（`verify_numbers_against_source`）**：将原文 `abstract + comments` 先做英文数词归一化（`zero`–`twenty` → `0`–`20`）与去逗号/空格，逐项核查 `key_numbers` 中的每个数字核心是否真实出现在原文中；未匹配项写入 `hallucination_warnings[]`，并在 Markdown / PDF 中自动打上 `待核对数字` 红色徽章。
- **最终产物**：
  - `digest_<date>.json`：包含 `listing_date`、`meta`、`stats`、`trends`（4 条）、`reading_route`（4 条）、`tier1`、`tier2`、`supplementary`、`replacements`（每篇仅含精简字段，不含长 `abstract` 与 `authors_block`）、`llm_usage`。
  - `usage_report_<date>.json`：`fast_model`、`calls`、`errors`、`prompt_tokens`、`cache_hit_tokens`、`completion_tokens`、`papers_with_num_warnings`、`elapsed_sec`。
  - `digest_<date>.md` & `digest_<date>.pdf`：由 [render_report.py](../render_report.py) 依据 `digest_<date>.json` 一次性渲染，含动态矢量漏斗 SVG、会议徽章、页眉页脚与全部可点击超链接。

---

## 五、三层分工矩阵（本地 Python vs DeepSeek vs 主模型）

| 执行层 | 负责任务 | **不**负责什么 | Token 消耗 | 设计理由 |
| :--- | :--- | :--- | :--- | :--- |
| **层 1 · 本地 Python** | 抓 arXiv `/new` 与 `/html`、去重、正则过滤、白名单打分、JSON Schema 校验、数字原文回验、渲染 Markdown / HTML / A4 PDF | 复杂语义判断、中文总结归纳、新学者发现 | **0 LLM Token** | 确定性任务绝不浪费模型；HTML 与 PDF 模板一次写好长期复用 |
| **层 2 · DeepSeek API**（`deepseek-flash`；趋势可选 `deepseek-v4-pro`） | 并发处理 120 篇摘要：语义去噪（`is_embodied`/`is_reprint`）、8 类子方向归类、脏格式单位规范化、中文亮点与关键数字抽取、1 次精简趋势/阅读路线初稿 | 凭记忆猜未提及的机构名声、直接决定最终排版、写死代码 | **低价批处理**（实测约 11.5 万 input + 1.9 万 output / 天，且有 Cache 命中） | 适合“大输入 → 短结构化输出”的 Map 阶段，彻底隔绝原始摘要污染主模型上下文 |
| **层 3 · 主模型（我）** | 架构设计与脚本迭代、维护 `whitelist.json`、排查抓取/API 异常、**仅抽检**预警项与边界论文、必要时精修跨论文洞察或做单篇论文精读拆解 | 通读几百 KB 原始摘要池、重复手写整份 Markdown/HTML、用 `google_search` 盲搜几百篇单位 | **极低**（只读预警与精简摘要） | 把高成本强推理能力留给“判断、纠偏与工程迭代” |

### 实测基准（`2026-12-21` 批次 · 1,043 篇去重论文）

| 指标 | 优化前（默认开启思考） | 优化后（`thinking: disabled`） | 变化 |
| :--- | :---: | :---: | :---: |
| API 调用次数 | 270（含重试） | **121**（120 抽取 + 1 趋势） | **-55%** |
| JSON 报错次数 | 60 | **0** | **100% 成功** |
| Prompt tokens | 264,805 | **115,002**（Cache 命中 29,184） | **-57%** |
| Completion tokens | 129,766 | **18,876** | **-85.5%** |
| 总耗时（含渲染 PDF） | 265.04 s | **30.13 s** | **快 8.8×** |

---

## 六、已知局限与后续迭代路线图

基于 `2026-12-21` 实测抽检，以下几处最值得你在后续版本中迭代：

1. **单位解析兜底**：少数论文 arXiv HTML 为 404 或作者栏未内联单位（如 `Solis`、`DexPrism`）。
   - *迭代方向*：在 [pipeline.py](../pipeline.py) 的 `extract_aff_html()` 失败时增加 PDF 第 1 页纯文本提取回退（安装 `pypdf` 或 `poppler-utils`），避免退回 `google_search`。
2. **全景手册 / 综述易被 `is_embodied` 误杀**：例如 662 页空间智能手册 `2612.31362` 在实测中被 `deepseek-flash` 过滤掉了。
   - *迭代方向*：在 `EXTRACT_SYSTEM` 中显式补充“空间智能、3D/4D 世界建模综述或具身相关全景手册应设 `is_embodied: true`”，或为 `matched_pis >= 3` 的高关注论文增加保底免误杀规则。
3. **Tier 1 排序与 `tier1_target_max` 配额**：实测修复 PI 词边界前，个别误命中拉挤了 Meta `RoLT`（`2612.30082`）、NVIDIA `SAM-FoundationX`（`2612.29622`）、卓驭 `WorldWalker`（`2612.30215`）等名额；虽已修复 PI 词边界，但后续可进一步调整：
   - 在 [config.json](../config.json) 放宽 `tier1_target_max`（如 32）或对顶级机构（Meta/NVIDIA/Google/Stanford/Berkeley/CMU/ETH/清北等）单独提升权重。
4. **进一步缩小主模型复核输入**：当前 `digest_*.json` 约 `108 KB`（主要因为保留了每篇最多 14 位作者与全量字段）。
   - *迭代方向*：额外输出一个 `review_summary_<date>.txt`（仅含预警项 + Tier 1 标题/单位/分值，约 6–8 KB），方便主模型每天一眼完成 QA 复核。
5. **PDF 分页与趋势模型**：当前自动生成的 PDF 为 10 页（286 个可点击链接）；后续可微调 [render_report.py](../render_report.py) 的表格间距压至 8 页左右，并可对比 `--use-pro-trends` 使用 `deepseek-v4-pro` 生成趋势洞察的质量差异。
6. **定时自动化与白名单运营**：配合 `/schedule` 设成工作日早晨定时执行（注意 arXiv 公告时间通常在周日至周四美东 20:00 ≈ 新加坡时间次日 09:00），并按你实际关注的方向（如纯 VLA / 灵巧手 / 人形控制）动态增删 [whitelist.json](../whitelist.json)。
7. **安全与用量**：当前 `.env` 已设 `chmod 600` 并加入 `.gitignore`，后续如在 DeepSeek 后台设定月度额度上限或轮换密钥，直接覆盖更新 `EmbodiedRadar/.env` 即可，无需改动代码。
