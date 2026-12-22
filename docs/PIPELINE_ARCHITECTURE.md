# EmbodiedRadar v2：质量主导两阶段具身智能论文雷达架构文档

> [!NOTE]
> 本文档记录 `EmbodiedRadar v2` 的完整端到端流程、防漏杀与反灌水评分公式、Canonical 白名单设计、**Stage A 质量初筛 + Stage B 正文五段式精读**架构、实测基准与运行方式。所有密钥仅存于受 `.gitignore` 保护的本地 `.env`（`chmod 600`），不入库。

---

## 一、核心升级概览（v1 → v2）

| 痛点 | v1 旧架构 | v2 现行架构 |
| :--- | :--- | :--- |
| **板块与更新盲区** | 仅 5 板块，非 `cs.RO` Replacement 全丢，仅 `/new` | 扩展至 **7 板块**（新增 `eess.SY`、`cs.GR`），捕获**全板块具身 Replacement**，新增 `--recent` 断点补抓 |
| **HTML 404 / 破损掉分** | 仅抓 HTML5，失败即丢单位且易在 Top 95 截断 | 新增 **PDF 第 1 页纯文本回退**（兼容 LaTeXML `Affiliation: [` 破损占位与大体积 PDF），放宽 Stage A 截断至 **260 篇** |
| **白名单刷分与误撞** | 别名+域名重复计分（单校 +6、T1+T2 叠加 +9）；短词扫 `comments` 误撞 `fair`/`meta`/`1x`/`hit`；重名 PI 不查机构；Workshop 与主会同权 | **Canonical Org 去重封顶**（每机构只计一次，上限 2.0）；短词仅在作者块区分大小写；邮箱加 `.` 边界；高重名 PI **绑定机构核验 + 按作者位去重 + Unicode 去重音**；按子句**剔除 Workshop**并区分顶会档位 |
| **唯出身论压倒质量** | `rule_score`(最高 19.5) 碾压 `0.6×value`(仅 0.6–3.0)；Tier 1 锁死 T1 机构且无内容门槛 | **内容分主导**：`final = content(0–10) + 0.55×prior(0–5)`；分维度锚点 Rubric（相关/创新/扎实）+ 反灌水扣分；**Tier 1 设内容硬门槛且开放黑马直通** |
| **看不懂动机与缺陷** | 仅喂 Abstract，输出 <=115 字一句话，渲染层硬切片截断 | **Stage B 自动抓 Tier 1 正文（HTML5/PDF）** `Intro + Method + Experiments + Limitations`，输出**五段式精读卡**（明确拆出【作者自述】与【审稿视角】）；Tier 2/Repl 完整结构化零截断 |

---

## 二、端到端两阶段流程

```mermaid
flowchart TD
    S1["Stage 1 · 7 大板块抓取 (0 Token)<br/>cs.RO / CV / AI / LG / CL / eess.SY / cs.GR"] --> S2["Stage 2 · 预筛 + HTML5 &amp; PDF 首页单位提取<br/>cs.RO 全量 + 非 RO 关键词/明确 PI 放行 + 全板块具身 Repl"]
    S2 --> S3["Stage 3 · Canonical 有界先验打分 (0–5.0)<br/>去重机构(≤2.0) + 核验 PI(≤1.5) + 主会顶会(≤1.2) + 真项目链(≤0.3)"]
    S3 --> S4A["Stage A · DeepSeek Flash 广覆盖 Rubric 初筛<br/>最多 260 新投/交叉 + 35 更新<br/>6 大核心聚焦 + 3 维打分 + 反灌水扣分 → content_score(0–10)"]
    S4A --> GATE["质量硬门槛分层<br/>final = content + 0.55 × prior<br/>Tier 1 (10–15) · Tier 2 (15–20) · Repl (≤10)"]
    GATE --> S4B["Stage B · Tier 1 正文五段式深度精读<br/>HTML5/PDF 抽 Intro/Method/Exp/Limitations<br/>输出：问题与动机 · 方法 · 效果 · 贡献 · 作者自述/审稿缺陷"]
    S4B --> VER["原文数字回验（含小数↔百分数 &amp; 词转数字）<br/>+ 趋势与阅读路线归纳"]
    VER --> S5["渲染输出<br/>digest_*.pdf / .md / .json + review_summary_*.txt (~6 KB)"]
```

---

## 三、核心打分与分层公式

### 3.1 有界先验分 `prior_score`（0.0 – 5.0）
- **去重机构分（上限 2.0，不叠加 T1+T2）**：命中 ≥2 家 T1 机构 `+2.0`；1 家 T1 `+1.6`；否则 ≥2 家 T2 `+1.1`；1 家 T2 `+0.9`。
- **核验 PI 分（上限 1.5，按作者位去重）**：命中 ≥2 位核验 PI `+1.5`；1 位 `+1.0`。高重名学者须同时匹配所属机构提示词。
- **主会顶会分（上限 1.2，子句级剔除 Workshop/Submitted/Extended Abstract）**：Flagship（`Science Robotics` / `Nature MI` / `RSS` / `CoRL` / `IJRR` / `T-RO` 或顶会 `Oral/Spotlight/Best Paper`）`+1.2`；常规顶会（`ICLR/ICML/NeurIPS/CVPR/ICCV/ECCV/ICRA/IROS/RA-L`）`+0.8`；次级（`AAAI/HRI/WACV`）`+0.3`。
- **真代码/项目页分（上限 0.3）**：仅认可 `github.com/org/repo`、`huggingface.co/org/item`、带子路径项目页或域名与标题重合的站点，过滤作者个人主页与 `*.github.io/*.github.io` 镜像。

