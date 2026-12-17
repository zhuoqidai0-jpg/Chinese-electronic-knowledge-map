# 语料处理与 OCR

[词典解析](../../backend/app/pipeline/dictionary.py)读取 PDF 文本层，交叉检查正文词头与索引页。原词头允许同名，`duplicates.csv` 用于义项复核。基准适配的是 607 页词典上册。

[单书识别](../../backend/app/pipeline/circuits.py)适配《电路与磁路》第三版的旋转 JPEG 页。[Windows 脚本](../../backend/app/pipeline/windows.ps1)调用 Windows.Media.Ocr，需安装简体中文 OCR 语言包。[清洗工具](../../backend/app/pipeline/clean.py)可单独处理其他表格和文本。换版时先验证页码、图像方向和章节映射。

### 从原件建库

在已安装依赖的 `backend` 目录运行。替换前两行路径。初次试跑请使用新目录，避免覆盖已有页缓存或数据库。

```powershell
$dict = 'D:/原件/词典上册.pdf'
$book = 'D:/原件/电路与磁路第三版.pdf'
$env:ELECTRO_DATA = [IO.Path]::GetFullPath((Join-Path (Get-Location) '../../data/out'))
uv run python -X utf8 -m app.pipeline.dictionary $dict $env:ELECTRO_DATA
uv run python -X utf8 -m app.pipeline.circuits $book $env:ELECTRO_DATA
uv run python -X utf8 -m app.corpus
```

[初建程序](../../backend/app/corpus.py)读取 `terms.csv`、`book.json`、`pages.jsonl`。基准教材仅使用 PDF 第 7–243 页，按章和句子切分。编号包含文件指纹、PDF 页序与句序。此处内置的章节表不能直接套到新书。

### 追加其他书

把 PDF 放在 `ELECTRO_DATA` 的同级 `book_pdf` 目录。以下命令从 Windows 运行，最后两步在业务库所在环境中执行，跨机时先复制 `supplement` 到目标输出目录。

```powershell
uv run --with pypdfium2 --with Pillow python -X utf8 -m app.pipeline.library render
uv run python -X utf8 -m app.library once
uv run python -X utf8 -m app.report
uv run python -X utf8 -m app.library load
uv run python -X utf8 -m app.data_processing sync
```

[多书 OCR](../../backend/app/pipeline/library.py)按文件摘要跳过基准书，逐页缓存到 `library`。非标准页面走渲染分支。检查终端的 `FAILED` 和[质量报告](../../backend/app/report.py)，重点核对空页、单位及公式。[语段生成](../../backend/app/library.py)每页按 320 字、步长 280 字切分，跳过不足 15 字的片段。`once` 只扫描一次，跳过已有结果。OCR 更正后需在新目录重新生成受影响的文件并按来源修订流程处理。

[架构索引](README.md) · [部署手册](../deploy.md) · [项目首页](../../README.md)
