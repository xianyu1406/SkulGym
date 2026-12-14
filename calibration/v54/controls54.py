"""Post-freeze correction; legacy data must keep its submitted wire values."""
from common54 import expand54 as frozen_expand,wire54
def expand54(code,n=4):
    if code in (96,97):
        if not 1<=n<=4:raise ValueError(n)
        # Input 97 encodes vertical-down. Code 8 is a rightward dash.
        return [code]+[97]*(n-1)
    return frozen_expand(code,n)
