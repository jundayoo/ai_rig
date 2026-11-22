#!/usr/bin/env python3
"""じゅんの指摘の台帳(docs/findings/findings.json)を、決まった書式で足す・直す・読む道具。標準ライブラリだけ。

  python3 tools/kf_ledger.py list [--open]                 # 1 件 1 行。印 = OK / まとめてOK / 断念 / —
  python3 tools/kf_ledger.py next                          # 次の作業を言う前に読む物(やらない物 → じゅんの OK がまだ無い物)
  python3 tools/kf_ledger.py show F39                      # その 1 件の全部の欄
  python3 tools/kf_ledger.py add --area <字> --jun <字> [--date YYYY-MM-DD] [--json <欄の辞書のファイル>]
  python3 tools/kf_ledger.py set F44 --field status --text <字>      # 欄を置き換える
  python3 tools/kf_ledger.py append F44 --field note --text <字>     # 欄の後ろに足す(jun は ' → ' でつなぐ)
  python3 tools/kf_ledger.py evidence F44 --path <docs/findings/ からの相対の場所> --what <何の証拠か>   # 証拠を 1 個足す(同じ場所なら説明を置き換える)
  python3 tools/kf_ledger.py ok F44 --words <じゅんの言葉> [--replace]   # jun_ok を入れる
  python3 tools/kf_ledger.py check                         # 書式の点検だけ
どのコマンドも --file <台帳> で別の台帳を指せる(省くと docs/findings/findings.json)。

守る書式: json.dumps(台帳, ensure_ascii=False, indent=1) + 最後の改行は元のまま。
書く前に必ず読み直し、「読んだ物を同じ書式で書き出すと元と 1 字も違わない」事を確かめる。違ったら何も書かずに終了コード 2 で止まる。
じゅんの言葉(jun・jun_ok)は、渡された字をそのまま入れる(言い換えない・切らない)。
「断念」(status が「断念」で始まる物)は、じゅんに言われるまでやらない。next で必ず読む。
終了コード: 0 = 成功 / 1 = 使い方の間違い・点検の外れ / 2 = 台帳の書式が元と違うので止まった"""
import argparse, datetime, json, os, re, sys

DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'findings', 'findings.json')
ORDER = ['id', 'date', 'area', 'jun', 'pose', 'cause', 'cause_measured', 'rule', 'check', 'evidence', 'fix', 'note', 'status']
REQUIRED = ['id', 'date', 'area', 'jun', 'status']
TAIL = ['jun_ok', 'jun_ok_parts', 'jun_ok_bulk']  # 欄の並びで、後ろに来る物
LOCKED = {'id', 'jun', 'jun_ok', 'jun_ok_bulk'}
JSON_FORBIDDEN = {'id', 'jun', 'jun_ok', 'jun_ok_bulk'}


def die(msg, code=1):
    print(msg, file=sys.stderr)
    sys.exit(code)


def dump(d):
    return json.dumps(d, ensure_ascii=False, indent=1)


def load(path):
    """読んで返す。(台帳, 最後の改行) 同じ書式で書き出して元と違うなら、止まる(終了コード 2)。"""
    with open(path, encoding='utf-8', newline='') as f:
        text = f.read()
    try:
        d = json.loads(text)
    except Exception as e:
        die(f'台帳が JSON として読めない: {e}', 2)
    nl = '\n' if text.endswith('\n') else ''
    if dump(d) + nl != text:
        die('止まった: 読んだ台帳を同じ書式(ensure_ascii=False・字下げ 1)で書き出すと、元のファイルと違う。何も書いていない', 2)
    if not isinstance(d, dict) or not isinstance(d.get('findings'), list):
        die('台帳の形が違う(findings の並びが無い)', 2)
    return d, nl


