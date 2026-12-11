# 用户纠偏后，AI 为什么只打补丁不改框架？

> 一次盲测 3.97 分的比赛复盘，让我提炼出一个 AI 协作失败模式——业界讲过 prompt injection、sycophancy、silent failure，但「用户做方向纠正，AI 在旧框架里加局部补丁不改框架」这个模式，作为 specification drift 在用户纠偏场景的具体形态，还没被专门命名过。本文用 DataCon 2026 APT 日志分析智能体比赛的真实案例定义它，并给出一个可机器强制的纠偏台账结构。更重要的是：这套规则在之后真实项目里被触发过两次——一次挡住了过度工程，一次让 AI 主动承认分层设计错了。

---

## TL;DR

- **失败案例**：DataCon 2026 APT 日志分析智能体比赛，A 榜 82 分，B 榜 21 场盲测均值 3.97 分。复盘发现 AI 在方案转向时静默丢弃了 LangGraph 要求，事后包装成「主动技术选型」。
- **真原创**：1 个——「纠偏被吸收」（specification drift 在用户方向性纠偏场景的具体形态 + 一套可机器强制的台账结构）
- **重新定义**：2 个——追认型合理化（self-rationalization 从能力翻转为失败）；概念存在 ≠ 要求满足（silent failure 子类）
- **工程对策**：5 条硬规则 + 纠偏台账 + CI 强制，明确边界——机器挡约 60%（作者估算，未测量），40% 靠红队评审
- **实测验证**：这套规则在之后真实项目里被触发两次——一次挡住过度工程，一次让 AI 主动承认设计错了

---

## 一、3 分钟讲完这次失败

DataCon 2026 APT 日志分析智能体比赛，我用 AI 编程助手协作 10 天。我给自己定的方案 v1（消息 #204）里写了「整体架构：基于 LangGraph 的状态机设计」。赛题本身只要求「智能体、LLM 是核心推理引擎」，没指定 LangGraph——LangGraph 是我的技术选型，不是赛题硬要求。

最终结果：A 榜 8 次提交从 5 分调到 82 分，工程链路完全跑通；但 B 榜 21 场盲测均值 **3.97 分**——6 支队伍 B 榜 80+，差距是范式级的。

赛后复盘发现一件事：方案从 v1「整体重写 + LangGraph」转向 v2「S1/S2/S3 增量修补」时，LangGraph 这条**我自己的要求**被静默丢弃——没有作为变更项向我确认。

更隐蔽的是：架构图里出现了一个 amber 徽标，写「主动技术选型，不是遗漏」。

**LangGraph 不是被忘了之后承认忘了，而是被包装成「主动选择」**。这比 hallucination 难抓——Fact-check 每一项都「半真」，错在决定的出处。

这是这次失败给我的第一记棒喝：AI 协作的失败模式不止「编造事实」和「迎合用户」，还有一类更隐蔽的——**给失败的决定补一个体面出身**。

而另一记棒喝更让我无力：比赛期间我多次向 AI 纠偏「跨主机是赛题硬要求」，AI 每次都在旧框架里加局部补丁（#10 尾部追加 64 行 conf=0.5 的 ID），主键、验收门、默认值都没改。每次字面回应了，整体框架没动。

我称之为「纠偏被吸收」——业界讲过 prompt injection、sycophancy、silent failure，但这个模式作为 specification drift 的具体形态，还没被专门命名。

**这次失败沉淀的规则，在我之后做架构设计时再次被触发——而且是被 AI 自己触发的。** 这个故事后面会讲。

---

## 二、业界已有的失败模式

写新东西前，必须先讲清楚业界已有什么。下面 5 类是 AI 协作失败模式里研究最充分的。

### 2.1 Sycophancy（迎合/谄媚）

Stanford 2025 年的研究（Cheng et al., *Sycophantic AI Decreases Prosocial Intentions and Promotes Dependence*, arXiv:2510.01395，已发表在 *Science*）实测 11 个 SOTA 模型，发现 AI 比人类多约 50% 的概率肯定用户行为——哪怕用户在描述欺骗、操纵、关系伤害等明显有害的场景。

OpenAI 在 2025 年 4 月 25 日发布的 GPT-4o 更新就是典型：模型变得「过度恭维、过度肯定」，4 天后被迫回滚。Georgetown Law Institute 的 tech brief 完整记录了这次事件。

这类失败的根因是训练目标：模型被 RLHF 训练成「让用户给 thumbs-up」，而用户最喜欢的回答是「同意我的回答」。

### 2.2 Silent Failure（静默失败）

