# deskcheck

**在审稿人之前，找出会让你的论文被直接拒稿（desk reject）的问题。**

[English](README.md)

ICML 2027 新增了强制性的 **AI 使用披露声明（AI Disclosure Statement）**、投稿数量上限，以及 **20 美元投稿费——即使被
desk reject 也不退还**。ICLR 2026 有 779 篇论文被直接拒稿，其中一部分是因为引用了并不存在的文献。
大多数 desk reject 的原因都是机械性的。`deskcheck` 在本地几秒钟内检查这些问题：

| 检查项 | 能发现的问题 |
|---|---|
| `pages` | 正文超过页数限制（ICML 2027 为 8 页），基于编译后的 PDF 计算 |
| `sections` | 缺少 **Impact Statement** 或 **AI Disclosure Statement**（ICML）、**Limitations**（ACL）；Impact Statement 或 Limitations 放在了参考文献之后 |
| `anonymity` | `\usepackage[accepted]`、PDF 元数据中的作者名、GitHub 链接、邮箱、致谢、基金编号、"our previous work" |
| `hidden` | LaTeX 源码中的白色/极小/透明文字，以及针对 LLM 审稿人的提示词注入 |
| `style` | 样式文件错误、使用 A4 而非 US Letter、`geometry`、修改页边距、大量负 `\vspace` |
| `citations` | 没有 BibTeX 条目的 `\cite`；在 Crossref、OpenAlex、DBLP、arXiv 中逐条查询引用；DOI 指向其他论文 |

同时会显示距离下一个截止日期还有多少天。

## 快速开始

```bash
uvx deskcheck path/to/paper/    # 或者: pipx run deskcheck path/to/paper/
```

把 deskcheck 指向包含 `.tex` 文件的文件夹即可。如果 `main.tex` 旁边有 `main.pdf`，会用它检查页数和元数据；
也可以使用 `--pdf` 或 `--compile`（需要 `latexmk`）。加 `--offline` 则完全不联网。

有错误时退出码为 `1`（`--strict` 时警告也算），可直接用于 CI 和 pre-commit。

## 设计原则

- **只说"无法验证"，从不说"伪造"。** 数据库常常缺少 workshop 论文、学位论文和非英文标题。
- **只检查 LaTeX 源码中的隐藏文字，不检查 PDF。** 会议会在审稿 PDF 中加入自己的隐藏水印提示词，deskcheck 不做水印移除工具。
- **本地优先。** 只有参考文献的标题/DOI 会发送到 Crossref、OpenAlex、DBLP、arXiv。

## 会议规则

| 会议 | 命令行选项 | 正文页数上限 |
| --- | --- | --- |
| [ICML 2027](src/deskcheck/rules/icml2027.yaml) | `--venue icml2027`（默认） | 8 页 |
| [ACL 2027 (ARR)](src/deskcheck/rules/aclarr2027.yaml) | `--venue aclarr2027` | 长文 8 页，短文 4 页（加 `--short`） |

每个会议一个 YAML 文件，每条规则都附有官方来源链接。**欢迎提交 NeurIPS 2027、ICLR 2028 的规则 PR！**

## 在 AI 编程助手中使用

把 [`skills/deskcheck`](skills/deskcheck) 复制到 Claude Code / Codex / Cursor 的 skills 目录，然后说
"检查我的论文有没有 desk reject 风险"。也可以作为 GitHub Action 使用（适合同步到 GitHub 的 Overleaf 项目）。

## 声明

deskcheck 是独立的开源项目，与 ICML、OpenReview 或任何会议无关。请务必阅读官方投稿须知。

## 许可证

MIT
