"""T20 非实体小对象：521（未命名辅助类）、545 TDbBuildingManager、546 TDbOpeningDetailManager。

共用前缀（非实体 AcDbObject 公共头，从 header_end_bit-2 起）：
  nreactors (blong)；xdict_missing (B)；has_ds (B)
  handle 流: owner, reactors..., [xdict]
对象体：
  545 TDbBuildingManager @0x1c42c420：
     ver byte（样本 1；<2 有效）
     ushort count（明文 bit-short，+0x148）
     count × { ushort subcount → subcount × string; string name; TDbBuildingInfo::Read }
     end
  546 TDbOpeningDetailManager @0x1c42e400：
     ver byte（1）
     enc byte（19）
     ushort count = TDReadItem(ushort) 从 text 流加密串解出（样本 "0" → 0）
     count × { string name; TDbOpeningDetailInfo::Read }
     end
  521（未命名，0x2b9/0x446）：
     ushort count（bit-short，样本 0） → 空表；另有 1 个挂起句柄（0x2b2 / 0x1f，type 49）
本文件先覆盖 545、546；521 用同框架读出 count 与挂起句柄。

文本流结束位置由 handle_stream_start 前的 flag+长度字段确定（get_text_stream）。
尾部：handle 流可带全 1 填充；main 结束于 text_start（有文本时）或 hs-1（无文本时）。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from common_entity import BR
from t20_parse import get_text_stream, TextStream


def common_nonentity(objs, hd, h, out):
    r = BR(objs, hd['header_end_bit'] - 2)
    hr = BR(objs, hd['handle_stream_start'])
    out['nreact'] = r.blong()
    out['xd_missing'] = r.bits(1)
    out['has_ds'] = r.bits(1)
    out['owner'] = hex(hr.handle(h))
    out['reactors'] = [hex(hr.handle(h)) for _ in range(out['nreact'])]
    if not out['xd_missing']:
        out['xdict'] = hex(hr.handle(h))
    return r, hr


def finish(objs, hd, h, r, hr, tx, ts, tsz, out):
    hend = hd['handle_stream_start'] + hd['handle_bits']
    pad = ''
    if hr.p < hend:
        pad = ''.join(str(hr.bits(1)) for _ in range(hend - hr.p))
    out['tail_pad'] = pad
    out['end'] = {'main': r.p, 'text_start': ts, 'tx': tx.r.p if tx else None,
                  'text_end': (ts + tsz) if ts is not None else None,
                  'hr': hr.p, 'handle_end': hend}
    text_ok = (tx is None) or (tx.r.p == ts + tsz)
    main_ok = (r.p == (ts if ts is not None else hd['handle_stream_start'] - 1))
    out['closed'] = bool(main_ok and text_ok and set(pad) <= {'1'})
    return out


def parse_small(objs, mp, h):
    hd = parse_object_header(objs, mp[h])
    out = {'handle': hex(h), 'type': hd['type'], 'size': hd['size']}
    ts, tsz = get_text_stream(objs, hd)
    out['has_text'] = ts is not None
    r, hr = common_nonentity(objs, hd, h, out)

    if hd['type'] == 545:
        out['ver'] = r.byte()
        n = r.bshort(); out['count'] = n
        items = []
        for _ in range(n):
            sub = r.bshort()
            subs = []
            tx = TextStream(objs, ts)
            for _ in range(sub):
                subs.append(tx.read_str()[0])
            it = {'sub': subs, 'name': tx.read_str()[0], 'info_off': r.p}
            items.append(it)
        out['items'] = items
        tx = TextStream(objs, ts) if ts is not None else None

    elif hd['type'] == 546:
        out['ver'] = r.byte()
        enc = r.byte(); out['enc'] = enc
        tx = TextStream(objs, ts)
        c_raw = tx.read_str()[0]
        cnt = int(float(decrypt_t20(c_raw, enc, 0))) if c_raw else 0
        out['count'] = cnt
        out['count_raw'] = c_raw
        out['items'] = []

    elif hd['type'] == 521:
        n = r.bshort(); out['count'] = n
        out['extra_handle'] = hex(hr.handle(h))
        tx = None

    else:
        raise NotImplementedError('type %d' % hd['type'])

    return finish(objs, hd, h, r, hr, tx, ts, tsz, out)


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x2b9, 0x446, 0x6ef, 0x6f0]
    out = [parse_small(objs, mp, h) for h in hs]
    txt = json.dumps(out, ensure_ascii=False, indent=1, default=str)
    print(txt)
    open('/opt/data/cache/scratch/rea-out/t20_smallobj_parse.json', 'w').write(txt)
