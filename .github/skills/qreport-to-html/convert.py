import re
import sys
import html as _html
from pathlib import Path
from datetime import datetime

# ──────────────────────────────────────────────────────────────────────
# ユーティリティ
# ──────────────────────────────────────────────────────────────────────

def esc(s) -> str:
    return _html.escape(str(s), quote=False)


def strip_md(s: str) -> str:
    """マークダウン装飾を除去してプレーンテキスト化"""
    s = re.sub(r'\*\*(.+?)\*\*', r'\1', s)
    s = re.sub(r'\*(.+?)\*', r'\1', s)
    s = re.sub(r'\[(.+?)\]\(.+?\)', r'\1', s)
    s = re.sub(r'`(.+?)`', r'\1', s)
    s = re.sub(r'\[目次に戻る\]\(#目次\)', '', s)
    return s.strip()


def ul_items(items: list, css_class: str = 'summary-list') -> str:
    """リスト → <ul>HTML"""
    if not items:
        return ''
    li_html = ''.join(f'<li>{esc(item)}</li>' for item in items if item)
    return f'<ul class="{css_class}">{li_html}</ul>'


# ──────────────────────────────────────────────────────────────────────
# Markdown 構造解析
# ──────────────────────────────────────────────────────────────────────

def split_h1_sections(content: str) -> dict:
    """H1（# ）でコンテンツをセクション分割"""
    sections = {}
    current_key = '__preamble__'
    current_lines = []

    for line in content.split('\n'):
        if re.match(r'^#\s+', line) and not re.match(r'^#{2,}', line):
            if current_lines:
                sections[current_key] = '\n'.join(current_lines)
            current_key = re.sub(r'^#\s+', '', line).strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        sections[current_key] = '\n'.join(current_lines)
    return sections


def split_h2_sections(content: str) -> dict:
    """H2（## ）でコンテンツをセクション分割"""
    sections = {}
    current_key = '__intro__'
    current_lines = []

    for line in content.split('\n'):
        if re.match(r'^##\s+', line) and not re.match(r'^#{3,}', line):
            if current_lines:
                sections[current_key] = '\n'.join(current_lines)
            current_key = re.sub(r'^##\s+', '', line).strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        sections[current_key] = '\n'.join(current_lines)
    return sections


def parse_markdown_table(text: str) -> tuple:
    """Markdownテーブルをパース → (headers, rows)"""
    headers = []
    rows = []

    for line in text.split('\n'):
        stripped = line.strip()
        if not stripped.startswith('|'):
            if headers:  # テーブル終了
                break
            continue
        # セパレータ行をスキップ
        if re.match(r'\|[\s\-:| ]+\|', stripped):
            continue
        cells = [c.strip() for c in stripped.split('|')[1:-1]]
        if not cells:
            continue
        if not headers:
            headers = cells
        else:
            rows.append(cells)

    return headers, rows


# ──────────────────────────────────────────────────────────────────────
# データ抽出
# ──────────────────────────────────────────────────────────────────────

def parse_metrics(text: str) -> tuple:
    """
    工程数値情報 → (process_name, progress_pct, metrics_list)
    各メトリクス: {label, display_val, sub, pct, bar_color, bar_width}
    """
    process = ''
    progress = ''
    metrics = []

    for line in text.split('\n'):
        line = line.strip()

        m = re.match(r'本工程[\s　]*[：:]\s*(.+)', line)
        if m:
            process = m.group(1).strip()
            continue

        m = re.match(r'進捗率[\s　]*[：:]\s*(.+)', line)
        if m:
            progress = m.group(1).strip()
            continue

        # 本工程バグ数（件）： 予定17　／　実績26　（153%）
        m = re.match(
            r'^(.+?)[：:][\s　]*予定[\s　]*([^\s　/／（(]+)[\s　]*[／/][\s　]*実績[\s　]*([^\s　（(]+)[\s　]*[（(][\s　]*([^%）)]+)%',
            line
        )
        if m:
            label = m.group(1).strip()
            planned = m.group(2).strip()
            actual = m.group(3).strip()
            pct_str = m.group(4).strip()

            try:
                pct_val = float(pct_str)
            except ValueError:
                pct_val = 0.0

            is_bug = 'バグ' in label
            if is_bug:
                if pct_val > 120:
                    color = 'red'
                elif 0 < pct_val < 80:
                    color = 'amber'
                else:
                    color = 'green'
            else:
                if pct_val < 50:
                    color = 'red'
                elif pct_val < 80:
                    color = 'amber'
                elif pct_val <= 110:
                    color = 'green'
                else:
                    color = 'teal'

            bar_width = min(100.0, max(0.0, pct_val))

            # 表示値のフォーマット
            if '件' in label and '密度' not in label:
                display_val = f'{actual}件'
            elif '頁' in label:
                display_val = f'{actual}頁'
            elif 'KL' in label or '規模' in label:
                display_val = f'{actual}KL'
            else:
                display_val = actual

            # 単位の判定
            unit = ''
            if '件/KL' in label:
                unit = '件/KL'
            elif '人時/KL' in label:
                unit = '人時/KL'
            elif '件' in label and '密度' not in label:
                unit = '件'
            elif '頁' in label:
                unit = '頁'

            sub = f'予定{planned}{unit} / {pct_str}%'

            metrics.append({
                'label': label,
                'display_val': display_val,
                'sub': sub,
                'pct': pct_val,
                'bar_color': color,
                'bar_width': f'{bar_width:.0f}',
            })

    return process, progress, metrics[:4]


def parse_quality_status(text: str) -> tuple:
    """品質状況 → (symbol, note)"""
    for line in text.split('\n'):
        line = line.strip()
        if not line or line.startswith('['):
            continue
        m = re.match(r'([△○×◎✕☆★]+)\s*[（(]?(.*?)[）)]?\s*$', line)
        if m:
            return m.group(1), m.group(2).strip()
        # 記号のみの行
        if re.match(r'^[△○×◎✕]+$', line):
            return line, ''
    return '△', ''


def parse_problem_cards(text: str) -> tuple:
    """
    一番問題のある個所 → (main_issues, specific_items, action_items)
    """
    # 対策案セクションを分離
    action_start = -1
    lines = text.split('\n')
    for i, line in enumerate(lines):
        if '【今の工程での具体的対策案】' in line or re.match(r'今の工程.*対策', line):
            action_start = i
            break

    main_lines = lines[:action_start] if action_start > 0 else lines
    action_lines = lines[action_start:] if action_start > 0 else []

    # メイン問題点の抽出（箇条書き優先）
    main_issues = []
    for line in main_lines:
        line = line.strip()
        if re.match(r'^[-*・]\s+', line):
            item = re.sub(r'^[-*・]\s+', '', line)
            item = strip_md(item)
            if item and not item.startswith('[') and len(item) > 5:
                main_issues.append(item)
        elif re.match(r'^\d+\.\s+', line):
            item = re.sub(r'^\d+\.\s+', '', line)
            item = strip_md(item)
            if item:
                main_issues.append(item)

    if not main_issues:
        # 段落の最初の文を使う
        for line in main_lines:
            line = line.strip()
            if line and not line.startswith('[') and len(line) > 20:
                sentences = re.split(r'。', strip_md(line))
                main_issues.extend(
                    [s.strip() + '。' for s in sentences if len(s.strip()) > 10][:2]
                )
                if len(main_issues) >= 2:
                    break

    # 対策アクションの抽出
    action_items = []
    for line in action_lines:
        line = line.strip()
        if re.match(r'^[-*]\s+', line):
            item = re.sub(r'^[-*]\s+', '', line)
            item = strip_md(item)
            if item and not item.startswith('['):
                action_items.append(item)

    # 特定担当者/機能の抽出
    specific_kws = ['AP開発G', '担当', 'FI', '特異', '153', '194', '%']
    specific_items = [i for i in main_issues if any(k in i for k in specific_kws)]
    if not specific_items:
        specific_items = main_issues[1:3] if len(main_issues) > 1 else main_issues[:1]

    return main_issues[:4], specific_items[:3], action_items[:8]


def classify_actions(action_items: list) -> tuple:
    """
    対策アイテムを「最優先（即時実行）」と「仕組み化」に分類する。
    仕組み化キーワードを含むものを仕組み化、それ以外を最優先とする。
    Returns: (immediate_actions, systematic_actions)
    """
    SYSTEMATIC_KWS = (
        'チェックリスト', 'テンプレート', '標準化', '仕組み', '体制', '整備',
        '導入', '手順', 'ルール', '義務化', '教育', 'フォーマット', '必須項目化',
        '暫定導入', '是正', '棚卸', 'ルール徹底', '入力ルール',
    )
    immediate = []
    systematic = []
    for item in action_items:
        if any(kw in item for kw in SYSTEMATIC_KWS):
            systematic.append(item)
        else:
            immediate.append(item)
    return immediate, systematic



