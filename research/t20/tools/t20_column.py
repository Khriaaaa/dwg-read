"""TDbColumn (TCH_COLUMN, class 524) dwgInFields @0x1c0d3e60 的解析器（class ver=9 分支）。

样本：TZ_native4.dwg handle 0x33b。
- ownVer=9 → 读 subVer(=19)，Point3d 走 main 流；Poly2D = flag(u8)+n(bit_short)+n×[x raw double, y raw double, bulge bdouble]
  （+0x198 readPoint2d 是 2 个 raw 小端 double，不是 BD；+0x188 readDouble 是 BD）。
- 文本数值 TDRead*(ver=19, key=seed=95)。
- 指针列表计数不可信，跳过循环；main 结束恰 = text_start，text 结束恰 = text 流尾。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *


def parse_column(objs, mp, h):
    d = parse_base(objs, mp, h)
    br, hr, tx, seed = d['br'], d['hr'], d['tx'], d['seed']
    own = d['ownVer']
    r = d['res'] = {'handle': hex(h), 'type': d['hd']['type'], 'ownVer': own,
                    'objVer': d['objVer'], 'saveVer': d['saveVer'],
                    'seed': seed, 'flags': d['flags'],
                    'd0': d['d0'], 'd1': d['d1'], 'objkey': d['objkey_raw'],
                    'wcs': d['wcs'], 'xmap': d['xmap'], 'fields': d['fields']}
    if own < 7:
        r['unhandled_branch'] = True
        return d

    sub = br.byte(); r['subVer'] = sub
    def dec(): return decrypt_t20(tx.read_str()[0], sub, seed)
    def td(): return float(dec())

    r['p1d8'] = tuple(br.bdouble() for _ in range(3))
    flag = br.byte(); n = bit_short(br)
    verts = []
    for _ in range(n):
        x = raw_double(br); y = raw_double(br); b = br.bdouble()
        verts.append((x, y, b))
    r['poly2d'] = {'flag': flag, 'count': n, 'verts': verts}

    r['d1f0'] = td()
    r['u1f8'] = int(dec()) & 0xff
    r['cnt290_raw'] = dec()
    r['cnt290'] = int(r['cnt290_raw']) & 0xff    # 本类不调整计数（-5/-3 只属于 TEntityBase）
    r['list290'] = [hex(hr.handle(h)) for _ in range(r['cnt290'])]
    r['u1fc'] = int(dec()) & 0xff
    r['u2e0'] = int(dec()) & 0xffff
    r['h2e8'] = hex(hr.handle(h))
    label = (r['u2e0'] >> 3) & 1
    r['label_enabled'] = label
    if label:
        r['s2f0'] = tx.read_str()[0]
        r['p2f8'] = (raw_double(br), raw_double(br))
        r['h310'] = hex(hr.handle(h)); r['h318'] = hex(hr.handle(h))
        r['d320'] = td()
    r['cnt158_raw'] = dec(); r['cnt158'] = int(r['cnt158_raw']) & 0xff
    r['list158'] = [hex(hr.handle(h)) for _ in range(r['cnt158'])]
    r['d2d0'] = td()
    r['h2d8'] = hex(hr.handle(h))
    if own > 7:
        r['d328'] = td()
        r['s330'] = tx.read_str()[0]
        r['s338'] = tx.read_str()[0]
    if own > 8:
        r['d3c8'] = td()
    r['end'] = {'main_bit': br.p, 'text_bit': tx.r.p,
                'text_end': d['text_start'] + d['text_size'],
                'handle_bit': hr.p, 'data_end_bit': d['hd']['data_end'] * 8}
    return d


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x33b]
    for h in hs:
        d = parse_column(objs, mp, h)
        print(json.dumps(d['res'], ensure_ascii=False, indent=1, default=str))
