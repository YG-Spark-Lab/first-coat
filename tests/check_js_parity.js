// 第 88 轮：内嵌 JS 中英双语「逻辑结构」同步守卫（CI 步骤：node tests/check_js_parity.js）
//
// 背景：两版主程序（firstcoat.py / firstcoat_en.py）的内嵌 JS 靠人工镜像维护。
// Python 侧的双语 token 守卫按设计跳过 STRING token，对 HTML_PAGE = r'''...'''
// 内部完全失明（第 65 轮发现）；第 65/66 轮的「中英各自文本锚点」只护住当轮改
// 动的那几行，函数级增删换序、接口/DOM id 缺失历来无闸。第 67 轮试验过「自研
// 剥离器 + 全量 token 流对比」，被嵌套模板字符串与正则字面量整体带偏（745/744
// token 全部误判）——通用分词器被正则/模板字符串带偏是业界已知问题
// （ragel-js #262 同型病症）。
//
// 方案 B（第 86 轮决策⑥授权）：不剥离、不解析、不执行，用行首锚定 / 调用形态
// 锚定的正则抽取「结构骨架」，中英逐维度严格比对：
//   1) 函数定义名单（有序）—— function 声明与 const/let/var 赋值的函数/箭头函数
//   2) fetch('...') URL 字面量集合（排序去重）
//   3) getElementById('...') id 集合（排序去重）
//   4) querySelector('...') 选择器集合（排序去重）
//   5) addEventListener 接收者 + 事件名名单（有序）
// 不覆盖：函数体内部不触及上述 token 的改动（已知局限，见 REVIEW_LOG 第 88 轮）。
//
// 安全：只读文件文本 + 正则抽取，绝不编译、执行、求值任何页面代码。
// 防哑化：任一变体抽取计数低于下界即按 EXTRACTION-FAILED 退出——将来重构把
// 模式漂移掉时，守卫响着死掉，而不是静默退化成摆设。
'use strict';
const fs = require('fs');
const path = require('path');

const ROOT = path.join(__dirname, '..');
const TARGETS = ['firstcoat.py', 'firstcoat_en.py'];
// 与 check_embedded_js.js 同一套提取定位：开闭标签各自独占一行
const OPEN = '\n<script>\n';
const CLOSE = '\n</script>\n';

// 四种函数定义形态；同一行至多命中一种（先命中先收，避免重复计入有序名单）
const RE_FN_DECL = /^\s*(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\(/;
const RE_FN_PAREN_ARROW = /^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?\([^)]*\)\s*=>/;
const RE_FN_NAMED_ARROW = /^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?[A-Za-z_$][\w$]*\s*=>/;
const RE_FN_EXPR = /^\s*(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s+)?function\b/;
// 调用形态锚定：只有真实的 fetch/查询/绑定调用才计入，UI 文案不会凑巧命中调用括号形态
const RE_FETCH = /fetch\(\s*(['"`])([^'"`\n]+)\1/g;
const RE_ID = /getElementById\(\s*(['"])([^'"\n]+)\1\s*\)/g;
const RE_QS = /querySelector\(\s*(['"])([^'"\n]+)\1\s*\)/g;
const RE_AE = /([A-Za-z_$][\w$]*)?\.addEventListener\(\s*(['"])([^'"\n]+)\2/g;

function extractJs(rel) {
  const src = fs.readFileSync(path.join(ROOT, rel), 'utf8')
    .replace(/\r\n/g, '\n').replace(/\r/g, '\n');
  const start = src.indexOf(OPEN);
  const end = start === -1 ? -1 : src.indexOf(CLOSE, start);
  if (start === -1 || end === -1) return null;
  return src.slice(start + OPEN.length, end);
}

function skeleton(js) {
  const fns = [], urls = [], ids = [], sels = [], listeners = [];
  for (const line of js.split('\n')) {
    let m = RE_FN_DECL.exec(line) || RE_FN_PAREN_ARROW.exec(line)
      || RE_FN_NAMED_ARROW.exec(line) || RE_FN_EXPR.exec(line);
    if (m) fns.push(m[1]);
    RE_FETCH.lastIndex = 0;
    while ((m = RE_FETCH.exec(line))) urls.push(m[2]);
    RE_ID.lastIndex = 0;
    while ((m = RE_ID.exec(line))) ids.push(m[2]);
    RE_QS.lastIndex = 0;
    while ((m = RE_QS.exec(line))) sels.push(m[2]);
    RE_AE.lastIndex = 0;
    while ((m = RE_AE.exec(line))) listeners.push((m[1] || '(anon)') + ':' + m[3]);
  }
  return { fns, urls, ids, sels, listeners };
}

function uniqSorted(a) { return [...new Set(a)].sort(); }

function firstDiff(a, b) {
  const n = Math.min(a.length, b.length);
  for (let i = 0; i < n; i++) {
    if (a[i] !== b[i]) return `#${i}: zh="${a[i]}" en="${b[i]}"`;
  }
  return `length ${a.length} vs ${b.length}`;
}

const skels = [];
for (const rel of TARGETS) {
  const js = extractJs(rel);
  if (js === null) {
    console.error(`FAIL ${rel}: cannot locate the embedded <script> block`);
    process.exit(1);
  }
  skels.push(skeleton(js));
}
const [zh, en] = skels;

// 防哑化下界：抽取结果低于下界 = 模式漂移/提取失败，按失败退出而非放行
const MIN = { fns: 10, urls: 1, ids: 1, sels: 1, listeners: 1 };
let failed = false;
for (const pair of [[TARGETS[0], zh], [TARGETS[1], en]]) {
  for (const k of Object.keys(MIN)) {
    if (pair[1][k].length < MIN[k]) {
      console.error(`EXTRACTION-FAILED ${pair[0]}: skeleton.${k} has ${pair[1][k].length} entr(y|ies) (< ${MIN[k]}) - the extractor patterns no longer match the embedded JS; fix this guard instead of letting it rot into a no-op`);
      failed = true;
    }
  }
}
// 有序名单：逐位比对（函数增删换序、监听器换序都会在此红）
for (const k of ['fns', 'listeners']) {
  const same = zh[k].length === en[k].length && zh[k].every((x, i) => x === en[k][i]);
  console.log(`${same ? 'PASS' : 'FAIL'} ${k}: zh=${zh[k].length} en=${en[k].length}`);
  if (!same) {
    failed = true;
    console.error(`  first divergence -> ${firstDiff(zh[k], en[k])}`);
  }
}
// 集合维度：排序去重后做双向差集（新增/改名/漏镜像都会在此红）
for (const k of ['urls', 'ids', 'sels']) {
  const a = uniqSorted(zh[k]), b = uniqSorted(en[k]);
  const onlyZh = a.filter((x) => !b.includes(x));
  const onlyEn = b.filter((x) => !a.includes(x));
  const same = onlyZh.length === 0 && onlyEn.length === 0;
  console.log(`${same ? 'PASS' : 'FAIL'} ${k}: zh=${a.length} en=${b.length}`);
  if (!same) {
    failed = true;
    if (onlyZh.length) console.error(`  only zh: ${onlyZh.join(', ')}`);
    if (onlyEn.length) console.error(`  only en: ${onlyEn.join(', ')}`);
  }
}
process.exitCode = failed ? 1 : 0;
process.exit(process.exitCode);