def extract_headline(problem_text: str, reason_text: str) -> str:
    """ヒーロー見出し文を生成"""
    for source in [problem_text, reason_text]:
        for line in source.split('\n'):
            line = line.strip()
            if line and not line.startswith('[') and len(line) > 20:
                cleaned = strip_md(line)
                return cleaned[:100] + ('...' if len(cleaned) > 100 else '')
    return '品質分析レポート'


def build_missing_notes(text: str) -> list:
    """未入力集計表から未入力件数が >0 の項目を抽出"""
    notes = []
    headers, rows = parse_markdown_table(text)
    if not headers or not rows:
        return notes

    for row in rows:
        if not row or row[0] not in ('未入力件数', '未入力数'):
            continue
        for i, h in enumerate(headers):
            if h in ('＼', '') or i >= len(row):
                continue
            try:
                val = int(re.sub(r'[^\d]', '', row[i]) or '0')
                if val > 0:
                    notes.append(f'{h}: {val}件')
            except ValueError:
                pass
    return notes


def build_function_display_table(headers: list, rows: list) -> tuple:
    """
    機能別集計表 → 表示用テーブル (機能, バグ総数, 主な原因, 特異点)
    """
    if not headers:
        return [], []

    total_idx = next((i for i, h in enumerate(headers) if 'バグ総数' in h), -1)
    sp_idx = next((i for i, h in enumerate(headers) if '特異点' in h), -1)

    non_cause_kws = ('バグ総数', '予定', '実績', '目標', '規模', '密度', '摘出', '特異点', '機能', '担当')
    cause_cols = [(i, h) for i, h in enumerate(headers)
                  if not any(k in h for k in non_cause_kws) and i > 0]

    display_rows = []
    for row in rows:
        if not row:
            continue
        func_name = row[0] if row else ''
        if func_name.strip() in ('総計', '合計'):
            total = row[total_idx] if 0 <= total_idx < len(row) else ''
            display_rows.append(['総計', total, '', '-'])
            continue

        total = row[total_idx] if 0 <= total_idx < len(row) else ''
        sp = row[sp_idx].strip() if 0 <= sp_idx < len(row) else '-'

        cause_parts = []
        for ci, h in cause_cols:
            if ci < len(row):
                try:
                    cnt = int(re.sub(r'[^\d]', '', row[ci]) or '0')
                    if cnt > 0:
                        cause_parts.append(f'{h} {cnt}件')
                except ValueError:
                    pass
        main_cause = '、'.join(cause_parts[:2]) if cause_parts else '-'
        display_rows.append([func_name, total, main_cause, sp])

    return ['機能', 'バグ総数', '主な原因', '特異点'], display_rows


def build_assignee_defect_rows(
    assignee_headers: list, assignee_rows: list,
    defect_headers: list, defect_rows: list,
    process_tbl_headers: list, process_tbl_rows: list,
) -> list:
    """
    担当者別 + 障害区分別 + 作込工程別 → 結合ビュー [(観点, 値, 件数, 見立て, row_cls)]
    """
    combined = []

    # 担当者別集計 → 上位担当者
    total_idx_a = next((i for i, h in enumerate(assignee_headers) if 'バグ総数' in h), -1)
    sp_idx_a = next((i for i, h in enumerate(assignee_headers) if '特異点' in h), -1)
    for row in assignee_rows:
        if not row or row[0].strip() in ('総計', '合計'):
            continue
        name = row[0].strip()
        count = row[total_idx_a] if 0 <= total_idx_a < len(row) else ''
        sp = row[sp_idx_a].strip() if 0 <= sp_idx_a < len(row) else ''
        note = '特異点あり。重点フォロー対象。' if sp == '★' else '全件または主担当。フォロー継続。'
        cls = 'hotrow' if sp == '★' else ''
        try:
            combined.append(('担当者', name, str(int(re.sub(r'[^\d]', '', count) or '0')), note, cls))
        except ValueError:
            combined.append(('担当者', name, count, note, cls))

    # 障害区分別集計 → 全件（総計除く）
    total_idx_d = next((i for i, h in enumerate(defect_headers) if 'バグ総数' in h), -1)
    for row in defect_rows:
        if not row or row[0].strip() in ('総計', '合計'):
            continue
        cat = row[0].strip()
        count = row[total_idx_d] if 0 <= total_idx_d < len(row) else ''
        is_unsel = '選択' in cat
        note = '障害票入力ルールの是正が必要。' if is_unsel else '主要障害区分。'
        cls = 'lowrow' if is_unsel else ''
        try:
            combined.append(('障害区分', cat, str(int(re.sub(r'[^\d]', '', count) or '0')), note, cls))
        except ValueError:
            combined.append(('障害区分', cat, count, note, cls))

    # 作込工程別集計 → ☆/★の工程
    pct_idx = next((i for i, h in enumerate(process_tbl_headers)
                    if '実績/目標' in h or ('実績' in h and '%' in h)), -1)
    sp_idx_p = next((i for i, h in enumerate(process_tbl_headers) if '特異点' in h), -1)
    for row in process_tbl_rows:
        if not row or row[0].strip() in ('総計', '合計'):
            continue
        if any('☆' in c or '★' in c for c in row):
            proc = row[0].strip()
            pct_raw = row[pct_idx].strip() if 0 <= pct_idx < len(row) else ''
            sp = row[sp_idx_p].strip() if 0 <= sp_idx_p < len(row) else ''
            pct_disp = f'{pct_raw}%' if pct_raw and '%' not in pct_raw and pct_raw != '-' else pct_raw
            note = '実績/目標※進捗加味が低位。' if sp == '☆' else '実績/目標※進捗加味が高位。'
            cls = 'lowrow' if sp == '☆' else 'hotrow'
            combined.append(('作込工程', proc, pct_disp, note, cls))

    return combined


def build_cause_breakdown(headers: list, rows: list) -> list:
    """
    集計表の原因区分列を集計して比率付きリストを返す
    Returns: [(原因区分, 件数, 比率pct)]
    """
    non_cause_kws = ('バグ総数', '予定', '実績', '目標', '規模', '密度', '摘出', '特異点',
                     '担当', '機能', '障害', '作込', '工程', '日付', '＼', '合計')
    cause_cols = [(i, h) for i, h in enumerate(headers)
                  if not any(k in h for k in non_cause_kws) and i > 0 and h.strip()]

    totals: dict = {}
    for row in rows:
        if not row or row[0].strip() in ('総計', '合計'):
            continue
        for ci, h in cause_cols:
            if ci < len(row):
                try:
                    val = int(re.sub(r'[^\d]', '', row[ci]) or '0')
                    totals[h] = totals.get(h, 0) + val
                except ValueError:
                    pass

    if not totals:
        return []

    grand_total = sum(totals.values())
    if grand_total == 0:
        return []

    result = sorted(totals.items(), key=lambda x: x[1], reverse=True)
    return [(name, cnt, round(cnt / grand_total * 100)) for name, cnt in result if cnt > 0]


def parse_timeline_table(text: str) -> list:
    """日別集計表 → [{date, new, continued, resolved}]"""
    rows = []
    headers, table_rows = parse_markdown_table(text)

    for row in table_rows:
        if len(row) < 4:
            continue
        date = row[0].strip()
        if not date or date in ('日付', '＼'):
            continue
        try:
            new_val = int(re.sub(r'[^\d]', '', row[1]) or '0')
            cont_val = int(re.sub(r'[^\d]', '', row[2]) or '0')
            res_val = int(re.sub(r'[^\d]', '', row[3]) or '0')
            rows.append({'date': date, 'new': new_val, 'continued': cont_val, 'resolved': res_val})
        except ValueError:
            pass
    return rows


