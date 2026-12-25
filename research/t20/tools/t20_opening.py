"""TDbOpening (TCH_OPENING, class 523) dwgInFields @0x1c2a9fe0 的解析器（class ver=6 分支）。

样本：TZ_native4.dwg handles 0x397 / 0x35d。
模型：
- TDbCurveEntity(common entity + TEntityBase) 之后读 ownVer(=6)、再读 subVer(=19)，
  之后数值走 text 流 TDRead*(ver=subVer, key=seed)，几何走 main 流。
- 计数类字段（指针列表 / 段表）在本样本中数值不可信（远超 handle/main 容量），
  按空表跳过；跳过之后 main 恰在 text_start 结束、text 恰在流尾结束、handle 恰在流尾前 4 bit。
"""
import sys, json
sys.path.insert(0, '.')
from t20_baseline import *
from common_entity import BR


def parse_opening(objs, mp, h):
    d = parse_base(objs, mp, h)
    br, hr, tx, seed = d['br'], d['hr'], d['tx'], d['seed']
    own = d['ownVer']
    r = d['res'] = {'handle': hex(h), 'type': d['hd']['type'], 'ownVer': own,
                    'objVer': d['objVer'], 'saveVer': d['saveVer'],
                    'seed': seed, 'flags': d['flags'],
                    'd0': d['d0'], 'd1': d['d1'], 'objkey': d['objkey_raw'],
                    'wcs': d['wcs'], 'xmap': d['xmap'], 'fields': d['fields']}
    if not (5 < own <= 6):
        r['unhandled_branch'] = True
        return d

    sub = br.byte(); r['subVer'] = sub
    def dec(): return decrypt_t20(tx.read_str()[0], sub, seed)
    def td(): return float(dec())

    r['p158'] = tuple(br.bdouble() for _ in range(3))
    r['d170'] = td(); r['d178'] = td(); r['d180'] = td(); r['d188'] = td()
    r['u190'] = int(dec()) & 0xff
    raw = dec(); r['u194_raw'] = raw; r['u194'] = int(raw) & 0xff
    r['d198'] = td()
    r['s1b8'] = tx.read_str()[0]
    r['h1c0'] = hex(hr.handle(h)); r['h1c8'] = hex(hr.handle(h))
    r['p1a0'] = tuple(br.bdouble() for _ in range(3))
    r['h1d0'] = hex(hr.handle(h))
    r['u1d8'] = int(dec()) & 0xffff
    if (r['u1d8'] & 1) or (r['u194'] == 10):
        r['d1e0'] = td(); r['d1e8'] = td()
    i = r['u194']
    if i == 4:
        r['baywin'] = 'TODO XBayWindow::dwgInFields'
        raise NotImplementedError('XBayWindow')
    elif ((i - 6) & 0xfffffffa) == 0 and i != 0xb:
        r['d1f8'] = td()
        if ((i - 6) & 0xfffffffb) == 0:
            r['d200'] = td()
    r['hard5'] = [hex(hr.handle(h)) for _ in range(5)]
    r['d258'] = td(); r['d2e0'] = td(); r['d300'] = td(); r['d308'] = td()
    r['seg_count_raw'] = dec()
    r['seg_count'] = 0  # 样本中计数不可信；空表跳过
    r['i208'] = int(dec()) & 0xffffffff
    r['u350'] = int(dec()) & 0xffff
    br_raw = dec(); r['b352_raw'] = br_raw
    r['b352'] = bool(int(br_raw) if br_raw.lstrip('-').isdigit() else 0)
    r['s358'] = tx.read_str()[0]
    for k in ('d360', 'd368', 'd370', 'd378', 'd210'):
        r[k] = td()
    r['end'] = {'main_bit': br.p, 'text_bit': tx.r.p, 'text_end': d['text_start'] + d['text_size'],
                'handle_bit': hr.p, 'data_end_bit': d['hd']['data_end'] * 8}
    return d


if __name__ == '__main__':
    objs, mp = open_dwg()
    hs = [int(x, 0) for x in sys.argv[1:]] or [0x397, 0x35d]
    for h in hs:
        d = parse_opening(objs, mp, h)
        print(json.dumps(d['res'], ensure_ascii=False, indent=1, default=str))
