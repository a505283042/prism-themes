"""Stable authoring flags, configurable chronological timeline, shared sky assets."""
from copy import deepcopy

LEGACY = ("dawn","morning","afternoon","dusk","night")
AUTHOR = LEGACY + ("sunrise","noon","evening","twilight")
LABELS = ("晨曦","上午","午后","黄昏","深夜","日出","正午","傍晚","暮光")
ALL = (1 << len(AUTHOR)) - 1
NINE = (
    ("dawn",300,"dawn",0xffc8a0,12,0),
    ("sunrise",360,"sunrise",0xffd0a0,8,0),
    ("morning",450,"morning",0,0,0),
    ("noon",660,"noon",0xffeac0,5,0),
    ("afternoon",810,"morning",0xffcc92,12,0),
    ("evening",990,"evening",0xffb078,20,0),
    ("dusk",1050,"dusk",0xd9a2a0,24,0),
    ("twilight",1110,"twilight",0x6678af,18,1),
    ("night",1170,"night",0,0,1),
)
FIVE = tuple((n,t,n,0,0,int(n=="night")) for n,t in zip(LEGACY,(300,480,720,1020,1200)))

def old_mask(mask):
    # Inherit the previous five-state meaning when opening v0.5 settings.
    return mask | sum(1<<AUTHOR.index(new) for new,old in
        (("sunrise","dawn"),("noon","morning"),("evening","dusk"),("twilight","night"))
        if mask & (1<<AUTHOR.index(old)))

def author_bit(name):
    return 1 << AUTHOR.index(name)

def default_axis(skies):
    return [list(row) for row in (NINE if set(skies)-set(LEGACY) else FIVE)]

def validate_axis(rows):
    if not isinstance(rows,(list,tuple)) or not 1<=len(rows)<=len(AUTHOR):
        raise ValueError("时间轴需要 1–9 个启用时段")
    prev=-1; ids=set(); out=[]
    for row in rows:
        if not isinstance(row,(list,tuple)) or len(row)!=6:
            raise ValueError("时间轴行: [时段,开始分钟,背景,RGB,强度,夜间]")
        n,t,sky,rgb,amount,night=row
        if (n not in AUTHOR or n in ids or sky not in AUTHOR or
            any(type(i)!=int for i in (t,rgb,amount,night)) or
            not prev<t<1440 or not 0<=rgb<=0xffffff or
            not 0<=amount<=255 or night not in (0,1)):
            raise ValueError(f"时间轴无效或开始时间未严格递增: {row}")
        ids.add(n);prev=t;out.append(list(row))
    return out

def at_minute(rows,minute):
    return next((r for r in reversed(rows) if r[1]<=minute), rows[-1])

def runtime_mask(mask,rows):
    return sum(1<<i for i,r in enumerate(rows) if mask & author_bit(r[0]))

def choose_axis(layers,rows=None):
    skies={l.options["kind"][4:] for l in layers if l.options["kind"].startswith("sky.") and l.options["kind"][4:] in AUTHOR}
    return validate_axis(rows if rows is not None else default_axis(skies))