def save(path, d, nl):
    text = dump(d) + nl
    tmp = path + '.tmp_ledger'
    with open(tmp, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    os.replace(tmp, path)


def num(i):
    m = re.fullmatch(r'F(\d+)', i.get('id', '') if isinstance(i, dict) else '')
    return int(m.group(1)) if m else None


def find(d, fid):
    for it in d['findings']:
        if it.get('id') == fid:
            return it
    die(f'{fid} は台帳に無い')


def mark(it):
    st = str(it.get('status', ''))
    if st.startswith('断念'):          # status が「断念」で始まる物だけ(ほかの件の断念に触れているだけの文は入れない)
        return '断念'
    if it.get('jun_ok'):
        return 'OK'
    if it.get('jun_ok_bulk'):
        return 'まとめてOK'
    return '—'


def put(it, field, value):
    """欄を置く。もう有れば同じ位置。無ければ、jun_ok 系より前の最後に足す。"""
    if field in it:
        it[field] = value
        return
    keys = list(it.keys())
    tail_at = [k for k in keys if k in TAIL]
    new = {}
    inserted = False
    for k in keys:
        if k in TAIL and not inserted:
            new[field] = value
            inserted = True
        new[k] = it[k]
    if not inserted:
        new[field] = value
    it.clear()
    it.update(new)


def cmd_list(a):
    d, _ = load(a.file)
    for it in d['findings']:
        m = mark(it)
        if a.open and m not in ('—', '断念'):
            continue
        print(f"{it.get('id')} | {it.get('date')} | {it.get('area')} | {m} | {str(it.get('status', ''))[:50]}")


def cmd_next(a):
    d, _ = load(a.file)
    fs = d['findings']
    print('== やらない物(断念済み。じゅんに言われるまで、候補・選択肢・予定にも出さない) ==')
    n = 0
    for it in fs:
        if str(it.get('status', '')).startswith('断念'):
            n += 1
            print(f"{it.get('id')} | {it.get('area')} | {it.get('status')}")
            print(f"    じゅん: …{str(it.get('jun', ''))[-80:]}")
    if not n:
        print('(無し)')
    print()
    print('== じゅんの OK がまだ無い物 ==')
    n = 0
    for it in fs:
        if mark(it) == '—':
            n += 1
            print(f"{it.get('id')} | {it.get('area')} | {str(it.get('status', ''))[:80]}")
    if not n:
        print('(無し)')


def cmd_show(a):
    d, _ = load(a.file)
    it = find(d, a.id)
    for k, v in it.items():
        if isinstance(v, str):
            print(f'[{k}] {v}')
        else:
            print(f'[{k}] {json.dumps(v, ensure_ascii=False, indent=1)}')
        print()


def cmd_add(a):
    d, nl = load(a.file)
    extra = {}
    if a.json:
        with open(a.json, encoding='utf-8') as f:
            extra = json.load(f)
        if not isinstance(extra, dict):
            die('--json のファイルは欄の辞書にする')
        bad = JSON_FORBIDDEN & set(extra)
        if bad:
            die(f'--json に入れられない欄: {", ".join(sorted(bad))}')
        unknown = set(extra) - set(ORDER)
        if unknown:
            die(f'知らない欄: {", ".join(sorted(unknown))}')
        if 'evidence' in extra and not isinstance(extra['evidence'], list):
            die('evidence はリストにする')
        for k, v in extra.items():
            if k != 'evidence' and not isinstance(v, str):
                die(f'{k} は字にする')
    if a.date:
        try:
            datetime.date.fromisoformat(a.date)
        except ValueError:
            die('--date は YYYY-MM-DD')
    ids = [num(i) for i in d['findings'] if num(i) is not None]
    new_id = f'F{(max(ids) if ids else 0) + 1:02d}'
    it = {}
    for k in ORDER:
        if k == 'id':
            it[k] = new_id
        elif k == 'date':
            it[k] = a.date or extra.get('date') or datetime.date.today().isoformat()
        elif k == 'area':
            it[k] = a.area
        elif k == 'jun':
            it[k] = a.jun
        elif k == 'evidence':
            it[k] = extra.get(k, [])
        else:
            it[k] = extra.get(k, '')
    d['findings'].append(it)
    save(a.file, d, nl)
    print(f'{new_id} を足した(area={a.area})')
    print(new_id)


def field_check(it, field, verb):
    if field in LOCKED and not (verb == 'append' and field == 'jun'):
        die(f'{field} は {verb} で変えられない')
    if field not in it and field not in ORDER:
        die(f'知らない欄: {field}')
    if field in it and not isinstance(it[field], str):
        die(f'{field} は字の欄ではないので {verb} できない')


def cmd_set(a):
    d, nl = load(a.file)
    it = find(d, a.id)
    field_check(it, a.field, 'set')
    put(it, a.field, a.text)
    save(a.file, d, nl)
    print(f'{a.id} の {a.field} を置き換えた({len(a.text)} 字)')


def cmd_append(a):
    d, nl = load(a.file)
    it = find(d, a.id)
    if a.field == 'jun_ok':
        die('jun_ok には append は使えない(ok を使う)')
    field_check(it, a.field, 'append')
    prev = it.get(a.field, '')
    if not prev:
        new = a.text
    elif a.field == 'jun':
        new = prev + ' → ' + a.text
    else:
        new = (prev if prev.endswith('。') else prev + '。') + a.text
    put(it, a.field, new)
    save(a.file, d, nl)
    print(f'{a.id} の {a.field} の後ろに足した({len(a.text)} 字)')


def cmd_evidence(a):
    """証拠を 1 個足す(evidence = [{file, what}] の並び。file は docs/findings/ からの相対)。同じ file があれば what を置き換える"""
    d, nl = load(a.file)
    it = find(d, a.id)
    ev = it.setdefault('evidence', [])
    old = next((e for e in ev if isinstance(e, dict) and e.get('file') == a.path), None)
    if old:
        old['what'] = a.what
    else:
        ev.append({'file': a.path, 'what': a.what})
    save(a.file, d, nl)
    print(f'{a.id} の証拠{"を直した" if old else "に足した"}: {a.path}')


def cmd_ok(a):
    if not a.words or not a.words.strip():
        die('--words は空にできない')
    d, nl = load(a.file)
    it = find(d, a.id)
    if it.get('jun_ok') and not a.replace:
        die(f'{a.id} には、もう jun_ok がある。上書きするなら --replace')
    put(it, 'jun_ok', a.words)
    save(a.file, d, nl)
    print(f'{a.id} の jun_ok を入れた')


def cmd_check(a):
    d, _ = load(a.file)  # 書式が違えば、ここで終了コード 2
    bad = []
    fs = d['findings']
    for n, it in enumerate(fs, 1):
        want = f'F{n:02d}'
        if it.get('id') != want:
            bad.append(f'{n} 番目の id が {it.get("id")}(あるべき: {want}。F01 から順で重ならない)')
        for k in REQUIRED:
            if k not in it:
                bad.append(f'{it.get("id")}: 欄 {k} が無い')
    if bad:
        for b in bad:
            print(b)
        print(f'外れ {len(bad)} 件')
        sys.exit(1)
    print(f'合格: {len(fs)} 件(書式は元と同じ・id は F01 から順・必須の欄あり)')


def main():
    p = argparse.ArgumentParser(description='じゅんの指摘の台帳の道具(詳しくはファイルの先頭)')
    p.error = lambda m: die(f'使い方の間違い: {m}')
    sub = p.add_subparsers(dest='cmd', required=True)

    def mk(name, fn, fid=False):
        s = sub.add_parser(name)
        s.add_argument('--file', default=DEFAULT)
        if fid:
            s.add_argument('id')
        s.set_defaults(fn=fn)
        s.error = lambda m: die(f'使い方の間違い: {m}')
        return s
    s = mk('list', cmd_list)
    s.add_argument('--open', action='store_true')
    mk('next', cmd_next)
    mk('show', cmd_show, True)
    s = mk('add', cmd_add)
    s.add_argument('--area', required=True)
    s.add_argument('--jun', required=True)
    s.add_argument('--date')
    s.add_argument('--json')
    for name, fn in (('set', cmd_set), ('append', cmd_append)):
        s = mk(name, fn, True)
        s.add_argument('--field', required=True)
        s.add_argument('--text', required=True)
    s = mk('evidence', cmd_evidence, True)
    s.add_argument('--path', required=True)
    s.add_argument('--what', required=True)
    s = mk('ok', cmd_ok, True)
    s.add_argument('--words', required=True)
    s.add_argument('--replace', action='store_true')
    mk('check', cmd_check)
    a = p.parse_args()
    a.fn(a)


if __name__ == '__main__':
    main()
