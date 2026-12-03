# 报告说明

`main.tex` 沿用北邮《自然语言处理》实践报告模板，用 XeLaTeX 编译，一页纸，
含「引言 / 方法 / 实验 / 结论」四部分。

## 编译

- 需使用 **XeLaTeX**（或 tectonic）编译器。
- 依赖同目录下的中文字体：`SimSun.ttf`（正文宋体）、`Palatino Linotype.ttf`（西文）。
- Overleaf：项目设置里把 Compiler 从 pdfLaTeX 改为 XeLaTeX 后编译即可。

## 本地编译（tectonic）

```bash
cd report
tectonic main.tex   # 输出 main.pdf
```

字体文件与北邮 NLP 报告模板（`北邮-NLP-report/`）一致。
