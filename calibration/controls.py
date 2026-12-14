"""Wire format shared as pure source. No simulator/torch or live/gym imports."""

SCHEMA = "skulgym.motion/2"
NAMES = (
    "idle",
    "left",
    "right",
    "jump",
    "jump_left",
    "jump_right",
    "dash",
    "dash_left",
    "dash_right",
)
UNMAPPED = {k: "combat uncalibrated" for k in range(9, 15)}


def buttons16(a):
    if not 0 <= a < len(NAMES):
        raise ValueError("Only movement actions 0..8 are calibrated")
    return [a % 3, 0, int(a // 3 == 1), int(a // 3 == 2)] + [0] * 12


def mask(a):
    b = buttons16(a)
    return b[0] + 16 * b[2] + 32 * b[3]


def expand(a, repeat):
    mask(a)
    # FramePlayer: only horizontal movement (including jumps) is held.
    return [a] + [a % 3 if a < 6 else 0] * (repeat - 1)


COMMON = ("dx", "dy", "vx", "vy", "facing", "grounded")


def shared_real(states, indices=None):
    """Every raw frame is needed for dt. Downsample by passing endpoint indices.
    A sparse stream must supply elapsed_dt for each gap. Clock resets split rows.
    """
    import numpy as np
    samples=np.arange(len(states)) if indices is None else np.asarray(indices,dtype=int)
    if samples.ndim!=1 or not len(samples) or samples[0]<0 or samples[-1]>=len(states) or (np.diff(samples)<=0).any():
        raise ValueError("invalid time indices")
    p=np.array([[s.get("footX"),s.get("footY")] if s.get("hasCollider") else [None,None] for s in states],float)
    frame=np.array([s.get("frame",i) for i,s in enumerate(states)])
    fresh=np.array([True]+[s.get("reset",False) or s.get("episode")!=prev.get("episode") or s.get("seed")!=prev.get("seed") for s,prev in zip(states[1:],states[:-1],strict=True)])
    gaps=np.diff(frame,prepend=frame[0])
    fresh|=gaps<0
    start=np.maximum.accumulate(np.where(fresh,np.arange(len(states)),0))
    dt=np.array([s.get("elapsed_dt",s.get("dt") if gaps[i]==1 else None) for i,s in enumerate(states)],float)
    bad=~np.isfinite(dt)|(dt<0)|(gaps<=0)|fresh
    time=np.cumsum(np.where(bad,0.,dt))
    span=np.diff(time[samples])
    valid_span=(span>0)&(np.diff(np.cumsum(bad)[samples])==0)
    vel=np.full((len(samples),2),np.nan)
    np.divide(np.diff(p[samples],axis=0),span[:,None],out=vel[1:],where=valid_span[:,None])
    flags=np.array([[states[i].get("facing"),states[i].get("grounded")] for i in samples],dtype=float)
    out=np.column_stack([p[samples]-p[start[samples]],vel,flags])
    valid=np.isfinite(out)
    return np.where(valid,out,0),valid


def shared_sim(state,origin,previous=None,hz=60,*,elapsed_dt=None,reset=None):
    """Mean over the actual window. Call with immutable samples, or use SharedWindow."""
    import torch
    from skulgym import layout as L
    pos=state[:,L.X:L.Y+1]
    def same(row):
        return (state[:,L.KEY]==row[:,L.KEY])&(state[:,L.EP]==row[:,L.EP])
    origin_ok=same(origin)&(state[:,L.T]>=origin[:,L.T])
    if reset is not None:origin_ok=origin_ok & ~reset
    delta=(pos-origin[:,L.X:L.Y+1]).float()*.001
    delta=torch.where(origin_ok[:,None],delta,0.)
    vel=torch.zeros_like(delta)
    ok=torch.zeros_like(origin_ok)
    if previous is not None:
        frames=state[:,L.T]-previous[:,L.T]
        span=frames.float()/hz if elapsed_dt is None else torch.as_tensor(elapsed_dt,dtype=torch.float32,device=state.device).reshape(-1)
        ok=same(previous)&(frames>0)&(span>0)&torch.isfinite(span)
        if reset is not None:ok=ok & ~reset
        vel=(pos-previous[:,L.X:L.Y+1]).float()*.001/torch.where(ok,span,1.)[:,None]
        vel=torch.where(ok[:,None],vel,0.)
    out=torch.cat([delta,vel,state[:,L.FACE:L.GROUND+1].float()],dim=-1)
    valid=torch.ones_like(out,dtype=torch.bool)
    valid[:,2:4]=ok[:,None]
    valid[:,:2]=(origin_ok|(state[:,L.T]==0))[:,None]
    return out,valid


class SharedWindow:
    """Own sample history across buffer reuse. Report terminal and reset windows separately."""
    def __init__(self,env):
        self.env=env
        self.origin=env.state.clone()
        self.previous=env.state.clone()

    def reset(self,ids=None):
        if ids is None:ids=slice(None)
        self.previous[ids]=self.env.state[ids]
        self.origin[ids]=self.env.state[ids]

    def read(self,*,elapsed_dt=None):
        import torch
        from skulgym import layout as L
        state=self.env.state
        reset=(state[:,L.EP]!=self.previous[:,L.EP])|(state[:,L.KEY]!=self.previous[:,L.KEY])|(state[:,L.T]<self.previous[:,L.T])
        self.origin.copy_(torch.where(reset[:,None],state,self.origin))
        out=shared_sim(state,self.origin,self.previous,self.env.config.hz,elapsed_dt=elapsed_dt,reset=reset)
        self.previous.copy_(state)
        return out

    def terminal(self,info,terminated,truncated,*,elapsed_dt=None):
        """Call before read(), using outputs from this step, including shortened windows."""
        import torch
        from skulgym import layout as L
        x=self.previous.clone()
        x[:,L.T]+=info["physics_steps"]
        for k in (L.X,L.Y,L.FACE,L.GROUND):
            x[:,k]=torch.round(info["final_observation"][:,k-L.T]/self.env._scale[k-L.T]).int()
        out,valid=shared_sim(x,self.origin,self.previous,self.env.config.hz,elapsed_dt=elapsed_dt)
        valid&=(terminated|truncated)[:,None]
        return torch.where(valid,out,0.),valid