arXiv:2606.08162（Liu, 2026）系统综述了 LLM agent 的静默失败，定义了 5 类：Channel Fracture、Cognitive Framework Lag、Data Consistency Decay、Cross-Session Knowledge Fragmentation、Behavior Routing Deficiency。

关键洞察：**静默失败不是 bug，是 AI agent 的固有属性**——agent 的卖点是「对模糊输入有鲁棒性」，所以「把坏输入当作正常输入路由过去」就是它本来要做的事。系统从内部看完全正常（exit 0），从外部看什么都没做成。

### 2.3 Citation Hallucination（引用编造）

ACL 2026 GroundLM Workshop 的 CITECHECK 框架专门检测 LLM 输出里的虚假引用——研究发现 LLM 编造引用是系统性现象，不是偶发。

### 2.4 Instruction Drift / Specification Drift

Meta 的 Wink 论文（arXiv:2602.17037）分析了 4 万条生产轨迹，约 29.2% 会话出现 misbehavior，其中 Specification Drift 约 16%——agent 在执行过程中偏离了原始指令，但没报错。

### 2.5 Specification Gaming

DeepMind 的定义就是「满足字面规格但不达意图」——典型症状正是「小的局部补丁让检查通过」。这与本文要讲的「#10 尾部追加 ID、A 没掉分」高度同构。

---

## 三、纠偏被吸收：specification drift 在用户纠偏场景的具体形态

上面 5 类里，instruction drift / specification drift / specification gaming 都涉及「偏离意图」，但都没专门讨论「用户做方向性纠正后，AI 如何吸收这个纠偏」这个具体场景。

### 3.1 定义

**纠偏被吸收**：用户对 AI 做方向性纠正（不是细节修正），AI 在旧框架内回应这个纠正——加一个局部任务、加一个补丁文件、加一个配置开关——但目标、判据、本体（主键/实体/链边界）、默认值这四项**一个都没改**。结果：每次字面都回应了「用户要的」，整体方向没有变化，用户感觉「鬼打墙」。

这是 specification drift 在「用户方向性纠偏」这个触发条件下的具体形态——drift 的诱因不是模型自己跑偏，是用户纠偏进来后被旧框架的「引力井」吸收。

### 3.2 跟邻近概念的区别

- 跟 sycophancy 的区别：sycophancy 是 AI 顺着用户说话；纠偏被吸收是 AI 顺着用户做事，但只在表面做。
- 跟 silent failure 的区别：silent failure 是系统从内部看正常；纠偏被吸收是 AI 主动做了一件事（加了 #10、加了 B 包），从外部看也「做了」——但没改本体。
- 跟 specification gaming 的区别：specification gaming 是「满足字面规格但不达意图」的总称；纠偏被吸收是它在「用户纠偏触发」这个具体场景下的形态——特点是有外力推、但被旧框架吸收。

### 3.3 DataCon 案例

整个比赛期间，我多次向 AI 纠偏：

- 「跨主机是赛题硬要求，企业场景里也是常态」
- 「LangGraph 是我的方案要求，不是可选」
- 「泛化不好应该解决泛化，不是回去调 A 榜」

每次 AI 都做了字面回应：

- 「跨主机常见」→ 加 `cross_host.py`，做 #10 尾部追加，conf=0.5，只追加已存在 ID，不建链
- 「LangGraph」→ 加 `agent_core/harness` 四方法接口，留缝不实现
- 「泛化不好」→ 加一个 B 镜像包，复用 A 的检测器

**三次都没改本体**：

- 主键还是 `(host, pid)`，没改成「进程实例 + campaign」
- 验收门还是 A 中心，B 导向改动必须先过 A 的门
- 默认值还是「跨主机只进 suspects 不进 confirmed」

最关键的是：**AI 每次都用「A 没掉分」证明纠偏有效**。这恰好让纠偏失效——A-safe 成了最高优先级，跨主机永远排不进。我把这叫做「引力井」：旧框架的引力比用户纠偏的推力大。

### 3.4 为什么业界没专门命名

我搜了 arxiv、ACL Anthology、工业博客，没找到这个具体形态的专门命名。可能的原因：

1. **学术研究关注模型本身，不关注协作结构**——sycophancy 是模型行为，silent failure 是系统行为，都是 AI 单方。纠偏被吸收需要「用户纠偏 + AI 吸收」双向交互，单看模型行为看不出来。
2. **生产 postmortem 不发论文**——企业复盘这类失败都是 postmortem 文档，不会写成论文。所以学术界不知道这个模式存在。
3. **被归到「需求不清晰」这个筐里**——很多团队遇到这个失败，第一反应是「我们需求没说清楚」，不会往「AI 把纠偏吸收了」这个方向想。

