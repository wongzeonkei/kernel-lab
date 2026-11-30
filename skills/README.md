# skills/ — 项目技能

三个小型项目技能，服务于 kernel-lab 的**单轮实验**流程：

| 技能 | 作用 | 输入 | 输出 |
| --- | --- | --- | --- |
| `lab-plan` | 把任务收成一**轮** | 任务、已有证据、约束 | 单轮目标、假设、操作、预算、停止条件、交付要求 |
| `lab-debug` | 有失败现场时的分层诊断 | 日志、代码版本、参考、失败现场 | 故障阶段、已确认事实、竞争假设、最小判别实验 |
| `lab-verify` | 收尾验收 | 候选、实际测试、性能、修改范围 | 正确性/性能/范围三独立结论 + 未验证项 |

## 重要边界

1. **技能是行为指导，不是程序级执行门。** 没有技能被调用，`validate_records.py` 也照常通过；
   反过来，校验通过也不代表技能被遵守。
2. **schema 检查不等于验证自然语言结论。** 校验器能查"有没有证据指针"，查不了
   "这段结论是否被证据支持"。
3. 三者都以经审阅的成熟方法为基础（见 `docs/reuse-audit.md`），但**不**原样搬入任何整套
   强制工作流：没有自动改测试、没有自动合并、没有无限迭代。

## 技能状态：四个状态分开报告

"存在、被发现、被加载、被使用"是四件事，任何一件都不能用另一件代替。

| 状态 | 含义 | 当前结论 | 依据 |
| --- | --- | --- | --- |
| ① 文件格式有效 | `SKILL.md` 存在、frontmatter 可解析、`name` 与目录名一致 | **已验证** | `tests/test_skills.py` 逐项检查三个技能 |
| ② agent 能发现 | 项目级配置把 `skills/` 暴露给 agent | **配置层已验证，运行时未验证** | `opencode.json` 经官方 schema 校验 0 error；`opencode debug config` 回显了该配置 |
| ③ 技能正文被加载 | agent 在会话中真的把正文读进上下文 | **未验证** | 没有工具调用或加载日志可作证据 |
| ④ 技能被用于完成任务 | 产出能追到该技能的方法 | **本会话人工使用已验证** | `evidence/synthetic-kda-contract-drill-skill-application.md` |

### ② 的细节与它的天花板

本仓库根目录有 `opencode.json`：

```json
{
  "$schema": "https://opencode.ai/config.json",
  "skills": ["./skills"]
}
```

- 该文件用官方 `https://opencode.ai/config.json` schema 校验，0 error。
- `opencode debug config` 的输出里能看到该项目配置被识别（路径 + `skills: ["./skills"]`），
  与全局配置 `~/.config/opencode/opencode.json` 并存；**全局配置未被修改**。
- 相对路径按 OpenCode 当前工作目录解析，所以在仓库根启动时指向的就是现有 `skills/`——
  一份正文，不复制、不建符号链接、不需要管理员权限。

**天花板：** 这只能证明"配置被接受并被回显"。它**不能**证明 OpenCode 在会话里真的把
`SKILL.md` 读进了模型上下文。要证明 ③，需要一个新会话里的加载日志或工具调用轨迹，
本轮没有做（也不允许为此调用模型 API）。因此 ② 之后一律写"未验证"。

### 关于 CLI 的核实记录

- 本机 `opencode v2.2.7`。`opencode --help` **没有** skill 相关的子命令——
  但"CLI 没有 skill 子命令"**不等于**"不支持技能发现"，这两件事本轮已区分开。
- 本机**没有** `codex` 可执行文件，其技能发现格式无法核实。
- 本轮**没有**创建 `.opencode/`、`.codex/`、`.claude/` 等目录：项目级配置已经够用，
  多建一套只会造成两份正文。

### ④ 的范围

`evidence/synthetic-kda-contract-drill-skill-application.md` 记录的是**人工读取并应用**：
技能正文由人显式打开、按其步骤执行、把输出写进记录。这是"手动读取并应用"，
不是"agent 原生加载后自动遵守"。两者必须分开写。

## frontmatter 约定

每个 `SKILL.md` 顶部使用 YAML frontmatter：

```yaml
---
name: lab-plan
description: <一句话说明何时使用>
---
```

`name` 必须与目录名一致。这是本仓库自用的最小约定，不代表任何特定 CLI 的完整 schema。
