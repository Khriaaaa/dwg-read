"""全量 sweep：对 TZ_native4.dwg 中所有 TCH 类 (520–546) 对象跑解析器并做三流闭合校验。

闭合判据：
  main 结束 == text_start（有文本流）/ hs-1（无文本流）
  text 结束 == text_start + text_size
  handle 结束 <= hs + handle_bits 且剩余位全为 '1' 填充
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import open_dwg
from common_entity import BR
from dwg_classes_objects import parse_object_header
from t20_parse import get_text_stream

import t20_config, t20_smallobj, t20_wall, t20_opening, t20_column
import t20_parse, t20_dim2, t20_symbindex, t20_symbsection, t20_drawname
import t20_mtext, t20_radiusdim, t20_rectstair, t20_symbmulti, t20_symbcomp
import t20_symbarrow, t20_symbcut, t20_symbelev, t20_axislabelset
import t20_multistair, t20_parstair, t20_mountroof, t20_dwgidx

T2P = {520: t20_config.parse_config, 521: t20_smallobj.parse_small,
       522: None, 523: t20_opening.parse_opening, 524: t20_column.parse_column,
       525: None, 526: t20_dim2.parse_dim2, 527: t20_symbindex.parse_symbindex,
       528: t20_symbsection.parse_symbsection, 529: t20_drawname.parse_drawname,
       530: t20_mtext.parse_mtext, 531: t20_radiusdim.parse_radiusdim,
       532: t20_rectstair.parse_rectstair, 533: t20_symbmulti.parse_symbmulti,
       536: t20_symbcomp.parse_symbcomp, 537: t20_symbarrow.parse_symbarrow,
       538: t20_symbcut.parse_symbcut, 539: t20_symbelev.parse_symbelev,
       540: t20_axislabelset.parse_axislabelset, 541: t20_multistair.parse_multistair,
       542: t20_parstair.parse_parstair, 543: t20_mountroof.parse_mountroof,
       544: t20_dwgidx.parse_dwgidx, 545: t20_smallobj.parse_small,
       546: t20_smallobj.parse_small}


def closure(objs, hd, r):
    hs = hd['handle_stream_start']; hb = hd['handle_bits']
    hend = hs + hb
    ts, tsz = get_text_stream(objs, hd)
    if 'closed' in r:
        return bool(r['closed']), r.get('end', {})
    main_end = r.get('main_end_bit')
    text_end = r.get('text_end_bit')
    hr_p = None
    if main_end is None and 'br' in r:
        main_end = r['br'].p
        text_end = r['tx'].r.p if r.get('tx') else None
        hr_p = r['hr'].p if r.get('hr') else None
    if main_end is None and 'stream_end' in r:
        se = r['stream_end']
        main_end, text_end, hr_p = se['main_bit'], se['text_bit'], se['handle_bit']
    if main_end is None:
        return None, {'note': 'no position fields'}
    if hr_p is None:
        hr_p = r.get('handle_pos_after') or r.get('hr_pos')
    # main
    exp_main = ts if ts is not None else hs - 1
    main_ok = (main_end == exp_main)
    text_ok = True
    if ts is not None and text_end is not None:
        text_ok = (text_end == ts + tsz)
    handle_ok = None
    pad = None
    if hr_p is not None:
        if hr_p <= hend:
            b = BR(objs, hr_p)
            pad = ''.join(str(b.bits(1)) for _ in range(hend - hr_p))
        else:
            pad = 'OVER'
        handle_ok = (pad is not None and pad != 'OVER' and set(pad) <= {'1'})
    closed = main_ok and text_ok and (handle_ok is not False)
    return bool(closed), {'main_end': main_end, 'exp_main': exp_main,
                          'text_end': text_end, 'text_end_expected': (ts + tsz) if ts is not None else None,
                          'hr_p': hr_p, 'hend': hend, 'pad': pad,
                          'main_ok': main_ok, 'text_ok': text_ok, 'handle_ok': handle_ok}


def main():
    objs, mp = open_dwg()
    rows = []
    for h, off in sorted(mp.items()):
        hd = parse_object_header(objs, off)
        t = hd['type']
        if t not in T2P:
            continue
        err = ''
        try:
            if t == 522:
                r = t20_wall.parse_tdbwall(objs, hd)
            elif t == 525:
                r = t20_parse.parse_tdbtext_full(objs, hd)
            else:
                r = T2P[t](objs, mp, h)
            ok, info = closure(objs, hd, r)
        except Exception as e:
            ok, info = False, {}
            err = '%s: %s' % (type(e).__name__, e)
        rows.append({'handle': hex(h), 'type': t, 'closed': ok, 'err': err, 'info': info})
    ok_n = sum(1 for r in rows if r['closed'])
    print('total', len(rows), 'closed', ok_n)
    for r in rows:
        if not r['closed']:
            print('BAD', r['handle'], r['type'], r['err'], json.dumps(r['info'], default=str)[:300])
    json.dump({'total': len(rows), 'closed': ok_n, 'rows': rows},
              open('/opt/data/cache/scratch/rea-out/t20_sweep_verify.json', 'w'),
              ensure_ascii=False, indent=1, default=str)


if __name__ == '__main__':
    main()
