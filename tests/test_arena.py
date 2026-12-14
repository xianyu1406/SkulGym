import pytest
import torch
from conftest import play

from skulgym import layout as L


def test_acceleration_drag_bounds(arena):
    e = arena()
    c = e.config
    play(e, 2)
    assert e.state[0, L.X] == c.spawn_x + c.accel
    play(e, 2, 7)
    assert e.state[0, L.VX] == c.speed
    play(e)
    assert e.state[0, L.VX] == c.speed - c.drag
    play(e, 1, 70)
    assert e.state[0, L.X] == c.player_half
    assert e.state[0, L.VX] == 0
    play(e, 2, 160)
    assert e.state[0, L.X] == c.width - c.player_half


def test_air_jump_gravity_ground(arena):
    e = arena(spawn_x=8500)
    c = e.config
    play(e, 3)
    assert e.state[0, L.VY] == c.jump - c.gravity
    assert e.state[0, L.Y] == c.jump - c.gravity
    play(e, 3)
    assert e.state[0, L.VY] == c.air_jump - c.gravity
    assert not e.action_mask[0, 3:6].any()
    *_, info = play(e, 3)
    assert info["rejected"][0]
    assert e.state[0, L.VY] == c.air_jump - 2 * c.gravity
    play(e, 0, 70)
    assert e.state[0, L.Y] == 0 and e.state[0, L.JUMPS] == 2


def test_one_way_platform_and_ledge(arena):
    e = arena()
    c = e.config
    play(e, 3)
    play(e, 0, 17)
    assert e.state[0, L.Y] > c.ledge1_y and e.state[0, L.GROUND] == 0
    play(e, 0, 20)
    assert e.state[0, L.Y] == c.ledge1_y and e.state[0, L.GROUND] == 1
    play(e, 2, 30)
    assert 0 < e.state[0, L.Y] < c.ledge1_y and e.state[0, L.JUMPS] == 1
    play(e, 0, 30)
    assert e.state[0, L.Y] == 0


def test_platform_overlap_endpoint(arena):
    e = arena(2)
    c = e.config
    e.state[:, L.Y] = c.ledge2_y + 10
    e.state[:, L.X] = c.ledge2_left - c.player_half - torch.arange(2, device=e.device)
    e.state[:, L.VY] = -c.fall_limit
    play(e)
    assert e.state[0, L.Y] == c.ledge2_y and e.state[1, L.Y] < c.ledge2_y


def test_dash_first_last_and_vulnerable(arena):
    e = arena(dash_ticks=5, dash_safe=3, dash_cd=7, pillar_half=5000)
    c = e.config
    e.state[:, L.PHASE] = 2
    e.state[:, L.PATTERN] = 2
    e.state[:, L.TARGET] = c.spawn_x
    e.state[:, L.TIMER] = 20
    for j in range(3):
        play(e, 8 if j == 0 else 0)
        assert e.state[0, L.X] == c.spawn_x + (j + 1) * c.dash_speed
        assert e.state[0, L.SAFE] == 2 - j and e.state[0, L.HP] == c.player_hp
    play(e)
    assert e.state[0, L.HP] == c.player_hp - c.pillar_dmg
    assert e.state[0, L.SAFE] == c.hurt_safe - 1
    play(e)
    assert not e.action_mask[0, 6] and e.state[0, L.DASH] == 0
    play(e, 0, 2)
    assert e.action_mask[0, 6] and e.state[0, L.HP] == c.player_hp - c.pillar_dmg


def test_hurt_iframes_and_projectile_sweep(arena):
    e = arena(hurt_safe=3)
    c = e.config
    for j in range(4):
        e.state[0, L.SHOTS : L.SHOTS + 5] = torch.tensor(
            [c.spawn_x - 1200, 500, 2400, 0, 2], device=e.device
        )
        *_, info = play(e)
        assert info["taken"][0] == (c.shot_dmg if j in (0, 3) else 0)
    assert e.state[0, L.HP] == c.player_hp - 2 * c.shot_dmg


def test_diagonal_nonhit_and_grazing(arena):
    e = arena(2)
    c = e.config
    top = c.player_h + c.shot_half
    e.state[:, L.SHOTS : L.SHOTS + 5] = torch.tensor(
        [[c.spawn_x - 1500, top - 100, 3000, 2000, 2], [c.spawn_x - 1500, top, 3000, 0, 2]],
        device=e.device,
    )
    *_, info = play(e)
    assert info["taken"].tolist() == [0, c.shot_dmg]


