# Apple Books（APPLE_BOOKS）

用户想在 Apple Books / iBooks 里读生成的书、笔记更新后要刷新、或要把新书加进 Books 时按本文做。

Project: `/Users/user/project/vedio-converter`. Books are typeset into `books/<dir>/book.tex` + `img/`
by `tools/mkbook.py` (示例课程: three courses, merged into `books/示例课程期权课/`) or `tools/mkbook_kedaibiao.py`
(课代表). Both share the converter in `tools/booklib.py`.

1. If notes changed, re-run the matching mkbook script first. `tools/mkbook.py --merge` only re-merges the
   existing 初级/中级/高级 books (works without the SSD).
2. `.venv/bin/python tools/apple_books.py` rebuilds every book in its `BOOKS` list into `books/AppleBooks/<title>.pdf`:
   images wider than 1200 px are shrunk (smooth paging), title/author metadata is set (Books shows the title,
   not "book"), and the outline opens as the table of contents. Pass a name to build one book.
3. Add `--import` to open the results in Books (it copies them into the Books library). Ask before importing
   if the user did not ask for it, and remind them that a re-import adds a second copy: delete the old one
   in Books first.
4. New book: add `("<dir>", "<title>", "<author>")` to `BOOKS` in `tools/apple_books.py`. To join several built
   books into one, call `booklib.merge_books([(part title, dir), ...], out_dir, title, subtitle, author)`.

Reading on iPhone/iPad needs Settings › Books › iCloud Drive turned on (on the Mac: Books › Settings ›
General › Sync collections, bookmarks… and iCloud Drive). Text-only material without formulas or
screenshots can instead become an EPUB with the `markdown-to-epub-converter` skill, which reflows on
small screens; it does not embed images or render LaTeX, so keep course books as PDF.
