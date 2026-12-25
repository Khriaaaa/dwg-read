"""TDbDimension2 (TCH_DIMENSION2, class 526) dwgInFields @0x1c25c480 解析器。

样本 TZ_native4.dwg handle 0x399，objVer=12/saveVer=19/ownVer=2 → 走 `<3` 且 `>=2` 的加密分支：
  subVer(u8) → Point3d(+0x150, main bdouble×3) → TDReadDouble 168/170 → HardPointer 188
  → cnt400(ushort text) + cnt×TDReadDouble → flags(u16 text @0x218)
  → [flags&2] cnt + cnt×{u16, Point2d(main raw double×2)}
  → [flags&4] cnt + cnt×{u16, wstring(明文串)}
  → [flags&1] SoftPointer 0x210
  → [IsAngular] double 0x178, 0x180
  → [flags&0x80] cnt + cnt×double
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *


def parse_dim2(objs, mp, h, is_angular=None):
    if is_angular is None:
        last = None
        for a in (False, True):
            try:
                d = parse_dim2(objs, mp, h, a)
            except Exception as e:
                last = e
                continue
            e0 = d['res'].get('end', {})
            if (e0.get('main_bit') == d['text_start'] and
                    e0.get('text_bit') == e0.get('text_end')):
                d['res']['is_angular'] = a
                return d
        if last:
            raise last
        return parse_dim2(objs, mp, h, False)
    d = parse_base(objs, mp, h)
    br, hr, tx, seed = d['br'], d['hr'], d['tx'], d['seed']
    own = d['ownVer']
    r = d['res'] = {'handle': hex(h), 'type': d['hd']['type'], 'ownVer': own,
                    'objVer': d['objVer'], 'saveVer': d['saveVer'],
                    'seed': seed, 'flags': d['flags'],
                    'd0': d['d0'], 'd1': d['d1'], 'objkey': d['objkey_raw'],
                    'wcs': d['wcs'], 'xmap': d['xmap'], 'fields': d['fields']}
    if own >= 3:
        r['unhandled_branch'] = 'own>=3 (raw filer 分支)'
        return d

    def dec(sub):
        return decrypt_t20(tx.read_str()[0], sub, seed)

    if own < 2:
        # 明文(非加密)旧分支：filer +0x1a8 point3d, 0x188 double×2, 0x88 hard pointer
        p150 = tuple(br.bdouble() for _ in range(3))
        r['p150'] = p150
        r['d168'] = br.bdouble(); r['d170'] = br.bdouble()
        r['h188'] = hex(hr.handle(h))
        cnt = bit_short(br)
        r['cnt400'] = cnt
        r['vals400'] = [br.bdouble() for _ in range(cnt)]
        flags = bit_short(br); r['flags218'] = flags
        if flags & 2:
            n = bit_short(br); items = []
            for _ in range(n):
                u = bit_short(br); items.append((u, raw_double(br), raw_double(br)))
            r['list1d0'] = items
        if flags & 4:
            n = bit_short(br); items = []
            for _ in range(n):
                u = bit_short(br); items.append((u, tx.read_str()[0]))
            r['list220'] = items
        if flags & 1:
            r['h210'] = hex(hr.handle(h))
        r['end'] = {'main_bit': br.p, 'text_bit': tx.r.p,
                    'text_end': d['text_start'] + d['text_size'],
                    'handle_bit': hr.p, 'data_end_bit': d['hd']['data_end'] * 8}
        return d

    sub = br.byte(); r['subVer'] = sub
    r['is_angular'] = is_angular

    def td():
        return float(dec(sub) or 0)

    def tu():
        return int(dec(sub) or 0) & 0xffff

    r['p150'] = tuple(br.bdouble() for _ in range(3))
    r['d168'] = td()
    r['d170'] = td()
    r['h188'] = hex(hr.handle(h))
    r['cnt400'] = tu()
    r['vals400'] = [td() for _ in range(r['cnt400'])]
    flags = tu(); r['flags218'] = flags
    if flags & 2:
        n = tu(); r['cnt1d0'] = n
        items = []
        for _ in range(n):
            u = tu()
            x = raw_double(br); y = raw_double(br)
            items.append((u, x, y))
        r['list1d0'] = items
    if flags & 4:
        n = tu(); r['cnt220'] = n
        items = []
        for _ in range(n):
            u = tu(); s = tx.read_str()[0]
            items.append((u, s))
        r['list220'] = items
    if flags & 1:
        r['h210'] = hex(hr.handle(h))
    if is_angular:
        r['d178'] = td(); r['d180'] = td()
    if flags & 0x80:
        n = tu(); r['cnt260'] = n
        r['vals260'] = [td() for _ in range(n)]
    r['end'] = {'main_bit': br.p, 'text_bit': tx.r.p,
                'text_end': d['text_start'] + d['text_size'],
                'handle_bit': hr.p, 'data_end_bit': d['hd']['data_end'] * 8}
    return d


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x399]
    for h in hs:
        d = parse_dim2(objs, mp, h)
        print(json.dumps(d['res'], ensure_ascii=False, indent=1, default=str))
