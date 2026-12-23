"""Prism d.7 path contract, shared by preview, editor and packer."""
from __future__ import annotations

MAX_KEYS = 8
MAX_EXTENT = 128
MIN_COORD, MAX_COORD = -460, 920
MAX_MS = 600000
DEFAULT_ANCHOR = [500, 500]


def scaled_extent(size, scale):
    return max(1, (size * scale + 500) // 1000)


def rounded_offset(size, anchor):
    return (size * anchor + 500) // 1000


def validate_track(track, anchor, width=None, height=None):
    """Strict d.7 schema. Geometry is checked after PSD/clip import."""
    if not isinstance(anchor, list) or len(anchor) != 2 or any(
            type(n) is not int or not 0 <= n <= 1000 for n in anchor):
        raise ValueError("锚点必须是两个 0–1000 的整数。")
    if not isinstance(track, list) or not 2 <= len(track) <= MAX_KEYS:
        raise ValueError("路径需要 2–8 个关键帧。")
    if (width is None) != (height is None):
        raise ValueError("缺少精灵尺寸。")
    if width is not None and not (1 <= width <= MAX_EXTENT and 1 <= height <= MAX_EXTENT):
        raise ValueError("d.7 路径精灵的原始尺寸必须 ≤128×128；请先缩小素材。")
    previous = -1
    for i, key in enumerate(track):
        if not isinstance(key, list) or len(key) != 5 or any(type(n) is not int for n in key):
            raise ValueError(f"关键帧 {i+1} 需要 5 个整数：时间、X、Y、比例、透明度。")
        ms, x, y, scale, opacity = key
        if not (previous < ms <= MAX_MS) or (i == 0 and ms != 0):
            raise ValueError("首帧时间须为 0，后续时间严格递增，最长 600000 ms。")
        if not MIN_COORD <= x <= MAX_COORD or not MIN_COORD <= y <= MAX_COORD:
            raise ValueError("X/Y 锚点坐标须在 -460..920 内。")
        if not 100 <= scale <= 2000 or not 0 <= opacity <= 255:
            raise ValueError("缩放须为 10–200%，透明度须为 0–255。")
        if width is not None and max(scaled_extent(width, scale), scaled_extent(height, scale)) > MAX_EXTENT:
            raise ValueError(f"关键帧 {i+1} 放大后超过 128×128；降低缩放比例。")
        previous = ms
    if track[-1][0] < 200:
        raise ValueError("路径总时长至少 200 ms。")


def trunc_div(n, d):
    # C99+ signed division truncates toward zero, not Python's floor.
    return n // d if n >= 0 else -((-n) // d)


def sample_key(track, elapsed_ms, loop=True):
    """Return [time, anchor_x, anchor_y, scale, opacity] using C integer interpolation.
    Non-looping endpoint inspection is for the editor only.
    """
    end = track[-1][0]
    t = max(0, int(elapsed_ms))
    t = t % end if loop else min(t, end)
    if t == end:
        return track[-1][:]
    i = 1
    while i < len(track)-1 and t >= track[i][0]:
        i += 1
    a, b = track[i-1], track[i]
    return [t] + [v + trunc_div((w-v)*(t-a[0]), b[0]-a[0])
                  for v, w in zip(a[1:], b[1:])]


def pose_at(track, anchor, width, height, elapsed_ms, loop=True):
    """Return screen x,y,width,height,opacity; x/y may be negative."""
    _, x, y, scale, opacity = sample_key(track, elapsed_ms, loop)
    w, h = scaled_extent(width, scale), scaled_extent(height, scale)
    return x-rounded_offset(w, anchor[0]), y-rounded_offset(h, anchor[1]), w, h, opacity


def default_track(bbox, anchor=None):
    anchor = DEFAULT_ANCHOR if anchor is None else anchor
    x,y,r,b = bbox
    w,h = r-x,b-y
    ax,ay = x+rounded_offset(w,anchor[0]),y+rounded_offset(h,anchor[1])
    target = ax+48 if ax+48<=460 else ax-48
    track = [[0,ax,ay,1000,255],[1000,target,ay,1000,255],[2000,ax,ay,1000,255]]
    validate_track(track,list(anchor),w,h)
    return track


def insert_key(track, time_ms):
    """Insert a point sampled from the curve (integer rounding can differ by a pixel)."""
    if len(track) >= MAX_KEYS:
        raise ValueError("最多 8 个关键帧。")
    if not 0 < time_ms < track[-1][0] or any(k[0] == time_ms for k in track):
        raise ValueError("请选择两个关键帧之间的毫秒位置。")
    new = sample_key(track, time_ms, loop=False)
    i = next(i for i,k in enumerate(track) if k[0]>time_ms)
    result = [k[:] for k in track]
    result.insert(i,new)
    return result,i


def crossing_track(bbox, anchor, duration=4000):
    """From offscreen left to right, farther/smaller at both ends."""
    x,y,r,b=bbox
    w,h=r-x,b-y
    ay=y+rounded_offset(h,anchor[1])
    near=min(1600,128000//max(w,h))
    track=[[0,-w,ay,500,255],[duration//2,230,max(0,ay-50),near,255],
           [duration,460+w,ay,500,255]]
    validate_track(track,list(anchor),w,h)
    return track