### 3.2 内容质量分 `content_score`（0.0 – 10.0）
由 Stage A `deepseek-flash` 按严格锚点 Rubric 输出：
- `relevance_score`（1–5）：与 6 大核心方向（VLA/通用操作、世界模型/WAM、灵巧手/触觉、人形/腿式控制、具身 Agent 与规划、具身评测与安全）的贴合度；纯自动驾驶、纯无人机避障飞行、纯农业分割、纯 HRI 问卷/政策、纯数学/NLP 直接判 `is_core_embodied: false`。
- `novelty_score`（1–5）：方法创新与洞见深度。
- `rigor_score`（1–5）：真机验证、强基线定量对比与消融完整度。
- `fluff_flags`：显式扣分特征（`sim_only_minor_gain` / `vlm_prompt_wrapper` / `weak_or_no_numbers` / `incremental_tweak` 每项 `-0.85`；`narrow_niche_or_offtopic` `-1.2`；`survey_or_position` `-0.25`）。

$$\text{content\_score} = \text{clip}_{[0,10]}\Big(0.9\cdot\text{novelty} + 0.8\cdot\text{rigor} + 0.3\cdot\text{relevance} + 0.4\cdot\mathbb{I}_{\text{real}} + 0.15\cdot\mathbb{I}_{\text{oss}} - \text{penalty}\Big)$$

- **前沿方向与大模型加成 `frontier_bonus`（0.0 – 1.05，在 `config.json` 中可调）**：
  - 方向加权：`世界模型与 WAM (+0.55)`、`VLA 与通用操作 (+0.50)`、`具身 Agent 与规划 (+0.50)`、`灵巧手与触觉 (+0.20)`、`具身评测与安全 (+0.15)`、`人形与腿式控制 (+0.0)`；
  - 大模型/基础模型融合加权：Stage A 识别 `uses_foundation_model == true`（深度结合 VLM/LLM/视频基础模型/世界基础模型/前沿编码智能体）时 `+0.50`，并在报告中标注紫色 `基础模型/FM` 徽章；
  - Tier 1 分组固定按 **`世界模型与 WAM → VLA 与通用操作 → 具身 Agent 与规划 → 灵巧手与触觉 → 人形与腿式控制 → 具身评测与安全`** 顺序前置展示。

$$\text{final\_score} = \text{content\_score} + 0.55 \times \text{prior\_score} + \text{frontier\_bonus}$$

### 3.3 质量硬门槛分层
- **Tier 1（10–15 篇 · 五段式正文精读）**：必须同时满足 `relevance >= 4`、`novelty >= 4`、`rigor >= 3`、`content_score >= 7.5` 且无 `narrow_niche_or_offtopic`（无机构出身硬锁，黑马可直通）；小日不足 10 篇时温和放宽至 `content_score >= 6.8`。
- **Tier 2（15–20 篇 · 结构化速览）**：剩余论文中满足 `relevance >= 3` 且 `content_score >= 5.8`，按 `final_score` 取 Top 20。
- **Replacements（≤10 篇 · 重要更新精选）**：全 7 板块具身更新稿中满足 `relevance >= 4` 且（`content_score >= 6.8` 或录用主会顶会），按 `final_score` 取 Top 10。

---

## 四、实测基准与定时邮件投递（`2026-12-22` · 2,418 篇去重论文）

- **去重抓取**：7 板块共 2,418 篇（1,552 New+Cross + 866 Replacements）
- **Stage A 评估**：295 篇（260 New+Cross + 35 Replacements），去噪留存 168 篇核心具身，0 报错
- **Stage B 正文精读**：15/15 篇 Tier 1 全部拿到正文节选（14 篇 HTML5 + 1 篇 PDF 回退），100% 检出 Limitations/Conclusion 段落；其中 5 篇世界模型/WAM、7 篇 VLA、1 篇具身 Agent 置顶排在最前
- **反幻觉数字回验**：全部 45 篇入选论文 **0 篇预警**
- **用量**：总计 311 次 `deepseek-flash` 调用，Prompt 620,744 tok（Cache 命中 329,856），Completion 99,816 tok
- **自动邮件投递**：内置零依赖 [send_email.py](../send_email.py)（`python3 pipeline.py --send-email`），自动发送内联样式 HTML 精读摘要 + A4 PDF 附件，并带 `last_sent_date.txt` 同批次防重发保护；GitHub Actions 默认定在 `23:30 UTC Mon–Fri`（新加坡次日 **07:30 AM**，早 8 点前稳定送达）。
