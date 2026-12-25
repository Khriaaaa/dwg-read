"""TDbMText (TCH_MTEXT, class 530) dwgInFields @0x1c36c5e0 解析器（继承 TDbText）。

顺序：TDbText::dwgInFields → 自己的版本字节 v（<=2）→
  v<2: 两个 raw bdouble (0x1a0,0x1a8)
  v==2: subVer(u8) + 两个 TDReadDouble(加密文本, subVer, seed)
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *


def parse_mtext(objs, mp, h):
    d = parse_base(objs, mp, h)
    br, hr, tx, seed = d['br'], d['hr'], d['tx'], d['seed']
    r = d['res'] = {'handle': hex(h), 'type': d['hd']['type'],
                    'ownVer(Text)': d['ownVer'], 'objVer': d['objVer'],
                    'saveVer': d['saveVer'], 'seed': seed, 'flags': d['flags'],
                    'd0': d['d0'], 'd1': d['d1'], 'objkey': d['objkey_raw'],
                    'wcs': d['wcs'], 'xmap': d['xmap'], 'fields': d['fields']}

    # ---- TDbText::dwgInFields (ownVer >= 3 分支) ----
    tv = d['ownVer']
    if tv >= 3:
        sub = br.byte(); r['textSubVer'] = sub

        def dec_t():
            return decrypt_t20(tx.read_str()[0], sub, seed)

        r['h180'] = hex(hr.handle(h))
        r['text'] = tx.read_str()[0]
        r['pt158'] = tuple(br.bdouble() for _ in range(3))
        r['d170'] = float(dec_t() or 0)
        r['d178'] = float(dec_t() or 0)
        r['u188'] = int(dec_t() or 0)
        r['u18c'] = int(dec_t() or 0) & 0xff
        if tv >= 4:
            r['soft400'] = hex(hr.handle(h))
            r['soft198'] = hex(hr.handle(h))
    elif tv >= 1:
        r['unhandled_old_text_branch'] = tv
        return d

    # ---- TDbMText 自己的版本 ----
    mv = br.byte(); r['mtextVer'] = mv
    if mv > 2:
        r['unhandled_mtext_ver'] = mv
        return d
    if mv < 2:
        r['d1a0'] = br.bdouble(); r['d1a8'] = br.bdouble()
    else:
        msub = br.byte(); r['mtextSubVer'] = msub
        r['d1a0'] = float(decrypt_t20(tx.read_str()[0], msub, seed) or 0)
        r['d1a8'] = float(decrypt_t20(tx.read_str()[0], msub, seed) or 0)
    r['end'] = {'main_bit': br.p, 'text_bit': tx.r.p,
                'text_end': d['text_start'] + d['text_size'],
                'handle_bit': hr.p, 'data_end_bit': d['hd']['data_end'] * 8}
    return d


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x3b5]
    for h in hs:
        d = parse_mtext(objs, mp, h)
        print(json.dumps(d['res'], ensure_ascii=False, indent=1, default=str))
