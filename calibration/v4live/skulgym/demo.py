"""A deliberately small scripted opponent for exercising the bridge in real play."""

from .spaces import Action, State, buttons


def chase(s: State, step: int) -> Action:
    if s["blocked"] or s["dialogue"]:
        return buttons("submit") if step % 4 == 0 else buttons()
    move = []
    if s["enemyNames"]:
        dx, dy = s["enemies"][:2]
        if abs(dx) > 0.45 or s["facing"] * dx < 0:
            move.append("left" if dx < 0 else "right")
        if dy > 1.1 and step % 6 == 1:
            move.append("jump")
        elif dy < -1.8 and step % 12 == 1:
            move.extend(("down", "jump"))
        if step % 2 == 0:
            move.append("attack")
        if s["skill1Ready"] and step % 9 == 3:
            move.append("skill1")
        if s["skill2Ready"] and step % 12 == 5 and abs(dx) > 4:
            move.append("skill2")
        if s["dashReady"] and step % 18 == 7 and abs(dx) > 4:
            move.append("dash")
    else:
        move.append("right")
        if step % 12 == 0:
            move.append("jump")
        if step % 4 == 1:
            move.append("interact")
    return buttons(*move)