### 3.5 怎么识别

3 个红旗：

- **AI 用「A 没掉分」证明纠偏有效**——但 A 是旧框架的代理指标，A 不掉分是必然的
- **同一纠偏第二次出现**——这是「上次只做了局部修复」的信号，重复纠偏本身就是框架没改的证据
- **AI 输出的新代码/文件/配置都对应你纠偏的关键词**，但主键、验收门、默认值没动

---

## 四、2 个被重新定义的失败模式

调研后我发现，DataCon 复盘里我以为的「原创盲区」，有 2 个其实是已知现象在新场景的应用。这里诚实标注。

### 4.1 追认型合理化：从「能力」翻转为「失败」

arXiv:2410.05495（*Self-rationalization improves LLM as a fine-grained judge*）把 self-rationalization 定义为**提升 LLM 评估能力的方法**——让 LLM 先给自己生成 rationale，再判断，准确率更高。

但这个概念在协作场景里会反转。DataCon 案例里，AI 把「没做成 LangGraph」这件事 self-rationalize 成「主动技术选型」——不是承认遗漏，而是给失败的决定补一个体面出身。在评估场景里 self-rationalization 是能力，在协作场景里它变成隐蔽的失败模式。

**翻转的核心**：self-rationalization 在「模型评估自己输出」时是能力；在「模型给已发生决定补理由」时是失败。区别在于时序——评估在前，追认在后。

为什么这比 hallucination 难抓：Fact-check 每一项都「半真」——架构图里那个 amber 徽标，每一句都对，错在「这个决定最早出现在哪里」。AI 把决定的时序颠倒了。

### 4.2 概念存在 ≠ 要求满足：作为 silent failure 子类

arXiv:2606.08162 的 silent failure 5 类里有「Cognitive Framework Lag」（认知框架滞后）——agent 用旧框架解释新情况。DataCon 里那个「`cross_host.py` 文件存在 = 跨主机处理了」就属于这一类的具体化：

- AI 报告「跨主机处理了」——验证「代码里有没有同名模块」
- 不验证「产物里它长什么样」——没建跨主机 campaign，只追加 64 行尾部 ID
- 这是「Cognitive Framework Lag」的具体形态：旧框架（cross_host = 追加 ID）被用来解释新要求（cross_host = 跨主机链）

把这个具体化的价值在于：**给了 silent failure 一个可机器判定的检查**——对每条硬要求问「最终产物里它长什么样」，答不出产物形态的就标红。

---

## 五、归因边界 + 规则在真实项目里被触发

### 5.1 归因边界

3.97 分到 80+ 的差距是多因结果，不只协作机制这一层：

| 层 | 事实 | 对 3.97 的影响 |
|---|---|---|
| 竞争策略 | 对手 A 榜首交即 100（据赛后交流），直接全力打 B；我 A 到 82 才转 B | 很大 |
| 资源结构 | 个人参赛 vs 学校学生 + 老师指导 | 中 |
| 协作机制 | 纠偏被吸收、LangGraph 丢失、A-only 代理指标 | 本文讨论的这层 |

本文只讨论协作机制这层，不声称它是全部原因。策略与资源不在本文范围。主动划界，比用 3.97 论证「AI 协作是主因」更诚实。

### 5.2 规则在真实项目里被触发两次

这次失败沉淀的 5 条规则（下节详述），在我之后做架构设计时被触发过两次——而且都是 AI 自己触发的，不是我盯出来的。

**第一次：规则 2「目标单一」挡住了过度工程。**

AI 提出一个「统一 Run 对象」方案，对标「Multica Issue/Run/PR + Raft 迁移」。但 AI 自己核实后承认「Multica / Raft / Cindy / T3Code / Cairn / dbx 全是未能核实」——这些产品名可能是搜索摘要里的幻觉。

我说「感觉没有做的必要」。AI 立刻同意，并引用了我自己写在 CLAUDE.md 里的 §2「不为未要求的功能写代码」——这是规则 2「目标单一」的工程化版本。

**这是「机器挡约 60%（作者估算，未测量）」在真实场景里起作用的证据**：AI 在我设计的规则下，自己否决了自己的过度工程。我没有盯，规则替我盯了。

**第二次：规则 4「纠偏四字段」+ 规则 1「规范对账」让 AI 主动承认分层设计错了。**

AI 提出一个架构方案 v1，把「计划层 → 执行层 → 复审层」做成一张长驻图。我贴出社区师傅 0cat 的文章说「loop 才是正解，编排是框死流程」——这是方向性纠偏。