def parse_root_causes(text: str) -> list:
    """
    特異点セクション → [{num, title, items}]
    "1. **title**" / "1.**title**" 両形式に対応
    """
    causes = []
    # スペースなし（1.**）・スペースあり（1. **）の両パターンに対応
    sections = re.split(r'\n(?=\d+\.\s*[\*\s])', text)

    for section in sections:
        section = section.strip()
        if not section:
            continue

        # "1.**title**" or "1. **title**" or "1. title"
        m = re.match(r'(\d+)\.\s*\*?\*?(.+?)\*?\*?\s*\n', section)
        if not m:
            m = re.match(r'(\d+)\.\s*(.+?)[\n$]', section)
        if not m:
            continue

        num = m.group(1)
        title = m.group(2).strip().strip('*').strip()
        body = section[m.end():].strip()

        # サブ項目抽出（発生事象・根本原因・対策例のみ）
        items = []
        for line in body.split('\n'):
            line = line.strip()
            if re.match(r'^[-・]\s+', line):
                item = re.sub(r'^[-・]\s+', '', line).strip()
                item = strip_md(item)
                if item and not item.startswith('[') and len(item) > 5:
                    items.append(item)

        causes.append({'num': num, 'title': title, 'body': body, 'items': items[:4]})

    return causes


# ──────────────────────────────────────────────────────────────────────
# SVG チャート生成
# ──────────────────────────────────────────────────────────────────────