def test_attack_phases_reach_and_direction(arena):
    e = arena(4)
    c = e.config
    far = c.atk_reach + c.boss_half
    e.state[:, L.BX] = c.spawn_x + torch.tensor([far, far + 1, -far, far], device=e.device)
    e.state[3, L.Y] = c.boss_h + c.atk_h
    play(e, 11)
    assert e.action_mask.sum(1).tolist() == [1] * 4
    play(e, 0, c.atk_wind - 1)
    assert (e.state[:, L.BHP] == c.boss_hp).all()
    *_, info = play(e)
    assert info["dealt"].tolist() == [c.atk_dmg, 0, 0, 0]
    play(e, 0, c.atk_live + c.atk_end - 2)
    assert not e.action_mask[:, 9:].any()
    play(e)
    assert e.action_mask[:, 9:].all()
    assert e.state[0, L.BHP] == c.boss_hp - c.atk_dmg


def test_skill_cooldown(arena):
    e = arena(boss_spawn_x=6800, skill_wind=0, skill_live=2, skill_end=1, skill_cd=7)
    *_, info = play(e, 14)
    assert info["dealt"][0] == e.config.skill_dmg
    play(e, 0, 2)
    assert not e.action_mask[0, 12] and e.action_mask[0, 9]
    *_, info = play(e, 14)
    assert info["rejected"][0]
    play(e, 0, 3)
    assert e.action_mask[0, 12]


def test_fsm_patterns_and_durations(arena):
    e = arena(
        128,
        boss_spawn_x=5650,
        chase_ticks=1,
        chase_jitter=0,
        volley_wind=2,
        pillar_wind=2,
        swipe_wind=2,
        volley_live=1,
        swipe_live=1,
        pillar_live=1,
    )
    c = e.config
    play(e)
    patterns = e.state[:, L.PATTERN].clone()
    assert set(patterns.tolist()) == {1, 2, 3}
    assert (e.state[:, L.PHASE] == 1).all()
    play(e, 0, 2)
    assert (e.state[:, L.PHASE] == 2).all()
    assert (e.state[:, L.HP] == c.player_hp).all()
    *_, info = play(e)
    assert (e.state[:, L.PHASE] == 3).all()
    assert (info["taken"][patterns == 2] == c.pillar_dmg).all()
    assert (info["taken"][patterns == 3] == c.swipe_dmg).all()
    alive = e.state[:, L.SHOTS + 4 :: L.STRIDE] > 0
    assert (alive.sum(1)[patterns == 1] == c.shot_count).all()
    play(e, 0, c.recover_ticks)
    assert (e.state[:, L.PHASE] == 0).all()


def test_auto_reset_win_loss_timeout_priority(arena):
    e = arena(3, repeat=4, horizon=2, boss_spawn_x=5500, atk_wind=0, boss_hp=5, player_hp=7)
    e.state[1, L.PHASE] = 2
    e.state[1, L.PATTERN] = 2
    e.state[1, L.TARGET] = e.config.spawn_x
    obs, r, t, u, info = e.step(torch.tensor([11, 0, 0], device=e.device))
    assert t.tolist() == [True, True, False] and u.tolist() == [False, False, True]
    assert info["won"].tolist() == [True, False, False]
    assert info["physics_steps"].tolist() == [1, 1, 2]
    assert info["final_observation"][0, L.BHP - L.T] == 0
    assert info["final_observation"][1, L.HP - L.T] == 0
    assert obs[:, L.T - L.T].sum() == 0 and (e.state[:, L.EP] == 1).all()
    assert r.tolist() == pytest.approx([1.02, -1.07, 0])
    assert (info["dealt"] == torch.tensor([5, 0, 0], device=e.device)).all()
    assert (e.state[:, L.HP] == 7).all()


def test_legality_across_all_indices(arena):
    e = arena(15)
    actions = torch.arange(15, device=e.device)
    for _ in range(40):
        before = e.action_mask.gather(1, actions[:, None]).squeeze(1).clone()
        *_, info = e.step(actions)
        assert torch.equal(info["rejected"], ~before)
        assert info["action_mask"][:, 0].all()
        actions = actions.roll(1)
    for a in (-1, 15, 2**40):
        *_, info = play(e, a)
        assert info["rejected"].all()
