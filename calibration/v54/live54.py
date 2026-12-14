"""Select a frozen runner explicitly. No fallthrough to a default controller."""


def assemble(name):
    if name == "A":
        from defense54 import assemble as factory
    else:
        from encounter54 import assemble as factory
    return factory(name)