def generate_svg_convergence_chart(timeline_rows: list) -> str:
    """
    バグ収束曲線 SVG 折れ線グラフ。

    系列:
      - 発生累計   : 新規バグ数の累積和（実線・赤橙）
      - 解消累計   : 解消バグ数の累積和（実線・緑）
      - 残存バグ   : 発生累計 − 解消累計（太線・青紫）
      - 理想収束ライン : 初日の残存バグ数 → 最終日 0 の直線（点線・グレー）

    収束していれば残存バグ線が右下がりになり理想ラインに近づく。
    """
    if not timeline_rows:
        return '<p class="chart-note">時系列データなし</p>'

    rows = timeline_rows[-20:]  # 最大20点（収束全体を見るため多めに）
    n = len(rows)

    # 累積計算
    cum_new = []
    cum_res = []
    remaining = []
    cn = cr = 0
    for r in rows:
        cn += r['new']
        cr += r['resolved']
        cum_new.append(cn)
        cum_res.append(cr)
        remaining.append(cn - cr)

    max_val = max(max(cum_new, default=0), 1)
    y_max = max_val + max(1, max_val // 8)

    W, H = 820, 310
    LEFT, RIGHT, TOP, BOT = 58, 780, 40, 250
    cw = RIGHT - LEFT
    ch = BOT - TOP

    def cx(i: int) -> float:
        return LEFT + i * (cw / (n - 1)) if n > 1 else LEFT + cw / 2

    def sy(val: float) -> float:
        return BOT - (val / y_max) * ch

    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="バグ収束曲線">']

    # 軸
    parts.append(f'<line x1="{LEFT}" y1="{BOT}" x2="{RIGHT}" y2="{BOT}" stroke="#cbd5e1" stroke-width="1"/>')
    parts.append(f'<line x1="{LEFT}" y1="{TOP}" x2="{LEFT}" y2="{BOT}" stroke="#cbd5e1" stroke-width="1"/>')

    # グリッド・Yラベル
    for i in range(6):
        val = y_max * i / 5
        y = sy(val)
        parts.append(f'<line x1="{LEFT}" y1="{y:.1f}" x2="{RIGHT}" y2="{y:.1f}" stroke="#e2e8f0"/>')
        parts.append(
            f'<text x="{LEFT-8}" y="{y+4:.1f}" text-anchor="end" font-size="12" fill="#64748b">'
            f'{int(val)}</text>'
        )

    # 理想収束ライン（初日残存 → 最終日 0）
    ideal_start = remaining[0]
    if ideal_start > 0:
        ix0, iy0 = cx(0), sy(ideal_start)
        ix1, iy1 = cx(n - 1), sy(0)
        parts.append(
            f'<line x1="{ix0:.1f}" y1="{iy0:.1f}" x2="{ix1:.1f}" y2="{iy1:.1f}" '
            f'stroke="#94a3b8" stroke-width="1.5" stroke-dasharray="5 3"/>'
        )

    # 折れ線描画ヘルパー
    def make_polyline(vals: list, color: str, width: str = '2.5', dash: str = '') -> str:
        pts = ' '.join(f'{cx(i):.1f},{sy(v):.1f}' for i, v in enumerate(vals))
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ''
        return (
            f'<polyline points="{pts}" fill="none" stroke="{color}" '
            f'stroke-width="{width}"{dash_attr} stroke-linejoin="round" stroke-linecap="round"/>'
        )

    def make_dots(vals: list, color: str, r: int = 4) -> str:
        return ''.join(
            f'<circle cx="{cx(i):.1f}" cy="{sy(v):.1f}" r="{r}" '
            f'fill="{color}" stroke="#fff" stroke-width="1.5"/>'
            for i, v in enumerate(vals)
        )

    # 発生累計（実線・赤橙）
    parts.append(make_polyline(cum_new, '#dc2626'))
    parts.append(make_dots(cum_new, '#dc2626'))

    # 解消累計（実線・緑）
    parts.append(make_polyline(cum_res, '#16a34a'))
    parts.append(make_dots(cum_res, '#16a34a'))

    # 残存バグ（太線・青紫）
    parts.append(make_polyline(remaining, '#7c3aed', width='3'))
    parts.append(make_dots(remaining, '#7c3aed', r=5))

    # Xラベル
    step = max(1, n // 8)  # 最大8ラベルに間引き
    for i, row in enumerate(rows):
        if i % step != 0 and i != n - 1:
            continue
        date = row['date']
        m = re.match(r'\d{4}/(\d+/\d+)', date)
        short_date = m.group(1) if m else date[-5:]
        parts.append(
            f'<text x="{cx(i):.1f}" y="{BOT+16}" font-size="11" '
            f'fill="#475569" text-anchor="middle">{esc(short_date)}</text>'
        )

    parts.append('</svg>')
    return '\n'.join(parts)


def generate_svg_linechart(timeline_rows: list) -> str:
    """日別バグ推移 → SVG 折れ線グラフ（新規/継続/解消）"""
    if not timeline_rows:
        return '<p class="chart-note">時系列データなし</p>'

    rows = timeline_rows[-12:]
    n = len(rows)

    W, H = 820, 300
    LEFT, RIGHT, TOP, BOT = 58, 780, 40, 240
    cw = RIGHT - LEFT
    ch = BOT - TOP

    max_val = max(
        max((r['new'] for r in rows), default=0),
        max((r['continued'] for r in rows), default=0),
        max((r['resolved'] for r in rows), default=0),
        1,
    )
    y_max = max_val + max(1, max_val // 5)

    def cx(i: int) -> float:
        return LEFT + (i + 0.5) * (cw / n)

    def sy(val: float) -> float:
        return BOT - (val / y_max) * ch

    parts = [f'<svg viewBox="0 0 {W} {H}" role="img" aria-label="日別バグ推移グラフ（折れ線）">']

    # 軸
    parts.append(f'<line x1="{LEFT}" y1="{BOT}" x2="{RIGHT}" y2="{BOT}" stroke="#cbd5e1"/>')
    parts.append(f'<line x1="{LEFT}" y1="{TOP}" x2="{LEFT}" y2="{BOT}" stroke="#cbd5e1"/>')

    # グリッド・Yラベル
    for i in range(6):
        val = y_max * i / 5
        y = sy(val)
        parts.append(f'<line x1="{LEFT}" y1="{y:.1f}" x2="{RIGHT}" y2="{y:.1f}" stroke="#e2e8f0"/>')
        parts.append(
            f'<text x="{LEFT-8}" y="{y+4:.1f}" text-anchor="end" font-size="12" fill="#64748b">'
            f'{int(val)}</text>'
        )

    # 折れ線描画ヘルパー
    def make_polyline(key: str, color: str, dash: str = '') -> str:
        pts = ' '.join(f'{cx(i):.1f},{sy(row[key]):.1f}' for i, row in enumerate(rows))
        dash_attr = f' stroke-dasharray="{dash}"' if dash else ''
        return (
            f'<polyline points="{pts}" fill="none" stroke="{color}" '
            f'stroke-width="2.5"{dash_attr} stroke-linejoin="round" stroke-linecap="round"/>'
        )

    def make_dots(key: str, color: str) -> str:
        out = ''
        for i, row in enumerate(rows):
            out += (
                f'<circle cx="{cx(i):.1f}" cy="{sy(row[key]):.1f}" r="4" '
                f'fill="{color}" stroke="#fff" stroke-width="1.5"/>'
            )
        return out

    # 新規（実線）/ 継続（破線）/ 解消（点線）
    parts.append(make_polyline('new', '#2563eb'))
    parts.append(make_polyline('continued', '#b7791f', '6 3'))
    parts.append(make_polyline('resolved', '#15803d', '2 2'))
    parts.append(make_dots('new', '#2563eb'))
    parts.append(make_dots('continued', '#b7791f'))
    parts.append(make_dots('resolved', '#15803d'))

    # Xラベル
    for i, row in enumerate(rows):
        date = row['date']
        m = re.match(r'\d{4}/(\d+/\d+)', date)
        short_date = m.group(1) if m else date[-5:]
        parts.append(
            f'<text x="{cx(i):.1f}" y="{BOT+16}" font-size="11" '
            f'fill="#475569" text-anchor="middle">{esc(short_date)}</text>'
        )

    parts.append('</svg>')
    return '\n'.join(parts)


# ──────────────────────────────────────────────────────────────────────
# HTML 部品
# ──────────────────────────────────────────────────────────────────────

def _parse_md_table_inline(lines: list) -> str:
    """Markdown テーブル行リスト → HTML テーブル文字列（render_recent_analysis 用）"""
    rows_parsed = []
    for tl in lines:
        if re.match(r'^\|[\s\-:]+\|', tl):
            continue  # セパレータ行をスキップ
        cells = [c.strip() for c in tl.strip('|').split('|')]
        rows_parsed.append(cells)
    if not rows_parsed:
        return ''
    header_row = rows_parsed[0]
    body_rows = rows_parsed[1:]
    th_html = ''.join(f'<th>{esc(h)}</th>' for h in header_row)
    td_html = ''.join(
        '<tr>' + ''.join(f'<td>{esc(c)}</td>' for c in r) + '</tr>'
        for r in body_rows
    )
    return (
        f'<div class="table-wrap"><table>'
        f'<thead><tr>{th_html}</tr></thead>'
        f'<tbody>{td_html}</tbody>'
        f'</table></div>'
    )


def render_recent_analysis(text: str) -> str:
    """
    ◆直近の分析セクションを可読性の高い複数ブロックに変換。

    構成:
      1. 集計テーブル → 2カラムカード（担当者別・原因区分別）
      2. 根本原因分析 → 概要のみアコーディオン（詳細キーワード分析は省略）
      3. 対策案       → 見出し＋先頭1文のみのアクションリスト
      ※ 参照ファイル行は省略
    """
    if not text.strip():
        return '<div class="card"><p style="color:var(--muted)">直近期間のデータなし</p></div>'

    # ── H2 単位でセクション分割 ───────────────────
    h2_sections: list = []          # [(h2_title, lines)]
    current_title = ''
    current_lines: list = []
    for line in text.split('\n'):
        stripped = line.strip()
        if re.match(r'^##\s+', stripped) and not stripped.startswith('###'):
            if current_title or current_lines:
                h2_sections.append((current_title, current_lines))
            current_title = re.sub(r'^#+\s*[■▶]?\s*', '', stripped).strip()
            current_lines = []
        else:
            current_lines.append(line)
    if current_title or current_lines:
        h2_sections.append((current_title, current_lines))

    blocks_html: list = []

    for h2_title, h2_lines in h2_sections:
        title_clean = h2_title.strip()

        # ── 集計テーブルブロック ──────────────────
        if '集計表' in title_clean or '集計' in title_clean:
            # | で始まるテーブルを複数抽出 → [(desc_text, tbl_lines)]
            tables: list = []
            i = 0
            pre_text = ''
            while i < len(h2_lines):
                l = h2_lines[i].strip()
                if l.startswith('[') and '目次' in l:
                    i += 1
                    continue
                if l.startswith('|'):
                    tbl = []
                    while i < len(h2_lines) and h2_lines[i].strip().startswith('|'):
                        tbl.append(h2_lines[i].strip())
                        i += 1
                    tables.append((pre_text.strip(), tbl))
                    pre_text = ''
                elif l and not l.startswith('#'):
                    plain = strip_md(l)
                    if plain and '目次' not in plain:
                        pre_text = plain
                    i += 1
                else:
                    i += 1

            if tables:
                card_items = ''
                for desc_text, tbl_lines in tables:
                    tbl_html = _parse_md_table_inline(tbl_lines)
                    # テーブル先頭列ヘッダーからタイトルを生成（例: "担当者" → "担当者別"）
                    first_header = ''
                    for tl in tbl_lines:
                        if not re.match(r'^\|[\s\-:]+\|', tl):
                            cells = [c.strip() for c in tl.strip('|').split('|')]
                            first_header = cells[0] if cells else ''
                            break
                    if first_header and first_header not in ('＼', ''):
                        card_title = first_header + '別'
                    else:
                        card_title = title_clean

                    desc_html = (
                        f'<p style="font-size:12px;color:var(--muted);margin:0 0 8px">{esc(desc_text)}</p>'
                        if desc_text else ''
                    )
                    card_items += (
                        f'<div class="card">'
                        f'<h3 style="font-size:14px;margin-bottom:4px">{esc(card_title)}</h3>'
                        f'{desc_html}'
                        f'{tbl_html}'
                        f'</div>'
                    )
                blocks_html.append(f'<div class="grid cols-2" style="margin-bottom:16px">{card_items}</div>')
            continue

        # ── 根本原因分析ブロック ──────────────────
        if '根本原因' in title_clean or '分析' in title_clean:
            # H3 単位でアコーディオン生成、概要文（最初の段落）のみ表示
            h3_sections: list = []
            cur_h3 = ''
            cur_h3_lines: list = []
            for line in h2_lines:
                stripped = line.strip()
                if re.match(r'^###\s+', stripped) and not stripped.startswith('####'):
                    if cur_h3 or cur_h3_lines:
                        h3_sections.append((cur_h3, cur_h3_lines))
                    cur_h3 = re.sub(r'^#+\s*', '', stripped).strip()
                    cur_h3_lines = []
                else:
                    cur_h3_lines.append(line)
            if cur_h3 or cur_h3_lines:
                h3_sections.append((cur_h3, cur_h3_lines))

            if not h3_sections:
                # H3 なし → 単一ブロックとして概要文のみ表示
                paras = [
                    strip_md(l.strip()) for l in h2_lines
                    if l.strip() and not l.strip().startswith('#')
                    and not l.strip().startswith('[')
                    and not l.strip().startswith('|')
                    and '目次' not in l
                ]
                if paras:
                    blocks_html.append(
                        f'<div class="card" style="margin-bottom:16px">'
                        f'<h3>{esc(title_clean)}</h3>'
                        f'<p style="font-size:13px;margin:0">{esc(paras[0][:300])}</p>'
                        f'</div>'
                    )
                continue

            accordion_html = ''
            actions_card_html = ''
            first = True
            for h3_title, h3_lines in h3_sections:
                if '参照ファイル' in h3_title or 'ページ番号' in h3_title:
                    continue  # 参照ファイルは省略

                # 対策案 H3 → アクションリストカードとして別出力
                if '対策' in h3_title:
                    action_items: list = []
                    cur_action_title = ''
                    cur_action_first = ''
                    for line in h3_lines:
                        stripped = line.strip()
                        if not stripped or stripped.startswith('[') or '目次' in stripped:
                            continue
                        if stripped.startswith('####'):
                            break
                        m_num = re.match(r'^(\d[\d\-]*)\.\s+(.+)', stripped)
                        if m_num:
                            if cur_action_title:
                                action_items.append((cur_action_title, cur_action_first))
                            cur_action_title = strip_md(m_num.group(2).strip())
                            cur_action_first = ''
                        elif cur_action_title and not cur_action_first and len(stripped) > 20:
                            first_sent = re.split(r'[。\n]', strip_md(stripped))[0].strip()
                            if first_sent:
                                cur_action_first = first_sent[:150]
                    if cur_action_title:
                        action_items.append((cur_action_title, cur_action_first))

                    if action_items:
                        li_html = ''.join(
                            f'<li style="margin-bottom:10px">'
                            f'<strong style="font-size:13px">{esc(t)}</strong>'
                            + (f'<span style="display:block;font-size:12px;color:var(--muted);margin-top:2px">{esc(d)}</span>' if d else '')
                            + '</li>'
                            for t, d in action_items
                        )
                        actions_card_html = (
                            f'<div class="card" style="margin-bottom:16px">'
                            f'<h3>{esc(h3_title)}</h3>'
                            f'<ol class="action-list">{li_html}</ol>'
                            f'</div>'
                        )
                    continue

                # 各 H3 の「概要文」= 数字付き項目や最初の段落
                summary_items: list = []
                for line in h3_lines:
                    stripped = line.strip()
                    if not stripped or stripped.startswith('[') or '目次' in stripped:
                        continue
                    if stripped.startswith('####'):
                        break  # #### 以降（参照ファイル等）は不要
                    # 数字付き項目（"1-1. xxx"）を見出しとして採用
                    m_num = re.match(r'^(\d[\d\-]*)\.\s+(.+)', stripped)
                    if m_num:
                        summary_items.append(strip_md(m_num.group(2).strip())[:120])
                    # 箇条書きの概要行（"- 原因の傾向:" など）は省略
                    # 最初の段落テキスト（行が長い）
                    elif not stripped.startswith('-') and not stripped.startswith('|') and len(stripped) > 20:
                        plain = strip_md(stripped)
                        if plain and not any(plain.startswith(x) for x in ('根拠となる', 'この表は')):
                            summary_items.append(plain[:200])

                if not summary_items:
                    continue

                open_attr = ' open' if first else ''
                first = False
                items_html = ''.join(
                    f'<li style="margin-bottom:4px;font-size:13px">{esc(it)}</li>'
                    for it in summary_items[:4]
                )
                accordion_html += (
                    f'<details{open_attr} style="margin-bottom:8px">'
                    f'<summary style="font-size:14px;font-weight:600">{esc(h3_title)}</summary>'
                    f'<div class="body"><ul class="summary-list">{items_html}</ul></div>'
                    f'</details>'
                )

            if accordion_html:
                blocks_html.append(
                    f'<div class="card" style="margin-bottom:16px">'
                    f'<h3>{esc(title_clean)}</h3>'
                    f'{accordion_html}'
                    f'</div>'
                )
            if actions_card_html:
                blocks_html.append(actions_card_html)
            continue

        # ── 対策案ブロック ────────────────────────
        if '対策' in title_clean:
            action_items: list = []
            cur_action_title = ''
            cur_action_first = ''
            for line in h2_lines:
                stripped = line.strip()
                if not stripped or stripped.startswith('[') or '目次' in stripped:
                    continue
                if stripped.startswith('####'):
                    break  # 参照ファイルは省略

                # "1-1. xxx" / "1-2. xxx" 形式の見出し
                m_num = re.match(r'^(\d[\d\-]*)\.\s+(.+)', stripped)
                if m_num:
                    if cur_action_title:
                        action_items.append((cur_action_title, cur_action_first))
                    cur_action_title = strip_md(m_num.group(2).strip())
                    cur_action_first = ''
                elif cur_action_title and not cur_action_first and len(stripped) > 20:
                    # 最初の1文だけ採用
                    first_sent = re.split(r'[。\n]', strip_md(stripped))[0].strip()
                    if first_sent:
                        cur_action_first = first_sent[:150]

            if cur_action_title:
                action_items.append((cur_action_title, cur_action_first))

            if action_items:
                li_html = ''.join(
                    f'<li style="margin-bottom:10px">'
                    f'<strong style="font-size:13px">{esc(t)}</strong>'
                    + (f'<span style="display:block;font-size:12px;color:var(--muted);margin-top:2px">{esc(d)}</span>' if d else '')
                    + f'</li>'
                    for t, d in action_items
                )
                blocks_html.append(
                    f'<div class="card" style="margin-bottom:16px">'
                    f'<h3>{esc(title_clean)}</h3>'
                    f'<ol class="action-list">{li_html}</ol>'
                    f'</div>'
                )
            continue

        # ── その他ブロック（参照ファイル等は省略）────
        if '参照' in title_clean or 'ページ番号' in title_clean:
            continue

    return '\n'.join(blocks_html) if blocks_html else '<div class="card"><p style="color:var(--muted)">直近期間のデータなし</p></div>'


def table_to_html(headers: list, rows: list) -> str:
    """Markdownテーブルデータ → HTML テーブル"""
    if not headers:
        return '<p style="color:var(--muted);font-size:13px">データなし</p>'

    NUM_KWS = ('数', '率', '密度', 'KL', '%', '件', '頁', '点', '規模')

    def is_num(h: str) -> bool:
        return any(k in h for k in NUM_KWS)

    th_html = ''.join(
        f'<th class="num">{esc(h)}</th>' if is_num(h) else f'<th>{esc(h)}</th>'
        for h in headers
    )

    tr_parts = []
    for row in rows:
        while len(row) < len(headers):
            row.append('')

        if any('★' in c for c in row):
            row_cls = ' class="hotrow"'
        elif any('☆' in c for c in row):
            row_cls = ' class="lowrow"'
        elif row[0].strip() in ('総計', '合計', '小計', '計'):
            row_cls = ' class="total"'
        else:
            row_cls = ''

        td_parts = []
        for j, cell in enumerate(row[:len(headers)]):
            h = headers[j] if j < len(headers) else ''
            num_cls = ' class="num"' if is_num(h) else ''
            if cell == '★':
                cell_html = '<span class="badge hot">★</span>'
            elif cell == '☆':
                cell_html = '<span class="badge info">☆</span>'
            elif cell.strip() in ('-', '－', '―', '—'):
                cell_html = '<span style="color:var(--muted)">—</span>'
            else:
                cell_html = esc(cell)
            td_parts.append(f'<td{num_cls}>{cell_html}</td>')

        tr_parts.append(f'<tr{row_cls}>{"".join(td_parts)}</tr>')

    return (
        f'<div class="table-wrap">'
        f'<table><thead><tr>{th_html}</tr></thead>'
        f'<tbody>{"".join(tr_parts)}</tbody></table></div>'
    )


# ──────────────────────────────────────────────────────────────────────
# CSS（サンプルHTMLと同一デザインシステム）
# ──────────────────────────────────────────────────────────────────────

CSS = """:root{color-scheme:light;--bg:#f5f7fa;--panel:#ffffff;--text:#1f2933;--muted:#667085;--line:#d8dee8;--nav:#172033;--blue:#2563eb;--green:#15803d;--amber:#b7791f;--red:#c2413c;--teal:#0f766e;--shadow:0 10px 28px rgba(15,23,42,.08);}
*{box-sizing:border-box;}html{scroll-behavior:smooth;}
body{margin:0;font-family:"Yu Gothic UI","Meiryo",system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:var(--text);background:var(--bg);line-height:1.7;}
.layout{display:grid;grid-template-columns:280px minmax(0,1fr);min-height:100vh;}
aside{position:sticky;top:0;height:100vh;overflow:auto;padding:22px 18px;background:var(--nav);color:#f8fafc;}
.brand{padding:4px 4px 18px;border-bottom:1px solid rgba(255,255,255,.16);margin-bottom:16px;}
.brand h1{margin:0 0 6px;font-size:19px;line-height:1.35;}
.brand p{margin:0;color:#cbd5e1;font-size:13px;}
nav a{display:block;padding:9px 10px;margin:3px 0;border-radius:6px;color:#dbeafe;text-decoration:none;font-size:14px;}
nav a:hover,nav a:focus{background:rgba(255,255,255,.12);outline:none;}
main{width:min(1280px,100%);padding:28px;margin:0 auto;}
section{margin:0 0 26px;scroll-margin-top:24px;}
.hero,.card,details{background:var(--panel);border:1px solid var(--line);border-radius:8px;box-shadow:var(--shadow);}
.hero{padding:28px;}
.eyebrow{margin:0 0 8px;color:var(--blue);font-weight:800;font-size:14px;}
h2,h3{letter-spacing:0;line-height:1.35;}
h2{margin:0 0 14px;font-size:25px;}
h3{margin:0 0 12px;font-size:18px;}
.lead{margin:0;max-width:940px;color:#394150;font-size:16px;}
.grid{display:grid;gap:16px;}
.cols-4{grid-template-columns:repeat(4,minmax(0,1fr));}
.cols-3{grid-template-columns:repeat(3,minmax(0,1fr));}
.cols-2{grid-template-columns:repeat(2,minmax(0,1fr));}
.card{padding:18px;}
.metric .label{color:var(--muted);font-size:13px;margin-bottom:7px;}
.metric .value{font-size:28px;line-height:1.1;font-weight:800;}
.metric .sub{color:var(--muted);font-size:13px;margin-top:8px;}
.status{display:inline-flex;align-items:center;justify-content:center;min-width:46px;height:46px;border-radius:50%;font-size:24px;font-weight:800;background:#fff7ed;color:var(--amber);border:1px solid #fed7aa;margin-left:6px;}
.badge{display:inline-flex;align-items:center;gap:6px;padding:3px 9px;border-radius:999px;border:1px solid var(--line);background:#f8fafc;color:#334155;font-size:12px;font-weight:800;white-space:nowrap;}
.badge.hot{background:#fff1f2;border-color:#fecdd3;color:var(--red);}
.badge.good{background:#ecfdf5;border-color:#bbf7d0;color:var(--green);}
.badge.warn{background:#fffbeb;border-color:#fde68a;color:var(--amber);}
.badge.info{background:#eff6ff;border-color:#bfdbfe;color:var(--blue);}
.section-title{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:12px;}
.summary-list{margin:0;padding-left:20px;}
.summary-list li{margin:7px 0;}
.action-list{display:grid;gap:12px;margin:0;padding:0;list-style:none;}
.action-list li{padding:14px;border:1px solid var(--line);border-radius:8px;background:#fbfdff;}
.action-list strong{display:block;margin-bottom:4px;}
.bar-track{position:relative;height:10px;border-radius:999px;background:#e5e7eb;overflow:hidden;margin-top:8px;}
.bar-fill{height:100%;border-radius:999px;background:var(--blue);}
.bar-fill.red{background:var(--red);}
.bar-fill.green{background:var(--green);}
.bar-fill.amber{background:var(--amber);}
.bar-fill.teal{background:var(--teal);}
.table-wrap{overflow-x:auto;border:1px solid var(--line);border-radius:8px;background:var(--panel);}
table{width:100%;border-collapse:collapse;min-width:600px;font-size:13px;}
th,td{padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top;}
th{position:sticky;top:0;background:#eef2f7;text-align:left;color:#334155;font-weight:800;z-index:1;}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums;}
tr:last-child td{border-bottom:0;}
tr.total td{font-weight:800;background:#f8fafc;}
tr.hotrow td{background:#fff7f7;}
tr.lowrow td{background:#f7fbff;}
.chart{width:100%;min-height:270px;padding-top:4px;}
svg{max-width:100%;height:auto;}
.chart-note{margin:8px 0 0;color:var(--muted);font-size:13px;}
.legend{display:flex;gap:12px;flex-wrap:wrap;margin:0 0 10px;color:var(--muted);font-size:13px;}
.legend span::before{content:"";display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:-1px;background:var(--blue);}
.legend .continue::before{background:var(--amber);}
.legend .closed::before{background:var(--green);}
details{overflow:hidden;}
details+details{margin-top:12px;}
summary{cursor:pointer;padding:14px 18px;font-weight:800;background:#f8fafc;}
details .body{padding:16px 18px 18px;}
.callout{border-left:5px solid var(--amber);background:#fffaf0;padding:14px 16px;border-radius:6px;}
.callout strong{display:block;margin-bottom:4px;}
.footer{color:var(--muted);font-size:12px;text-align:right;padding:14px 0 6px;}
p{margin:0 0 12px;}p:last-child{margin-bottom:0;}
@media(max-width:980px){.layout{grid-template-columns:1fr;}aside{position:static;height:auto;}nav{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px;}main{padding:18px;}.cols-4,.cols-3,.cols-2{grid-template-columns:1fr;}}
@media print{body{background:#fff;}.layout{display:block;}aside{display:none;}main{width:100%;padding:0;}.hero,.card,details{box-shadow:none;break-inside:avoid;}section{break-inside:avoid;}}"""


# ──────────────────────────────────────────────────────────────────────
# HTML 生成
# ──────────────────────────────────────────────────────────────────────

def generate_html(ctx: dict) -> str:
    """全セクションを組み立ててHTMLを返す"""

    today = datetime.now().strftime('%Y-%m-%d')
    process = ctx.get('process', '')
    progress = ctx.get('progress', '')
    quality_status = ctx.get('quality_status', '△')
    quality_note = ctx.get('quality_note', '')
    headline = ctx.get('headline', '品質分析レポート')
    lead = ctx.get('lead', '')
    metrics = ctx.get('metrics', [])
    problem_main = ctx.get('problem_main', [])
    problem_specific = ctx.get('problem_specific', [])
    problem_actions = ctx.get('problem_actions', [])
    recent_trend = ctx.get('recent_trend', '')
    missing_notes = ctx.get('missing_notes', [])
    timeline_rows = ctx.get('timeline_rows', [])
    trend_text = ctx.get('trend_text', '')
    root_causes = ctx.get('root_causes', [])
    recent_analysis = ctx.get('recent_analysis', '')
    source_name = ctx.get('source_name', '')

    subtitle = f'{process} / {progress} / {today}'

    # ── サイドバー ────────────────────────────────
    sidebar = f'''
    <aside>
      <div class="brand">
        <h1>品質分析レポート</h1>
        <p>{esc(subtitle)}</p>
      </div>
      <nav aria-label="ページ内ナビゲーション">
        <a href="#overview">総合見解</a>
        <a href="#metrics">工程数値</a>
        <a href="#problem">重点問題</a>
        <a href="#tables">集計表</a>
        <a href="#timeline">時系列</a>
        <a href="#rootcause">根本原因</a>
        <a href="#recent">直近分析</a>
        <a href="#actions">推奨アクション</a>
        <a href="#notes">不足情報</a>
      </nav>
    </aside>'''

    # ── 総合見解（ヒーロー）────────────────────────
    overview_section = f'''
      <section id="overview" class="hero">
        <p class="eyebrow">品質状況 <span class="status">{esc(quality_status)}</span></p>
        <h2>{esc(headline)}</h2>
        <p class="lead">{esc(lead)}</p>
      </section>'''

    # ── 工程数値 ─────────────────────────────────
    metric_cards_html = ''
    for m in metrics:
        metric_cards_html += f'''
          <div class="card metric">
            <div class="label">{esc(m["label"])}</div>
            <div class="value">{esc(m["display_val"])}</div>
            <div class="sub">{esc(m["sub"])}</div>
            <div class="bar-track">
              <div class="bar-fill {esc(m["bar_color"])}" style="width:{m["bar_width"]}%"></div>
            </div>
          </div>'''

    if not metric_cards_html:
        metric_cards_html = '<div class="card" style="grid-column:1/-1"><p style="color:var(--muted)">工程数値データなし</p></div>'

    badge_text = f'{esc(process)} {esc(progress)}' if process else '工程数値'
    metrics_section = f'''
      <section id="metrics">
        <div class="section-title">
          <h2>工程数値</h2>
          <span class="badge info">{badge_text}</span>
        </div>
        <div class="grid cols-4">{metric_cards_html}
        </div>
      </section>'''

    # ── 重点問題 ─────────────────────────────────
    card1 = ul_items(problem_main[:4]) or '<p style="color:var(--muted)">データなし</p>'
    card2 = ul_items(problem_specific[:3]) or '<p style="color:var(--muted)">データなし</p>'
    card3 = (
        ul_items(problem_actions[:3])
        if problem_actions
        else f'<p style="color:var(--muted);font-size:14px">{esc(recent_trend[:200]) if recent_trend else "データなし"}</p>'
    )

    problem_section = f'''
      <section id="problem">
        <div class="section-title">
          <h2>重点問題</h2>
          <span class="badge hot">要対応</span>
        </div>
        <div class="grid cols-3">
          <div class="card">
            <h3>真の問題点</h3>
            {card1}
          </div>
          <div class="card">
            <h3>特異点・特定担当者/機能</h3>
            {card2}
          </div>
          <div class="card">
            <h3>推奨対策</h3>
            {card3}
          </div>
        </div>
      </section>'''

    # ── 集計表 ───────────────────────────────────
    # 機能別バグ総数テーブル
    func_display_headers = ctx.get('func_display_headers', [])
    func_display_rows = ctx.get('func_display_rows', [])
    func_tbl_html = table_to_html(func_display_headers, func_display_rows)

    # 担当者・障害区分・作込工程 を観点ごとに分割して3テーブルに
    assignee_defect_rows = ctx.get('assignee_defect_rows', [])

    def _build_subtable(obs_key: str, col_header: str) -> str:
        """combined rows から観点 = obs_key の行だけ取り出してテーブル HTML を生成"""
        filtered = [(val, cnt, note, cls) for obs, val, cnt, note, cls in assignee_defect_rows if obs == obs_key]
        if not filtered:
            return '<p style="color:var(--muted);font-size:13px">データなし</p>'
        rows_html = ''
        for val, cnt, note, cls in filtered:
            cls_attr = f' class="{cls}"' if cls else ''
            rows_html += (
                f'<tr{cls_attr}>'
                f'<td>{esc(val)}</td>'
                f'<td class="num">{esc(cnt)}</td>'
                f'<td style="font-size:12px;color:var(--muted)">{esc(note)}</td>'
                f'</tr>'
            )
        return (
            '<div class="table-wrap"><table>'
            f'<thead><tr><th>{esc(col_header)}</th><th class="num">件数</th><th>見立て</th></tr></thead>'
            f'<tbody>{rows_html}</tbody></table></div>'
        )

    assignee_tbl_html = _build_subtable('担当者', '担当者')
    defect_tbl_html   = _build_subtable('障害区分', '障害区分')
    process_tbl_html  = _build_subtable('作込工程', '作込工程')

    # 原因区分別の構成（比率バー付き）
    cause_breakdown = ctx.get('cause_breakdown', [])
    if cause_breakdown:
        cause_rows_html = ''
        for name, cnt, pct in cause_breakdown:
            bar = f'<div style="height:8px;border-radius:4px;background:var(--blue);width:{pct}%"></div>'
            cause_rows_html += (
                f'<tr>'
                f'<td>{esc(name)}</td><td class="num">{cnt}</td>'
                f'<td style="width:40%;padding-right:12px">{bar}</td>'
                f'<td class="num">{pct}%</td>'
                f'</tr>'
            )
        cause_tbl_html = (
            '<div class="table-wrap"><table>'
            '<thead><tr><th>原因区分</th><th class="num">件数</th><th>比率</th><th class="num">%</th></tr></thead>'
            f'<tbody>{cause_rows_html}</tbody></table></div>'
        )
    else:
        cause_tbl_html = '<p style="color:var(--muted);font-size:13px">データなし</p>'

    tables_section = f'''
      <section id="tables">
        <div class="section-title">
          <h2>集計表</h2>
          <span class="badge">主要指標</span>
        </div>
        <div class="card">
          <h3>機能別バグ総数</h3>
          {func_tbl_html}
        </div>
        <div class="grid cols-3" style="margin-top:16px">
          <div class="card">
            <h3>担当者</h3>
            {assignee_tbl_html}
          </div>
          <div class="card">
            <h3>障害区分</h3>
            {defect_tbl_html}
          </div>
          <div class="card">
            <h3>作込工程</h3>
            {process_tbl_html}
          </div>
        </div>
        <div class="card" style="margin-top:16px">
          <h3>原因区分別の構成</h3>
          {cause_tbl_html}
        </div>
      </section>'''

    # ── 時系列 ───────────────────────────────────
    svg_html = generate_svg_linechart(timeline_rows)
    svg_convergence_html = generate_svg_convergence_chart(timeline_rows)

    if timeline_rows:
        max_new = max(r['new'] for r in timeline_rows)
        tl_badge_cls = 'hot' if max_new >= 5 else 'warn'
        tl_badge_txt = f'最大新規 {max_new}件/日'

        # 残存バグの増減で収束判定バッジ
        cum_n = cum_r = 0
        remaining_list = []
        for r in timeline_rows:
            cum_n += r['new']
            cum_r += r['resolved']
            remaining_list.append(cum_n - cum_r)
        final_remaining = remaining_list[-1] if remaining_list else 0
        peak_remaining = max(remaining_list) if remaining_list else 0
        if peak_remaining > 0 and final_remaining <= peak_remaining * 0.5:
            conv_badge_cls = 'good'
            conv_badge_txt = f'収束傾向（残存 {final_remaining}件）'
        elif final_remaining <= peak_remaining * 0.8:
            conv_badge_cls = 'warn'
            conv_badge_txt = f'収束途中（残存 {final_remaining}件）'
        else:
            conv_badge_cls = 'hot'
            conv_badge_txt = f'未収束（残存 {final_remaining}件）'
    else:
        tl_badge_cls = 'info'
        tl_badge_txt = 'データなし'
        conv_badge_cls = 'info'
        conv_badge_txt = 'データなし'
        final_remaining = 0

    chart_note = ''
    if trend_text:
        first_sent = re.split(r'[。\n]', trend_text)[0].strip()
        chart_note = first_sent + '。' if first_sent else ''

    trend_paras = [p.strip() for p in re.split(r'\n\n+', trend_text) if p.strip()] if trend_text else []
    trend_html = ''.join(
        f'<p style="margin:0 0 10px">{esc(p[:400])}</p>'
        for p in trend_paras[:3]
    )
    trend_card = f'<div class="card" style="margin-top:16px"><h3>傾向分析</h3>{trend_html}</div>' if trend_html else ''

    timeline_section = f'''
      <section id="timeline">
        <div class="section-title">
          <h2>時系列</h2>
          <span class="badge {tl_badge_cls}">{esc(tl_badge_txt)}</span>
        </div>
        <div class="card">
          <h3>日別 新規・継続・解消バグ数</h3>
          <div class="legend">
            <span>新規</span>
            <span class="continue">継続</span>
            <span class="closed">解消</span>
          </div>
          <div class="chart">{svg_html}</div>
          <p class="chart-note">{esc(chart_note)}</p>
        </div>
        <div class="card" style="margin-top:16px">
          <div style="display:flex;align-items:center;gap:10px;margin-bottom:10px">
            <h3 style="margin:0">バグ収束曲線</h3>
            <span class="badge {conv_badge_cls}" style="font-size:12px">{esc(conv_badge_txt)}</span>
          </div>
          <div style="display:flex;gap:14px;flex-wrap:wrap;margin:0 0 10px;font-size:13px;color:var(--muted)">
            <span style="color:#dc2626">&#9632; 発生累計</span>
            <span style="color:#16a34a">&#9632; 解消累計</span>
            <span style="color:#7c3aed">&#9632; 残存バグ</span>
            <span style="color:#94a3b8">&#9135;&#9135; 理想収束ライン</span>
          </div>
          <div class="chart">{svg_convergence_html}</div>
          <p class="chart-note">残存バグ線が理想収束ライン（点線）に近づくほど収束が進んでいる状態です。</p>
        </div>
        {trend_card}
      </section>'''

    # ── 根本原因（アコーディオン）────────────────
    rc_html = ''
    first = True
    for cause in root_causes:
        open_attr = ' open' if first else ''
        first = False
        items_html = ul_items(cause['items']) if cause['items'] else ''
        body_lines = [
            l.strip() for l in cause['body'].split('\n')
            if l.strip() and not l.strip().startswith('-') and not l.strip().startswith('[')
        ]
        body_html = ''.join(
            f'<p style="margin:0 0 8px">{esc(l[:250])}</p>'
            for l in body_lines[:2]
        )
        rc_html += f'''
        <details{open_attr}>
          <summary>{esc(cause["num"])}. {esc(cause["title"])}</summary>
          <div class="body">
            {body_html}
            {items_html}
          </div>
        </details>'''

    if not rc_html:
        rc_html = '<div class="card"><p style="color:var(--muted)">根本原因データなし</p></div>'

    rootcause_section = f'''
      <section id="rootcause">
        <div class="section-title">
          <h2>根本原因</h2>
          <span class="badge warn">分析結果</span>
        </div>
        {rc_html}
      </section>'''

    # ── 直近分析 ─────────────────────────────────
    recent_html = render_recent_analysis(recent_analysis)

    recent_section = f'''
      <section id="recent">
        <div class="section-title">
          <h2>直近分析</h2>
          <span class="badge info">直近期間</span>
        </div>
        {recent_html}
      </section>'''

    # ── 推奨アクション ───────────────────────────
    immediate_actions, systematic_actions = classify_actions(problem_actions)

    def build_action_li(items: list, fallback: str) -> str:
        if not items:
            return f'<li style="color:var(--muted);font-size:13px">{fallback}</li>'
        li = ''
        for action in items:
            bold_m = re.match(r'\*\*(.+?)\*\*\s*(.*)', action)
            if bold_m:
                atitle = bold_m.group(1)
                adesc = bold_m.group(2)[:200]
            else:
                parts = action.split('。')
                atitle = strip_md(parts[0])[:60]
                adesc = ('。'.join(parts[1:2])).strip()[:200] if len(parts) > 1 else ''
            li += (
                f'<li style="margin-bottom:10px">'
                f'<strong style="font-size:13px">{esc(atitle)}</strong>'
                + (f'<span style="display:block;font-size:12px;color:var(--muted);margin-top:2px">{esc(adesc)}</span>' if adesc else '')
                + f'</li>'
            )
        return li

    imm_li = build_action_li(immediate_actions[:4], '対策案データなし')
    sys_li = build_action_li(systematic_actions[:4], '仕組み化対策データなし')

    actions_section = f'''
      <section id="actions">
        <div class="section-title">
          <h2>推奨アクション</h2>
          <span class="badge good">即時実行</span>
        </div>
        <div class="grid cols-2">
          <div class="card">
            <h3 style="color:var(--red)">最優先（即時実行）</h3>
            <ol class="action-list">{imm_li}</ol>
          </div>
          <div class="card">
            <h3 style="color:var(--blue)">仕組み化</h3>
            <ol class="action-list">{sys_li}</ol>
          </div>
        </div>
      </section>'''

    # ── 分析上の注意 ─────────────────────────────
    missing_html = ul_items(missing_notes) if missing_notes else '<p style="color:var(--muted)">未入力情報なし</p>'

    # 判定コメント: quality_note（品質状況欄）+ reason_text（評価結果の理由）
    reason_text_raw = ctx.get('reason_text', '')
    reason_lines = [
        strip_md(l.strip())
        for l in reason_text_raw.split('\n')
        if l.strip() and not l.strip().startswith('[')
    ]
    reason_paras = ''.join(
        f'<p style="margin:6px 0 0;font-size:13px">{esc(l)}</p>'
        for l in reason_lines[:5]
        if l
    )
    callout_note_top = f'<p style="margin:4px 0 0">{esc(quality_note)}</p>' if quality_note else ''

    notes_section = f'''
      <section id="notes">
        <div class="section-title">
          <h2>分析上の注意</h2>
          <span class="badge warn">追加情報で精度向上</span>
        </div>
        <div class="grid cols-2">
          <div class="card">
            <h3>未入力・不足情報</h3>
            {missing_html}
          </div>
          <div class="card">
            <h3>判定の見方</h3>
            <div class="callout">
              <strong>現時点の判断: {esc(quality_status)}</strong>
              {callout_note_top}
              {reason_paras}
            </div>
          </div>
        </div>
      </section>'''

    footer = f'<p class="footer">Source: {esc(source_name)} / Generated: {today}</p>'

    # ── 組み立て ──────────────────────────────────
    return f'''<!doctype html>
<html lang="ja">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>品質分析レポート - {esc(process)}</title>
  <style>{CSS}</style>
</head>
<body>
  <div class="layout">
    {sidebar}
    <main>
      {overview_section}
      {metrics_section}
      {problem_section}
      {tables_section}
      {timeline_section}
      {rootcause_section}
      {recent_section}
      {actions_section}
      {notes_section}
      {footer}
    </main>
  </div>
</body>
</html>'''


# ──────────────────────────────────────────────────────────────────────
# エントリポイント
# ──────────────────────────────────────────────────────────────────────

def main():
    if len(sys.argv) < 2:
        print('Usage: python convert.py <input.md> [output.html]')
        sys.exit(1)

    input_path = Path(sys.argv[1])
    if not input_path.exists():
        print(f'Error: File not found: {input_path}', file=sys.stderr)
        sys.exit(1)

    output_path = Path(sys.argv[2]) if len(sys.argv) > 2 else input_path.with_suffix('.html')

    print(f'Reading : {input_path}')
    content = input_path.read_text(encoding='utf-8')

    # ── セクション分割 ────────────────────────────
    h1 = split_h1_sections(content)
    ov_h2 = split_h2_sections(h1.get('◆総合見解', ''))
    tl_h2 = split_h2_sections(h1.get('◆時系列分析', ''))

    # ── 工程数値情報 ──────────────────────────────
    process, progress, metrics = parse_metrics(ov_h2.get('工程数値情報', ''))

    # ── 品質状況 ──────────────────────────────────
    quality_status, quality_note = parse_quality_status(ov_h2.get('品質状況', ''))

    # ── 評価結果の理由 → lead ─────────────────────
    reason_text = ov_h2.get('評価結果の理由', '')
    lead_lines = [l.strip() for l in reason_text.split('\n') if l.strip() and not l.startswith('[')]
    lead = strip_md(lead_lines[0])[:300] if lead_lines else ''

    # ── 一番問題のある個所 ────────────────────────
    problem_text = ov_h2.get('一番問題のある個所', '')
    problem_main, problem_specific, problem_actions = parse_problem_cards(problem_text)

    # ── 見出し文 ──────────────────────────────────
    headline = extract_headline(problem_text, reason_text)

    # ── 直近の傾向 ────────────────────────────────
    recent_trend = strip_md(ov_h2.get('直近の傾向', ''))

    # ── 未入力情報 ────────────────────────────────
    missing_notes = build_missing_notes(ov_h2.get('未入力集計表', ''))

    # ── 直近バグ集計表 ────────────────────────────
    recent_bugs_key = next(
        (k for k in ov_h2 if '直近分析開始日' in k or ('バグ集計表' in k and '直近' in k)),
        ''
    )
    recent_bugs_headers, recent_bugs_rows = parse_markdown_table(ov_h2.get(recent_bugs_key, ''))

    # ── 担当者別集計表 ────────────────────────────
    assignee_text = ov_h2.get('担当者別集計表', '')
    if not assignee_text:
        asgn_h2 = split_h2_sections(h1.get('◆担当者別分析', ''))
        assignee_text = asgn_h2.get('担当者別集計表', '')
    assignee_headers, assignee_rows = parse_markdown_table(assignee_text)

    # ── 作込工程別集計表 ──────────────────────────
    process_tbl_text = ov_h2.get('作込工程別集計表', '')
    if not process_tbl_text:
        proc_h2 = split_h2_sections(h1.get('◆作込工程別分析', ''))
        process_tbl_text = proc_h2.get('作込工程別集計表', '')
    process_tbl_headers, process_tbl_rows = parse_markdown_table(process_tbl_text)

    # ── 機能別集計表 ──────────────────────────────
    func_tbl_headers, func_tbl_rows = parse_markdown_table(ov_h2.get('機能別集計表', ''))
    func_display_headers, func_display_rows = build_function_display_table(func_tbl_headers, func_tbl_rows)

    # ── 障害区分別集計表 ──────────────────────────
    defect_tbl_headers, defect_tbl_rows = parse_markdown_table(ov_h2.get('障害区分別集計表', ''))

    # ── 担当者+障害区分 結合ビュー ────────────────
    assignee_defect_rows = build_assignee_defect_rows(
        assignee_headers, assignee_rows,
        defect_tbl_headers, defect_tbl_rows,
        process_tbl_headers, process_tbl_rows,
    )

    # ── 原因区分別構成 ────────────────────────────
    cause_breakdown = build_cause_breakdown(assignee_headers, assignee_rows)
    if not cause_breakdown:
        cause_breakdown = build_cause_breakdown(func_tbl_headers, func_tbl_rows)

    # ── 特異点 → 根本原因 ─────────────────────────
    root_cause_text = ov_h2.get('特異点の発生事象の傾向と根本原因、対策例', '')
    root_causes = parse_root_causes(root_cause_text)

    # ── 時系列 ────────────────────────────────────
    timeline_rows = parse_timeline_table(tl_h2.get('日別集計表', ''))
    trend_text = strip_md(tl_h2.get('■傾向分析', ''))[:600]

    # ── 直近の分析 ────────────────────────────────
    recent_analysis = h1.get('◆直近の分析', '')

    # ── HTML 生成 ─────────────────────────────────
    ctx = dict(
        source_name=input_path.name,
        process=process,
        progress=progress,
        quality_status=quality_status,
        quality_note=quality_note,
        headline=headline,
        lead=lead,
        metrics=metrics,
        problem_main=problem_main,
        problem_specific=problem_specific,
        problem_actions=problem_actions,
        recent_trend=recent_trend,
        missing_notes=missing_notes,
        recent_bugs_headers=recent_bugs_headers,
        recent_bugs_rows=recent_bugs_rows,
        assignee_headers=assignee_headers,
        assignee_rows=assignee_rows,
        process_tbl_headers=process_tbl_headers,
        process_tbl_rows=process_tbl_rows,
        func_display_headers=func_display_headers,
        func_display_rows=func_display_rows,
        assignee_defect_rows=assignee_defect_rows,
        cause_breakdown=cause_breakdown,
        timeline_rows=timeline_rows,
        trend_text=trend_text,
        root_causes=root_causes,
        recent_analysis=recent_analysis,
        reason_text=reason_text,
    )

    html_content = generate_html(ctx)

    output_path.write_text(html_content, encoding='utf-8')
    print(f'Output  : {output_path}')
    print('Done! ブラウザで開いて確認してください。')


if __name__ == '__main__':
    main()
