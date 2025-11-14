def seconds_to_hhmmss(s: float) -> str:
    import math
    s = int(math.floor(s))
    h = s//3600
    m = (s%3600)//60
    sec = s%60
    if h:
        return f"{h:02d}:{m:02d}:{sec:02d}"
    else:
        return f"{m:02d}:{sec:02d}"