// 第 67 轮：内嵌 JS 语法检查（CI 步骤，node tests/check_embedded_js.js）
//
// 背景：两版主程序的 UI 是一个 <script> 块，整块住在 Python 原始字符串里
// （HTML_PAGE = r'''...'''）。py_compile 与 tests/test_regression.py 只看
// Python 层，对内嵌 JS 的语法错误完全失明；第 57/65/66 轮的前端改动都靠
// 人工 `node --check` 兜底，忘跑就静默带病上线。本脚本把该人工步骤自动化。
//
// 原理：node:vm 的 new vm.Script(code) 只做编译（V8 parse），不执行任何
// 代码——语法错误在构造时即抛 SyntaxError。这比 `node --check` 少一步
// 落盘，也避免把提取产物写进仓库。
//
// 提取方式：主脚本块的开闭标签各自独占一行（文件内注释里出现的
// `<script>` 字样在行中，不会误匹配）。先统一 CRLF→LF 再按 '\n<script>\n'
// 定位，兼容 runner 上 core.autocrlf 带来的行尾差异。
'use strict';
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const ROOT = path.join(__dirname, '..');
const TARGETS = ['firstcoat.py', 'firstcoat_en.py'];
const OPEN = '\n<script>\n';
const CLOSE = '\n</script>\n';

let failed = false;
for (const rel of TARGETS) {
  const src = fs.readFileSync(path.join(ROOT, rel), 'utf8')
    .replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const start = src.indexOf(OPEN);
  const end = start === -1 ? -1 : src.indexOf(CLOSE, start);
  if (start === -1 || end === -1) {
    console.error(`FAIL ${rel}: cannot locate the embedded <script> block`);
    failed = true;
    continue;
  }
  const js = src.slice(start + OPEN.length, end);
  try {
    // 只编译、不执行：语法错误在此抛 SyntaxError
    new vm.Script(js, { filename: `${rel} <script>` });
    console.log(`PASS ${rel}: embedded JS compiles (${js.length} chars)`);
  } catch (e) {
    failed = true;
    console.error(`FAIL ${rel}: embedded JS syntax error: ${e.message}`);
  }
}
process.exit(failed ? 1 : 0);
