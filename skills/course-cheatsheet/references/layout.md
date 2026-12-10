# 用户已认可的版式

参考成品：`/Users/user/project/vedio-converter/books/AI-Coding-Cheatsheet/`。复用的是写法和视觉语言，内容与页数随课程变化。

- A4 横向；精华速记三栏，长例子双栏。
- 青色主题标题 `#3E8A80`，浅青色条 `#CFE6E2`，浅黄色用法块 `#FFFBCC`。
- 各例子保留场景、可执行写法、结果检查；末尾加一句一项的适用场景总结。
- 优先 9pt 左右可读字体，留 7mm 页边；无需保持旧版的 5 页或 18 例。
- CJK 与等宽英文宽度不同：用短行，不靠空格对齐中文表格。代码行过长时按语法换行；`Verbatim` 的起止标记独占一行。
- 使用 `topic` 环境将主题标题与卡片放在一起，防止标题孤立在栏尾。每个 topic 低于一栏高度；长案例按步骤拆成多个 topic。

新文档：复制模板为 `cheatsheet.tex`，同目录建立 `overview.tex`、`examples.tex`。模板从系统可用字体中选择；编译失败时根据字体清单调整，不安装庞大工具链替代已有 tectonic。

```sh
tectonic cheatsheet.tex
```

可用 Poppler 时用 `pdftoppm`；也可用 PyMuPDF 渲染 PNG。阅读所有页面后才交付。读已有 PDF 和改 PDF 时遵循环境中的 PDF skill。

`overview.tex` 示例：

```latex
\begin{topic}{方法名称}{一句话解释核心用途。}
\begin{card}{用法与最小示例}
\small 先说明使用条件，再写操作。
\begin{Verbatim}
这里放短命令或短提示词。
\end{Verbatim}
\end{card}
\end{topic}
```

`examples.tex` 使用同样宏，末尾用 `card` 写简短“选用总结”。章节可以自然扩展到多页；不强制手工分栏，只有视觉检查后才调整。