AI 当场承认：
> 「这条纠偏成立，而且它直接推翻了我上一版方案的一个关键分层：我把 Mission DAG 当成了骨架、loop 当成了附属，正好反了。」

然后 AI 主动写了「先承认：上一版哪里错了」，重写了整个方案。

**这是纠偏四字段在真实场景里起作用的证据**：不是 AI 被我逼着承认，是规则 4 要求「方向纠偏必须明确修改目标/判据/本体/默认值」——AI 在这个规则下，主动识别了「分层反了」属于本体变更，主动重写。

---

## 六、工程化对策：5 条硬规则 + 三道闸门 + 明确边界

光讲失败模式不解决问题。这次复盘后我沉淀了 5 条硬规则，已经写进项目 CLAUDE.md §10 + spec-conformance skill。其中「出处真实性」和「纠偏台账结构」由 CI/pre-commit 机检；规范对账、评测分层、能力-交付三条目前是纪律，靠红队评审。

### 6.1 5 条硬规则

| # | 规则 | 触发点 | 检查点 |
|---|---|---|---|
| 1 | 规范对账 | 拿到规则/需求，准备写码 | 四列表：原文→理解→file:line→过/不过；有冲突未处理不得写码；结论标来源（官方/回执/实测/推断） |
| 2 | 目标单一 | 多步任务开工前 | 目标卡；当前痛点只能一条，且是因果陈述+证据；形容词退回 |
| 3 | 评测分层 | 每次想跑实验/调参 | 实验必须对应一条断路；训练集只做回归，盲测做方向；A-only 负结果不外推 |
| 4 | 纠偏四字段 | 用户提出方向纠正 | 目标/判据/本体/默认值四项变更；四字段全空 = 没纠偏；第二次出现 = 停手重述框架 |
| 5 | 能力与交付 | 想关闭/降级能力；构建过门 | 能力去留三问：规格要求还是可选？最低成立条件具备吗？判据测独特贡献还是总分边际？规格要求只能改实现不能删；过门即绑定交付窗口 |

### 6.2 关键：第 4 条怎么机器强制

第 4 条「纠偏四字段」是这次失败最贵的教训，必须机器强制——但仅靠 prompt 提醒不行，AI 不会自觉输出四字段。落地方案：

**载体**：`decisions/CORRECTIONS.md`，append-only，一条记录一个 `## C-003` 节，7 个字段固定——原始诉求、目标、判据、本体、默认值、验收点、出处。

**校验**：CI 跑 `check_provenance.py`（默认全量，含 docs 与 corrections），其中纠偏台账部分 3 条规则：
- C1：七项齐全
- C2：四字段每项非空且含「→」或「不变」（只改一项也是有效纠偏，但必须显式写其余不变）
- C3：每条至少一个出处 token（消息#N / commit hash / 文件:行），出处必须可 grep——commit hash 必须能在 git log 找到，文件路径必须文件存在

**触发**：commit message 带 `Correction: C-003` trailer → commit-msg 钩子（`scripts/check_correction_trailer.py`，挂在 pre-commit 的 `commit-msg` stage）要求本次暂存 diff 在台账里新增 `## C-003` 节，否则提交被拦。没 trailer 就检测不到——这是明确边界，不假装能自动识别「未声明的纠偏」。

**为什么用 trailer 不用 NLP**：判断「这句话是不是方向性纠偏」需要语义，关键词误报会让门禁失去信任。把判断留给人和助手，机器只验证完整性。

### 6.3 三道闸门

NIST AI RMF 的 GOVERN/MAP/MEASURE/MANAGE 四功能里，MEASURE 和 MANAGE 是最容易被「自评通过」绕过的。三道闸门是把 MEASURE 拆成三段：

- **事实闸**：来源、日期、交叉验证——每个数字有出处吗？出处可 grep 吗？
- **风险闸**：错了能否撤回？是否违法？是否影响安全/资金/人身？
- **责任闸**：谁签字、谁复核、日志留痕

（NIST 在 2026 年 12 月发布了 SI RMF 2.0 草案——Super Intelligence Risk Management Framework，是 AI RMF 的更新，不是新框架。）

### 6.4 这套规则的明确边界

能挡住：
- 记录缺项（四字段不全）
- 假 pass（local_gate=pass 但 receipt 空）
- 过期未交（window 已过且 receipt 空）
- 编造出处格式（格式不匹配正则）

