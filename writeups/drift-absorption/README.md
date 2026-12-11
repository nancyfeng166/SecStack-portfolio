# 用户纠偏后，AI 为什么只打补丁不改框架？

本目录是文章《用户纠偏后，AI 为什么只打补丁不改框架？》的开源配套材料。文章的完整复盘与工具原本放在一个私有开发仓库里，外部读者无法访问，因此把正文、白皮书、出处对照表和可直接复用的校验脚本一并放在这里。

## 文件

| 文件 | 内容 |
|---|---|
| [`article.md`](article.md) | 文章正文（发布版） |
| [`whitepaper.md`](whitepaper.md) | DataCon 2026 APT 日志分析智能体比赛完整复盘白皮书（含 B 榜最终 3.97 的口径说明） |
| [`evidence.md`](evidence.md) | 数字与外部引用的出处对照表：哪些可在公开榜单复核，哪些未独立验证 |
| [`leaderboard_excerpt.md`](leaderboard_excerpt.md) | 榜单快照摘录：本人队伍行 + B 榜前 6 名，附原始 JSON 行号 |
| [`tools/check_provenance.py`](tools/check_provenance.py) | 决策文档出处校验（规范对账 / 目标卡 / 纠偏台账） |
| [`tools/check_correction_trailer.py`](tools/check_correction_trailer.py) | commit-msg 钩子：提交信息宣布 `Correction: C-xxx` 时，强制本次 diff 在台账新增对应节 |
| [`tools/CORRECTIONS.md`](tools/CORRECTIONS.md) | 纠偏台账示例（append-only，`## C-xxx` 分节） |

## 这篇文章讲什么

一种常被忽略的 AI 协作失败模式：用户做的是**方向性纠偏**，AI 却在旧框架里加局部补丁——加一个文件、加一个配置开关、在尾部追加几条 ID——但**目标、判据、本体（主键/实体/链边界）、默认值**四项一个都没改。每次字面都回应了「用户要的」，整体方向没有变化。

文章把它定义为 specification drift 在「用户方向性纠偏」这个具体场景下的形态，并与 sycophancy、silent failure、specification gaming 逐条划清边界；工程侧给出一套可机器强制的纠偏台账结构。

## 数字口径

- A 榜 **82.085**（8 次平台回执）、B 榜最终 **3.97**——均可在 [`leaderboard_excerpt.md`](leaderboard_excerpt.md) 的榜单快照里复核。
- B 榜 3.97 与白皮书初稿 4 次回执（最高 3.1369）之间的关系**未逐位核对**，详见 [`evidence.md`](evidence.md) 第二节。
- 本文只讨论「协作机制」这一层归因，不声称它是 3.97 与 80+ 差距的全部原因。

## 复现门禁

`tools/` 下两个脚本只依赖 Python 标准库：

```powershell
# 校验决策文档出处
python tools/check_provenance.py
# 将 check_correction_trailer.py 挂到 pre-commit 的 commit-msg stage
```
