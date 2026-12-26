// Extends an extracted native Figma Kiwi canvas. Tool dependencies stay outside the app.
// Usage: node script.cjs <canvas.fig> <output-directory> <tool-directory>
const fs = require('node:fs'), path = require('node:path'), zlib = require('node:zlib'), assert = require('node:assert/strict');
const { createRequire } = require('node:module');
const [source, out, tools] = process.argv.slice(2);
const toolRequire = createRequire(path.resolve(tools, 'package.json'));
const kiwi = toolRequire('kiwi-schema'), fzstd = toolRequire('fzstd');
const bytes = fs.readFileSync(source); let offset = 12; const chunks = [];
while (offset < bytes.length) { const length = bytes.readUInt32LE(offset); offset += 4; chunks.push(bytes.subarray(offset, offset + length)); offset += length; }
const inflate = data => data.readUInt32LE(0) === 0xfd2fb528 ? fzstd.decompress(data) : zlib.inflateRawSync(data);
const codec = kiwi.compileSchema(kiwi.decodeBinarySchema(inflate(chunks[0])));
const message = codec.decodeMessage(inflate(chunks[1]));
const nodes = message.nodeChanges, originalCount = nodes.length;
const originalFingerprint = JSON.stringify(nodes);
const key = g => g ? `${g.sessionID}:${g.localID}` : '';
const originalIds = new Set(nodes.map(n => key(n.guid)));
let session = Math.max(...nodes.map(n => n.guid.sessionID)) + 1, next = 1;
const guid = () => ({ sessionID: session, localID: next++ });
const C = { ink: '#202923', brand: '#0b6b50', muted: '#66706b', bg: '#f6f8f6', line: '#e2e7e3', tint: '#edf7f1', white: '#ffffff' };
const color = hex => ({ r: parseInt(hex.slice(1, 3), 16) / 255, g: parseInt(hex.slice(3, 5), 16) / 255, b: parseInt(hex.slice(5, 7), 16) / 255, a: 1 });
const paint = hex => [{ type: 'SOLID', color: color(hex), visible: true, opacity: 1, blendMode: 'NORMAL' }];
function add(type, name, parent, x, y, w, h, fill) {
  const n = { guid: guid(), phase: 'CREATED', type, name, visible: true, opacity: 1, size: { x: w, y: h }, transform: { m00: 1, m01: 0, m02: x, m10: 0, m11: 1, m12: y }, strokeWeight: 0, strokeAlign: 'INSIDE', strokeJoin: 'MITER' };
  if (parent) n.parentIndex = { guid: parent.guid, position: 'z' + String(next).padStart(8, '0') };
  if (fill) n.fillPaints = paint(fill);
  if (type === 'FRAME') n.frameMaskDisabled = true;
  nodes.push(n); return n;
}
function rect(p, x, y, w, h, fill = C.white, border = C.line, r = 8) {
  const n = add('ROUNDED_RECTANGLE', 'Surface', p, x, y, w, h, fill); n.cornerRadius = r;
  if (border) { n.strokePaints = paint(border); n.strokeWeight = 1; }
  return n;
}
function text(p, x, y, w, content, size = 14, fill = C.ink, bold = false) {
  // Explicit wrapping makes preview and editable text bounds deterministic.
  const limit = Math.max(8, Math.floor(w / (size * .55)));
  const lines = content.split('\n').flatMap(line => { const result = []; let row = ''; for (const word of line.split(' ')) { if (row && (row + ' ' + word).length > limit) { result.push(row); row = ''; } row += (row ? ' ' : '') + word; } result.push(row); return result; });
  const n = add('TEXT', content.slice(0, 90), p, x, y, w, lines.length * Math.ceil(size * 1.45), fill);
  n.fontSize = size; n.fontName = { family: 'Inter', style: bold ? 'Bold' : 'Regular', postscript: '' };
  n.textData = { characters: lines.join('\n'), lines: lines.map(() => ({ lineType: 'PLAIN', styleId: 0, indentationLevel: 0, sourceDirectionality: 'AUTO', listStartOffset: 0, isFirstLineOfList: false })) };
  n.textAutoResize = 'HEIGHT'; n.textAlignVertical = 'TOP'; n.lineHeight = { value: Math.ceil(size * 1.45), units: 'PIXELS' }; n.letterSpacing = { value: 0, units: 'PIXELS' }; n.textUserLayoutVersion = 5; n.textExplicitLayoutVersion = 1;
  return n;
}
function button(p, x, y, w, label, primary = false, fontSize = 13, padding = 12) {
  const n = add('FRAME', 'Button / ' + label, p, x, y, w, 44, primary ? C.brand : C.white); n.cornerRadius = 6; n.strokeWeight = 1; n.strokePaints = paint(primary ? C.brand : C.line); text(n, padding, 12, w - padding * 2, label, fontSize, primary ? C.white : C.brand, true); return n;
}
const links = [];
function link(n, target) { links.push({ n, target }); }
const root = nodes.find(n => n.type === 'DOCUMENT');
const page = add('CANVAS', '04 · Khám phá đề — Công khai & cá nhân', root, 0, 0, 0, 0);
delete page.size; page.backgroundEnabled = true; page.backgroundColor = color(C.bg); page.backgroundOpacity = 1;
const titles = ['Luyện đọc hiểu: A greener future', 'Ngữ pháp: Mệnh đề quan hệ', 'Từ vựng: Education & learning', 'Luyện đọc hiểu: The digital world', 'Ngữ pháp: Các thì trong tiếng Anh'];
const categories = ['Đọc hiểu', 'Ngữ pháp', 'Từ vựng', 'Đọc hiểu', 'Ngữ pháp'];
const variants = [], variantMap = new Map();
for (const account of [false, true]) for (const width of [1440, 1280, 390]) for (const period of ['day', 'week', 'all']) {
  const mobile = width === 390;
  const n = add('FRAME', `${account ? 'Học viên' : 'Khách'} / Khám phá đề / ${width} / ${period}`, page, variants.length % 3 * 1600 + 160, Math.floor(variants.length / 3) * 4700 + 160, width, mobile ? (account ? 4250 : 3760) : 2060, C.bg);
  variants.push({ n, account, width, period }); variantMap.set(`${account}-${width}-${period}`, n);
}
function header(p, account, mobile) {
  const w = p.size.x, h = mobile ? 116 : 86;
  rect(p, 0, 0, w, h, C.white, null, 0); rect(p, 0, h - 1, w, 1, C.line, null, 0);
  rect(p, mobile ? 20 : 48, 30, 10, 18, C.white, C.brand, 1); rect(p, mobile ? 30 : 58, 30, 10, 18, C.white, C.brand, 1);
  text(p, mobile ? 52 : 82, 23, 150, 'TestTap.', 24, C.brand, true);
  button(p, w - (mobile ? 124 : 164), 20, mobile ? 104 : 116, account ? 'Tài khoản' : 'Đăng nhập');
  for (const [i, label] of ['Thư viện đề', 'Lịch sử', 'Tiến bộ'].entries()) {
    const x = mobile ? 20 + i * 110 : 322 + i * 110;
    text(p, x, mobile ? 82 : 34, 100, label, mobile ? 13 : 14, i ? C.muted : C.brand, !i);
    if (!i) rect(p, x, h - 3, 80, 3, C.brand, null, 0);
  }
  if (!mobile) { rect(p, w - 310, 28, 115, 28, '#faf6e4', '#eee9d1', 5); text(p, w - 300, 35, 100, 'Bản thử nghiệm', 11, '#6d6637'); }
}
function preview(p, x, y, w, category) {
  const fill = category === 'Đọc hiểu' ? '#e6f2eb' : category === 'Ngữ pháp' ? '#eaf0fa' : '#fbf0de';
  const ink = category === 'Đọc hiểu' ? '#23624d' : category === 'Ngữ pháp' ? '#385c8c' : '#895b23';
  rect(p, x, y, w, w * 5 / 12, fill, null, 6);
  rect(p, x + 20, y + 35, 38, 48, '#ffffff', null, 6); text(p, x + 28, y + 43, 30, category === 'Từ vựng' ? 'Aa' : category === 'Đọc hiểu' ? '≡' : '↔', 20, ink, true);
  text(p, x + 78, y + 34, w - 92, category.toUpperCase(), 11, ink, true); text(p, x + 78, y + 58, w - 92, 'Một bài ngắn, một bước tiến', 15, ink, true);
  text(p, x + 16, y + w * 5 / 12 - 23, w - 32, 'Minh họa dạng bài', 10, C.muted);
}
for (const v of variants) {
  const { n: p, account, width: w, period } = v, mobile = w === 390, margin = mobile ? 20 : 48;
  header(p, account, mobile);
  let y = mobile ? 146 : 126;
  text(p, margin, y, w - 2 * margin, 'KHÔNG GIAN LUYỆN TẬP', 10, C.brand, true); y += 28;
  text(p, margin, y, w - 2 * margin, 'Hôm nay, bạn muốn luyện đề nào?', mobile ? 27 : 32, C.ink, true); y += mobile ? 92 : 56;
  text(p, margin, y, w - 2 * margin, 'Khám phá đề được nhiều người lựa chọn và bắt đầu theo nhịp của bạn.', 14, C.muted); y += mobile ? 70 : 38;
  text(p, margin, y, w - 2 * margin, '✓ Xem đề phổ biến và làm ngay, không cần đăng nhập', 12, C.brand); y += 54;
  const popularY = y, sideW = 340, mainW = mobile ? w - 40 : w - margin * 2 - sideW - 28;
  const panelH = mobile ? 980 : 740;
  rect(p, margin, popularY, mainW, panelH);
  text(p, margin + 20, y + 22, mainW - 40, 'CỘNG ĐỒNG ĐANG LUYỆN', 10, C.brand, true);
  text(p, margin + 20, y + 48, mainW - 40, 'Đề được làm nhiều nhất', 21, C.ink, true);
  const tw = (mainW - 40) / 3;
  for (const [i, t] of ['day', 'week', 'all'].entries()) {
    const b = button(p, margin + 20 + i * tw, y + 96, tw, ['Theo ngày', 'Theo tuần', 'Tổng số lần làm'][i], period === t, mobile ? 11 : 13, mobile ? 6 : 12);
    link(b, variantMap.get(`${account}-${w}-${t}`));
  }
  text(p, margin + 20, y + 157, mainW - 40, period === 'day' ? 'Hôm nay · 25/12/2026' : period === 'week' ? 'Tuần này · 21–27/12/2026' : 'Tổng số lần làm · Dữ liệu còn lưu', 12, C.muted);
  const order = period === 'day' ? [0, 2, 1, 3, 4] : period === 'week' ? [2, 0, 3, 1, 4] : [1, 0, 4, 2, 3];
  for (const [i, j] of order.entries()) {
    const ry = y + 200 + i * (mobile ? 140 : 90);
    text(p, margin + 20, ry + 5, 30, String(i + 1).padStart(2, '0'), 17, C.brand, true);
    text(p, margin + 60, ry, mobile ? mainW - 140 : mainW - 280, titles[j], 14, C.ink, true);
    text(p, margin + 60, ry + (mobile ? 46 : 27), mainW - 100, `${categories[j]} · 20 câu · 30 phút`, 11, C.muted);
    text(p, margin + mainW - (mobile ? 65 : 180), ry + 5, 64, String((period === 'day' ? 128 : period === 'week' ? 842 : 12480) - i * 20), 16, C.ink, true);
    text(p, margin + mainW - (mobile ? 65 : 180), ry + 30, 64, 'lượt làm', 10, C.muted);
    button(p, mobile ? margin + 60 : margin + mainW - 100, mobile ? ry + 78 : ry, 80, 'Xem đề');
    rect(p, margin + 20, ry + (mobile ? 132 : 78), mainW - 40, 1, C.line, null, 0);
  }
  text(p, margin + 20, y + panelH - 58, mainW - 40, 'Tính mỗi lượt bắt đầu một lần. Giờ Việt Nam.\nSố liệu trong bản thiết kế là minh họa.', 11, C.muted);
  const sx = mobile ? margin : margin + mainW + 28, sy = mobile ? popularY + panelH + 24 : popularY, sw = mobile ? mainW : sideW;
  const sh = account ? 820 : 330;
  rect(p, sx, sy, sw, sh);
  if (account) {
    text(p, sx + 20, sy + 22, sw - 40, 'Đang làm dở · 2 bài', 17, C.ink, true);
    for (let i = 0; i < 2; i++) {
      const cy = sy + 60 + i * 224;
      rect(p, sx + 16, cy, sw - 32, 210, '#f6faf7', '#cddfd2');
      text(p, sx + 30, cy + 14, sw - 60, categories[i], 11, C.brand, true);
      text(p, sx + 30, cy + 40, sw - 60, titles[i], 14, C.ink, true);
      text(p, sx + 30, cy + 92, sw - 60, `${i ? 6 : 12}/20 câu · Hạn nộp 14:48`, 11, C.muted);
      rect(p, sx + 30, cy + 122, sw - 60, 6, C.line, null, 3); rect(p, sx + 30, cy + 122, (sw - 60) * (i ? .3 : .6), 6, C.brand, null, 3);
      text(p, sx + 30, cy + 136, sw - 60, 'Rời trang không dừng giờ', 10, C.muted); button(p, sx + 30, cy + 158, sw - 60, 'Tiếp tục làm →', true);
    }
    text(p, sx + 20, sy + 530, sw - 40, 'Đã xem gần đây', 17, C.ink, true);
    for (let i = 0; i < 3; i++) {
      const cy = sy + 574 + i * 74;
      rect(p, sx + 20, cy, 32, 38, C.tint, null, 6); text(p, sx + 27, cy + 8, 28, i === 0 ? 'Aa' : '≡', 14, C.brand, true);
      text(p, sx + 64, cy, sw - 100, titles[i + 2], 12, C.ink, true); text(p, sx + 64, cy + 40, sw - 100, i ? 'Hôm qua' : '10 phút trước', 10, C.muted);
    }
  } else {
    text(p, sx + 22, sy + 24, sw - 44, 'GÓC HỌC TẬP CỦA BẠN', 10, C.brand, true); text(p, sx + 22, sy + 58, sw - 44, 'Tiếp nối mỗi ngày', 22, C.ink, true);
    text(p, sx + 22, sy + 108, sw - 44, 'Lưu đề vừa xem và quay lại bài đang làm với tài khoản TestTap.', 13, C.muted);
    text(p, sx + 22, sy + 175, sw - 44, '✓ Tiếp tục đúng bài đang làm\n✓ Tìm lại các đề vừa xem\n✓ Theo dõi lịch sử luyện tập', 13, C.muted);
    button(p, sx + 22, sy + 264, sw - 44, 'Đăng nhập Google', true);
  }
  const catalogY = mobile ? sy + sh + 40 : popularY + Math.max(panelH, sh) + 40;
  text(p, margin, catalogY, w - 2 * margin, 'KHÁM PHÁ TẤT CẢ ĐỀ', 21, C.ink, true);
  rect(p, margin, catalogY + 48, mobile ? mainW : 520, 48); text(p, margin + 16, catalogY + 62, mainW - 32, 'Tìm tên đề hoặc chủ đề…', 13, C.muted);
  text(p, margin, catalogY + 118, w - 2 * margin, 'Tất cả bài    Đọc hiểu    Ngữ pháp    Từ vựng', 12, C.brand);
  const cw = mobile ? mainW : (w - 2 * margin - 40) / 3;
  for (let i = 0; i < (mobile ? 3 : 6); i++) {
    const cx = margin + (mobile ? 0 : i % 3 * (cw + 20)), cy = catalogY + 158 + (mobile ? i : Math.floor(i / 3)) * 400, cat = categories[i % 5];
    rect(p, cx, cy, cw, 380); preview(p, cx, cy, cw, cat);
    const ty = cy + cw * 5 / 12 + 18;
    text(p, cx + 18, ty, cw - 36, cat, 11, C.brand, true); text(p, cx + 18, ty + 26, cw - 36, titles[i % 5], 15, C.ink, true);
    text(p, cx + 18, ty + 83, cw - 36, '20 câu · 30 phút', 12, C.muted); button(p, cx + 18, ty + 116, cw - 36, 'Xem đề →', true);
  }
  p.size.y = catalogY + 158 + (mobile ? 3 * 400 : 2 * 400) + 80;
  if (period === 'day') p.prototypeStartingPoint = { name: `${account ? 'Học viên' : 'Khách'} · Khám phá đề · ${w}`, description: 'Thống kê công khai, dữ liệu minh họa', position: String(variants.indexOf(v)) };
}
for (const { n, target } of links) n.prototypeInteractions = [{ id: guid(), event: { interactionType: 'ON_CLICK' }, actions: [{ transitionNodeID: target.guid, transitionType: 'INSTANT_TRANSITION', connectionType: 'INTERNAL_NODE', navigationType: 'NAVIGATE' }], isDeleted: false, stateManagementVersion: 1 }];
const ids = nodes.map(n => key(n.guid)), all = new Set(ids);
assert.equal(all.size, ids.length);
for (const n of nodes) if (n.parentIndex) assert(all.has(key(n.parentIndex.guid)), 'Missing parent');
assert.equal(nodes.filter(n => originalIds.has(key(n.guid))).length, originalCount);
assert.equal(JSON.stringify(nodes.slice(0, originalCount)), originalFingerprint, 'Original nodes must remain unchanged');
assert(nodes.slice(originalCount).filter(n => n.type === 'TEXT').every(n => n.fontName.family === 'Inter'));
for (const { target } of links) assert.equal(key(target.parentIndex.guid), key(page.guid));
const payload = Buffer.from(codec.encodeMessage(message));
assert.deepEqual(Buffer.from(codec.encodeMessage(codec.decodeMessage(payload))), payload);
fs.mkdirSync(out, { recursive: true }); fs.writeFileSync(path.join(out, 'message.bin'), payload);
// Native vector/text preview, not a screenshot of the running application or Figma.
const children = new Map(); for (const n of nodes.slice(originalCount)) { const id = key(n.parentIndex?.guid); if (!children.has(id)) children.set(id, []); children.get(id).push(n); }
const escape = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' }[c]));
const rgb = p => p ? `rgb(${Math.round(p.color.r * 255)},${Math.round(p.color.g * 255)},${Math.round(p.color.b * 255)})` : 'none';
function render(n, root = false) { const fill = n.fillPaints?.[0], stroke = n.strokePaints?.[0]; let s = `<g transform="translate(${root ? 0 : n.transform.m02} ${root ? 0 : n.transform.m12})">`;
  if (n.type === 'TEXT') s += `<text font-family="Inter,Segoe UI,sans-serif" font-size="${n.fontSize}" font-weight="${n.fontName.style === 'Bold' ? 700 : 400}" fill="${rgb(fill)}">` + n.textData.characters.split('\n').map((l, i) => `<tspan x="0" y="${n.fontSize + i * n.lineHeight.value}">${escape(l)}</tspan>`).join('') + '</text>';
  else if (fill || stroke) s += `<rect width="${n.size.x}" height="${n.size.y}" rx="${n.cornerRadius || 0}" fill="${rgb(fill)}" stroke="${rgb(stroke)}" stroke-width="${n.strokeWeight}"/>`;
  return s + (children.get(key(n.guid)) || []).map(c => render(c)).join('') + '</g>'; }
const previews = variants.filter(v => v.period === 'day' && [1440, 390].includes(v.width));
for (const v of previews) fs.writeFileSync(path.join(out, `${v.account ? 'account' : 'guest'}-${v.width}.svg`), `<svg xmlns="http://www.w3.org/2000/svg" width="${v.width}" height="${v.n.size.y}">${render(v.n, true)}</svg>`);
const audit = { originalNodesPreserved: originalCount, addedNodes: nodes.length - originalCount, originalBlobs: message.blobs.length, newPage: key(page.guid), nativeFrames: variants.map(v => ({ id: key(v.n.guid), name: v.n.name, size: v.n.size })), tabLinks: links.length, validation: { uniqueGuids: true, parentReferences: true, binaryRoundtrip: true, originalNodesUnchanged: true, samePageTabLinks: true, fontFamily: 'Inter', figmaImportVerified: false } };
fs.writeFileSync(path.join(out, 'fig-audit.json'), JSON.stringify(audit, null, 2));
console.log(JSON.stringify({ preserved: originalCount, added: audit.addedNodes, frames: variants.length, tabLinks: links.length }));