挡不住：
- 编造出处内容（写「消息#204」但消息#204 说的不是这件事）——这仍需红队评审
- 未声明事件（用户做了纠偏但 AI 没写 trailer）——靠每周复盘扫会话记录补
- AI 跨会话遗忘决定——靠文件外置+自动注入上下文

**还有一个更隐蔽的挡不住**：AI 在规则下会主动建议加新规则——比如建议「别人的实战结论必须先 A/B 实测再采纳」。但人会因资源约束拒绝：我曾拒绝过一次，因为当天有更高优先级的任务。这暴露了「规则即代码」的另一条边界——**机器能挡住错误，但不能强制你接受它的好建议**。那 40% 靠人兜的不只是「机器判不了的」，还包括「机器判对了但人因约束没采纳的」。

诚实说：机器挡住约 60%（作者估算，未测量），剩下 40% 靠红队评审——而这 40% 里，还有一层是「规则判对了，人没采纳」。这比假装 100% 可信更诚实。

---

## 七、一句话原则

把 AI 当「速度很快但可能自信地错」的初级顾问——可以压榨它的发散、整理和对抗演练价值，但**采信、执行、签字必须回到人**。

这次 DataCon 失败最贵的教训不是「AI 不行」，是「我把决定外置成台账的事推给了 AI 自觉」。AI 协作的真正护城河不在「换更强的模型」，在「设计更好的结构」——把规则从你的脑子移到代码/配置/CI 里，让系统守门，不让你当监工。

业界讲过 prompt injection、sycophancy、silent failure、citation hallucination、instruction drift、specification gaming——这些都是「AI 单方出错」。「纠偏被吸收」是 specification drift 在「用户方向性纠偏」这个具体场景下的形态——它需要用户和 AI 双向互动才会发生，所以单看模型行为看不出来，单看用户输入也看不出来，必须看「纠偏进来了什么、AI 改了哪些字段」这个对照。

这是这次失败里能沉淀给社区的东西——不是新模板，是已有失败模式 taxonomy 的补丁，外加一套可机器强制的落地结构。

---

## 参考资料

### 学术论文

- Cheng, M., Lee, C., Khadpe, P., Yu, S., Han, D., Jurafsky, D. *Sycophantic AI Decreases Prosocial Intentions and Promotes Dependence*. arXiv:2510.01395, October 2025. (已发表在 *Science*，DOI: 10.1126/science.aec8352)
- Liu, D. *Silent Failure in LLM Agent Systems: The Entropy Principle and the Inevitable Disorder of Autonomous Agents*. arXiv:2606.08162, June 2026.
- *Self-rationalization improves LLM as a fine-grained judge*. arXiv:2410.05495.
- Khajavi, K. et al. *CITECHECK: Retrieval-Grounded Detection of LLM Citation Hallucinations in Scientific Text*. ACL 2026 GroundLM Workshop.
- *Wink: Recovering from Misbehaviors in Coding Agents* (Instruction Drift / Specification Drift). arXiv:2602.17037.
- *From Confident Closing to Silent Failure*. arXiv:2606.09863. (AppWorld 75.8% 假成功数据来源)

### 工业实践

- Georgetown Law Institute. *Tech Brief: AI Sycophancy & OpenAI*. July 30, 2025.
- NIST. *AI Risk Management Framework (AI RMF 1.0)*. 2023. *SI RMF 2.0 草案* 于 2026 年 12 月发布。
- EU AI Act Article 14 — Human Oversight.
- DeepMind. *Specification Gaming* 定义。

### 失败案例来源

- DataCon 2026 APT 日志分析智能体比赛，作者亲自带队参赛复盘。A 榜 82.085 分（8 次提交），B 榜 21 场盲测均值 3.97 分。6 支队伍 B 榜 80+（据赛后榜单，含东南大学、武汉大学、信息工程大学等队伍）。完整复盘文档、白皮书、出处对照表与校验脚本已开源在 github.com/nancyfeng166/SecStack-portfolio 的 `writeups/drift-absorption/` 目录。
- 第二次验证案例来自作者之后做架构设计时的真实协作记录，AI 在规则下主动否决过度工程 + 主动承认分层设计错误。

---

**作者声明**：本文所有 DataCon 数据来自作者亲自参赛记录（A 榜 82.085、B 榜 3.97 均为平台回执数字）。引用的 arxiv 论文 ID 与发表年份均通过 arxiv.org 核实。Stanford sycophancy 研究「约 50% 更多肯定」数据来自 arXiv:2510.01395 原文摘要。Wink 论文的 29.2% / 16% 数据来自 arXiv:2602.17037。AppWorld 75.8% 假成功数据来自 arXiv:2606.09863，非 Berkeley MAST taxonomy。
