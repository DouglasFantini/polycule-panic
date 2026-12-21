"""The World owns everything inside a level and runs one frame of it.

Order of one frame (World.update):
  1. Heroes, enemies and effects decide what they want (set velocities,
     attack, use a superpower).
  2. pymunk moves everything and resolves collisions with the ground.
  3. We check attacks against enemies, and enemies, enemy shots and
     thorns against the hero.
  4. Dead things are removed; a fallen or defeated hero respawns at the
     last checkpoint (it costs one of the team's shared lives). Then the
     boss fight and the win are checked.

Co-op: `heroes` has one Hero per player, in player order. Lives are shared.
A hero who goes down with no lives left is out; when everyone is out it is
game over. The camera frames the whole team, and nobody may walk off the
screen, so the team moves together.

Keeping this order in one place makes bugs much easier to reason about.

Hit-stop: when a hit lands, World.hitstop() freezes steps 1-4 for a few
frames (the camera keeps shaking). Buttons pressed during the freeze are
saved and replayed on the first frame after it, so no jump gets lost.
"""

from __future__ import annotations

import pygame

from polycule_panic import art, audio, physics, settings
from polycule_panic.camera import Camera
from polycule_panic.campaign import Theme
from polycule_panic.entities.attacks import Hitbox, Projectile
from polycule_panic.entities.boss import Boss, Jealousy
from polycule_panic.entities.communication import Miscommunication
from polycule_panic.entities.enemy import Alarm, Enemy, Gossip, Imp
from polycule_panic.entities.scheduling import Scheduling
from polycule_panic.entities.hero import Hero
from polycule_panic.entities.judgment import OutsideJudgment
from polycule_panic.entities.particles import pop
from polycule_panic.entities.superpowers import Effect
from polycule_panic.heroes import HeroDef
from polycule_panic.input import ActionState
from polycule_panic.level import LevelData

VICTORY_DELAY = 2.5   # seconds between the boss falling and the win screen
LEFT_BEHIND_TIME = 1.5  # seconds a co-op hero may be off screen before catching up

# Which boss each boss letter in a level file stands for (see level.py).
BOSSES: dict[str, type[Boss]] = {
    "B": Jealousy,
    "S": Scheduling,
    "M": Miscommunication,
    "J": OutsideJudgment,
}


class World:
    def __init__(self, level: LevelData, hero_defs: HeroDef | list[HeroDef], theme: Theme | None = None):
        self.level = level
        self.theme = theme or Theme()
        self.space = physics.create_space()
        for r in level.solids:
            physics.add_static_box(self.space, r.x, r.y, r.width, r.height)

        if isinstance(hero_defs, HeroDef):
            hero_defs = [hero_defs]
        self.heroes: list[Hero] = [
            Hero(self.space, d, self._spawn_spot(level.hero_spawn, i, d)) for i, d in enumerate(hero_defs)
        ]
        self.out: set[int] = set()       # players with no lives left
        self.lives = settings.LIVES_PER_PLAYER * len(self.heroes)
        self._left_behind = [0.0] * len(self.heroes)
        self.mixed_up = [0.0] * len(self.heroes)  # seconds left with left/right swapped
        self._acting_hero: Hero | None = None  # who is attacking right now
        self.enemies: list[Enemy] = [Imp(self.space, pos) for pos in level.imp_spawns]
        self.enemies += [Gossip(self.space, pos) for pos in level.gossip_spawns]
        self.enemies += [Alarm(self.space, pos) for pos in level.alarm_spawns]
        self.boss: Boss | None = None
        if level.boss_spawn is not None:
            self.boss = BOSSES[level.boss_letter](self.space, level.boss_spawn)
            # More heroes hit harder, so the boss gets tougher in co-op.
            scale = 1 + settings.BOSS_HP_PER_EXTRA_HERO * (len(self.heroes) - 1)
            self.boss.MAX_HP = round(type(self.boss).MAX_HP * scale)
            self.boss.hp = self.boss.MAX_HP
            self.enemies.append(self.boss)

        self.hitboxes: list[Hitbox] = []
        self.projectiles: list[Projectile] = []
        self.enemy_projectiles: list[Projectile] = []
        self.effects: list[Effect] = []

        self.respawn_point = level.hero_spawn
        self.reached_checkpoints: set[int] = set()
        self.gate = _union(level.gates)
        self.gate_closed = False
        self.boss_defeated = False
        self.victory_timer = 0.0
        self.falls = 0          # how many times a hero went down
        self.time = 0.0         # seconds played, for the win screen

        self.hitstop_timer = 0.0
        self._frozen_pressed: dict[int, set[str]] = {}   # per player
        self._frozen_released: dict[int, set[str]] = {}

        self.camera = Camera(level.width, level.height)
        self.camera.follow(self._team_centre(), 0, snap=True)
        self.show_debug = False

    # --- The heroes ------------------------------------------------------------
    @property
    def hero(self) -> Hero:
        """Player 1's hero. Handy in solo play and in tests."""
        return self.heroes[0]

    @property
    def active_heroes(self) -> list[Hero]:
        return [h for i, h in enumerate(self.heroes) if i not in self.out]

    def nearest_hero(self, position) -> Hero:
        """Enemies chase whoever is closest."""
        target = pygame.Vector2(position)
        heroes = self.active_heroes or self.heroes
        return min(heroes, key=lambda h: h.position.distance_squared_to(target))

    def _spawn_spot(self, spawn: tuple[float, float], player: int, hero_def: HeroDef) -> tuple[float, float]:
        """Line the team up to the right of the spawn, so nobody hides behind
        anybody. (Heroes don't collide with each other, so a shared spot
        would also work; it's just hard to see who is who.)"""
        x, y = spawn[0] + player * 36, spawn[1]
        box = pygame.Rect(0, 0, hero_def.size[0], settings.TILE_SIZE - 4)  # only check sideways
        box.center = (round(x), round(y))
        return (x, y) if box.collidelist(self.level.solids) == -1 else spawn

    def _team_centre(self) -> pygame.Vector2:
        heroes = self.active_heroes or self.heroes
        return sum((h.position for h in heroes), pygame.Vector2()) / len(heroes)

    # --- Called by weapons, enemies and superpowers ----------------------------
    def add_hitbox(self, hitbox: Hitbox) -> None:
        hitbox.owner = self._acting_hero
        self.hitboxes.append(hitbox)

    def add_projectile(self, projectile: Projectile) -> None:
        projectile.owner = self._acting_hero
        self.projectiles.append(projectile)

    def add_enemy_projectile(self, projectile: Projectile) -> None:
        self.enemy_projectiles.append(projectile)

    def add_effect(self, effect: Effect) -> None:
        self.effects.append(effect)

    def spawn_enemy(self, enemy: Enemy) -> None:
        self.enemies.append(enemy)

    def hurt_enemy(self, enemy: Enemy, damage: int, knockback=(0, 0)) -> None:
        """Hurt an enemy from outside an attack (a Reply heart, say).

        It still flashes, shakes and freezes like any hit, but doesn't
        fill anyone's superpower meter.
        """
        self._hurt_enemy(enemy, damage, knockback, charges_special=False)

    def mix_up(self, hero: Hero, seconds: float) -> None:
        """Swap this hero's left and right for a while (Miscommunication's static)."""
        if hero in self.heroes:
            i = self.heroes.index(hero)
            if self.mixed_up[i] <= 0:
                audio.play("comm_mixed_up")
            self.mixed_up[i] = max(self.mixed_up[i], seconds)

    def hitstop(self, seconds: float) -> None:
        """Freeze the action for a moment. Overlapping freezes don't add up."""
        self.hitstop_timer = max(self.hitstop_timer, min(seconds, settings.HITSTOP_MAX))

    def solid_rects(self) -> list[pygame.Rect]:
        """Every rectangle the hero can't pass through right now."""
        if self.gate_closed and self.gate:
            return self.level.solids + [self.gate]
        return self.level.solids

    def arena_bounds(self) -> tuple[float, float]:
        """Left and right edge of the boss arena, in world pixels."""
        left = self.gate.right if self.gate else 0
        return left, self.level.width - settings.TILE_SIZE

    # --- Game state ------------------------------------------------------------
    @property
    def cleared(self) -> bool:
        """A level with a boss is won by beating the boss; others by clearing it."""
        if self.boss is not None:
            return self.boss_defeated
        return not self.enemies

    @property
    def boss_fight(self) -> bool:
        return self.gate_closed and not self.boss_defeated

    @property
    def won(self) -> bool:
        """True once the win screen should show (a moment after the boss falls)."""
        return self.cleared and self.victory_timer >= VICTORY_DELAY

    @property
    def game_over(self) -> bool:
        """Everyone is out of lives."""
        return len(self.out) == len(self.heroes)

    def swap_hero(self, hero_def: HeroDef, player: int = 0) -> None:
        """Replace a player's hero with another one at the same spot.

        Health and the superpower meter carry over, so swapping is not a
        free heal.
        """
        old = self.heroes[player]
        old.remove_from(self.space)
        new = Hero(self.space, hero_def, tuple(old.body.position))
        new.facing = old.facing
        new.body.velocity = old.body.velocity
        new.hp = min(old.hp, hero_def.max_hp)
        new.special_meter = old.special_meter
        self.heroes[player] = new

    def respawn_hero(self, player: int = 0) -> None:
        """Back to the last checkpoint with full health (the meter is kept).

        Costs one shared life. With none left, this player is out.
        """
        self.falls += 1
        audio.play("hero_down")
        old = self.heroes[player]
        if self.lives <= 0:
            self.out.add(player)
            old.remove_from(self.space)
            return
        self.lives -= 1
        old.remove_from(self.space)
        new = Hero(self.space, old.hero_def, self.respawn_point)
        new.special_meter = old.special_meter
        new.invulnerable_timer = settings.HURT_INVULNERABILITY
        self.heroes[player] = new
        self.mixed_up[player] = 0.0
        if len(self.heroes) == 1:
            self.camera.follow(new.position, 0, snap=True)

    # --- One frame -----------------------------------------------------------
    def update(self, dt: float, actions: ActionState | list[ActionState]) -> None:
        """Advance one frame. `actions` has one ActionState per player."""
        if isinstance(actions, ActionState):
            actions = [actions]
        if self.game_over:
            return
        if self.hitstop_timer > 0:
            self.hitstop_timer -= dt
            # Remember presses per player, to replay after the freeze.
            for i, a in enumerate(actions):
                self._frozen_pressed.setdefault(i, set()).update(a.pressed)
                self._frozen_released.setdefault(i, set()).update(a.released)
            self.camera.update_shake(dt)
            return
        if self._frozen_pressed or self._frozen_released:
            actions = [
                ActionState(
                    held=a.held,
                    pressed=a.pressed | self._frozen_pressed.get(i, set()),
                    released=a.released | self._frozen_released.get(i, set()),
                )
                for i, a in enumerate(actions)
            ]
            self._frozen_pressed, self._frozen_released = {}, {}

        self.time += 0 if self.cleared else dt

        # 1. Decide
        for i, hero in enumerate(self.heroes):
            if i in self.out:
                continue
            self._acting_hero = hero  # attacks made now belong to this hero
            action = actions[i] if i < len(actions) else ActionState()
            if self.mixed_up[i] > 0:
                self.mixed_up[i] -= dt
                action = _swap_left_right(action)
            hero.update(dt, action, self)
        self._acting_hero = None
        self._keep_team_on_screen(dt)
        for enemy in list(self.enemies):  # a copy: the boss can add imps
            enemy.update(dt, self)
        for effect in self.effects:
            effect.update(dt, self)

        # 2. Physics, in fixed-size steps (see settings.PHYSICS_DT)
        for _ in range(settings.PHYSICS_SUBSTEPS):
            self.space.step(settings.PHYSICS_DT)

        # 3. Attacks and damage
        self._update_hitboxes(dt)
        self._update_projectiles(dt)
        self._update_enemy_projectiles(dt)
        self._check_enemy_contact()
        self._check_thorns()
        self._check_checkpoints()

        # 4. Clean up, then the boss fight
        for enemy in [e for e in self.enemies if e.is_dead]:
            enemy.remove_from(self.space)
            self.enemies.remove(enemy)
        self.effects = [e for e in self.effects if e.alive]
        for i, hero in enumerate(self.heroes):
            if i not in self.out and (hero.is_dead or hero.rect.top > self.level.height):
                self.respawn_hero(i)
        if self.game_over:
            return
        self._update_boss_fight(dt)

        self.camera.follow(self._team_centre(), dt)

    def _keep_team_on_screen(self, dt: float) -> None:
        """Co-op: nobody walks off the edge of the screen, and anyone stuck
        off screen for a moment jumps back to a teammate."""
        heroes = self.active_heroes
        if len(heroes) < 2:
            return
        left = self.camera.offset.x + 8
        right = left + settings.SCREEN_WIDTH - 16
        view = pygame.Rect(round(self.camera.offset.x), round(self.camera.offset.y),
                           settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT)
        for i, hero in enumerate(self.heroes):
            if i in self.out:
                continue
            vx, vy = hero.body.velocity
            r = hero.rect
            if (r.left <= left and vx < 0) or (r.right >= right and vx > 0):
                hero.body.velocity = (0, vy)
            if view.colliderect(r):
                self._left_behind[i] = 0.0
                continue
            self._left_behind[i] += dt
            if self._left_behind[i] >= LEFT_BEHIND_TIME:
                self._left_behind[i] = 0.0
                buddy = max((h for h in heroes if h is not hero), key=lambda h: h.position.x)
                hero.teleport(tuple(buddy.position))
                hero.invulnerable_timer = settings.HURT_INVULNERABILITY

    def _hurt_enemy(self, enemy: Enemy, damage: int, knockback, charges_special: bool, owner=None) -> None:
        if not enemy.targetable:
            return
        enemy.take_hit(damage, knockback)
        audio.play("enemy_hit")
        if charges_special:
            (owner or self.hero).gain_special(damage)
        if enemy.is_dead:
            if enemy is not self.boss:  # the boss has its own sound, below
                audio.play("enemy_defeat")
            self.hitstop(settings.HITSTOP_KILL)
            self.camera.shake(5)
            self.add_effect(pop(enemy.rect.center, enemy.COLOR))
        else:
            self.hitstop(settings.HITSTOP_PER_DAMAGE * damage)
            self.camera.shake(1.5 * damage)
        kx = knockback[0]
        if kx:
            self.camera.kick(2 if kx > 0 else -2, 0)  # the view leans with the blow

    def _hurt_hero(self, hero: Hero, damage: int, from_x: float) -> bool:
        """Every way a hero gets hurt goes through here, for the same feel."""
        if not hero.take_hit(damage, from_x):
            return False
        self.hitstop(settings.HITSTOP_HERO_HURT)
        self.camera.shake(5 + 2 * damage)
        self.camera.kick(6 if hero.body.position.x >= from_x else -6, -3)
        return True

    def _update_hitboxes(self, dt: float) -> None:
        for hitbox in self.hitboxes:
            for enemy in self.enemies:
                if id(enemy) not in hitbox.already_hit and hitbox.rect.colliderect(enemy.rect):
                    hitbox.already_hit.add(id(enemy))
                    self._hurt_enemy(enemy, hitbox.damage, hitbox.knockback, hitbox.charges_special, hitbox.owner)
            hitbox.update(dt)
        self.hitboxes = [h for h in self.hitboxes if h.alive]

    def _update_projectiles(self, dt: float) -> None:
        for p in self.projectiles:
            p.update(dt, self.enemies)
            if not p.through_walls and self._hits_scenery(p.rect):
                p.dead = True
                continue
            for enemy in self.enemies:
                if not enemy.targetable or id(enemy) in p.already_hit or not p.rect.colliderect(enemy.rect):
                    continue
                p.already_hit.add(id(enemy))
                push = p.vel.normalize() * p.knockback if p.vel.length() else pygame.Vector2()
                self._hurt_enemy(enemy, p.damage, (push.x, -150), p.charges_special, p.owner)
                if not p.pierce:
                    p.dead = True
                    break
        self.projectiles = [p for p in self.projectiles if p.alive]

    def _update_enemy_projectiles(self, dt: float) -> None:
        heroes = self.active_heroes
        for p in self.enemy_projectiles:
            p.update(dt, [])
            if self._hits_scenery(p.rect):
                p.dead = True
                continue
            for hero in heroes:
                if p.rect.colliderect(hero.rect):
                    p.dead = True
                    if self._hurt_hero(hero, p.damage, p.pos.x) and p.mix_up:
                        self.mix_up(hero, p.mix_up)
                    break
        self.enemy_projectiles = [p for p in self.enemy_projectiles if p.alive]

    def _hits_scenery(self, rect: pygame.Rect) -> bool:
        if self.gate_closed and rect.colliderect(self.gate):
            return True
        return rect.collidelist(self.level.solids) != -1

    def _check_enemy_contact(self) -> None:
        for hero in self.active_heroes:
            hero_rect = hero.rect
            for enemy in self.enemies:
                if not enemy.harmless and enemy.rect.colliderect(hero_rect):
                    self._hurt_hero(hero, enemy.CONTACT_DAMAGE, enemy.body.position.x)
                    break

    def _check_thorns(self) -> None:
        for hero in self.active_heroes:
            hero_rect = hero.rect
            for thorn in self.level.thorns:
                if thorn.colliderect(hero_rect):
                    if self._hurt_hero(hero, 1, thorn.centerx):
                        vx, _ = hero.body.velocity
                        hero.body.velocity = (vx, -650)  # bounce up out of the thorns
                    break

    def _check_checkpoints(self) -> None:
        for hero in self.active_heroes:
            hero_rect = hero.rect
            for i, flag in enumerate(self.level.checkpoints):
                if i not in self.reached_checkpoints and flag.colliderect(hero_rect):
                    self.reached_checkpoints.add(i)
                    audio.play("checkpoint")
                    self.respawn_point = (flag.centerx, flag.bottom - hero.hero_def.size[1] / 2 - 2)

    def _update_boss_fight(self, dt: float) -> None:
        if self.boss is None:
            return
        # Walk far enough into the arena and the gate slams shut behind you.
        # In co-op, anyone still outside is pulled in with the leader.
        leader = max(self.active_heroes, key=lambda h: h.position.x)
        if not self.gate_closed and self.gate and leader.rect.left > self.gate.right + 2 * settings.TILE_SIZE:
            self.gate_closed = True
            for hero in self.active_heroes:
                if hero.rect.left <= self.gate.right:
                    hero.teleport(tuple(leader.position))
            physics.add_static_box(self.space, self.gate.x, self.gate.y, self.gate.width, self.gate.height)
            self.camera.lock(self.gate.left, self.level.width)
            self.camera.shake(8)
            audio.play("gate_slam")
            audio.play_music(self.boss.MUSIC)
            self.boss.wake_up()
        if self.boss_fight and self.boss.is_dead:
            self.boss_defeated = True
            audio.play("boss_defeat")
            audio.stop_music(fade_ms=1500)
            self.hitstop(settings.HITSTOP_MAX)  # the big moment: hold it
            self.camera.shake(settings.MAX_SHAKE)
            # The imps it called calm down and leave with it.
            for enemy in list(self.enemies):
                enemy.remove_from(self.space)
            self.enemies.clear()
            self.enemy_projectiles.clear()
        if self.boss_defeated:
            self.victory_timer += dt

    # --- Drawing -------------------------------------------------------------
    def draw(self, surface: pygame.Surface) -> None:
        theme = self.theme
        surface.fill(theme.background)
        cam = self.camera
        for solid in self.level.solids:
            screen_rect = cam.apply(solid)
            pygame.draw.rect(surface, theme.tile, screen_rect)
            pygame.draw.line(surface, theme.tile_edge, screen_rect.topleft, screen_rect.topright, 3)
        for thorn in self.level.thorns:
            _draw_thorns(surface, cam.apply(thorn), theme.hazard)
        for i, flag in enumerate(self.level.checkpoints):
            _draw_flag(surface, cam.apply(flag), reached=i in self.reached_checkpoints)
        if self.gate:
            _draw_gate(surface, cam.apply(self.gate), closed=self.gate_closed, color=theme.hazard)

        for enemy in self.enemies:
            enemy.draw(surface, cam)
        for i, hero in enumerate(self.heroes):
            if i in self.out:
                continue
            hero.draw(surface, cam)
            if self.mixed_up[i] > 0:
                _draw_mixed_up(surface, cam.apply(hero.rect), self.mixed_up[i])
        for p in self.projectiles:
            pygame.draw.rect(surface, p.color, cam.apply(p.rect), border_radius=6)
        for p in self.enemy_projectiles:
            _draw_enemy_projectile(surface, p, cam.apply(p.rect))
        for effect in self.effects:
            effect.draw(surface, cam)

        if self.show_debug:
            self._draw_debug(surface)

    def _draw_debug(self, surface: pygame.Surface) -> None:
        """F1 in game: outline every collision box. Great for tuning attacks."""
        cam = self.camera
        for hero in self.active_heroes:
            pygame.draw.rect(surface, (0, 255, 255), cam.apply(hero.rect), 1)
        for enemy in self.enemies:
            pygame.draw.rect(surface, (255, 80, 80), cam.apply(enemy.rect), 1)
        for hitbox in self.hitboxes:
            pygame.draw.rect(surface, (255, 255, 0), cam.apply(hitbox.rect), 1)
        for p in self.projectiles + self.enemy_projectiles:
            pygame.draw.rect(surface, (255, 255, 0), cam.apply(p.rect), 1)
        for thorn in self.level.thorns:
            pygame.draw.rect(surface, (255, 80, 80), cam.apply(thorn), 1)
        if self.boss is not None and not self.boss_defeated:
            label = art.text(self.boss.state, 20, (255, 255, 0))
            surface.blit(label, cam.apply(self.boss.rect).move(0, -40))


def _union(rects: list[pygame.Rect]) -> pygame.Rect | None:
    return rects[0].unionall(rects[1:]) if rects else None


def _swap_left_right(action: ActionState) -> ActionState:
    """The same buttons, with left and right the wrong way round."""
    swap = {"left": "right", "right": "left"}

    def mixed(actions: set[str]) -> set[str]:
        return {swap.get(a, a) for a in actions}

    return ActionState(held=mixed(action.held), pressed=mixed(action.pressed), released=mixed(action.released))


def _draw_mixed_up(surface: pygame.Surface, rect: pygame.Rect, seconds_left: float) -> None:
    """Placeholder: two arrows swapping places over a mixed-up hero's head."""
    if seconds_left < 1.0 and int(seconds_left * 10) % 2:
        return  # blink in the last second, so you know it's wearing off
    y = rect.top - 30
    color = (120, 230, 240)
    for direction in (-1, 1):
        tip = rect.centerx + direction * 18
        pygame.draw.polygon(surface, color, [(tip, y), (tip - direction * 10, y - 7), (tip - direction * 10, y + 7)])
    label = art.text("?", 22, color)
    surface.blit(label, label.get_rect(center=(rect.centerx, y)))


def _draw_enemy_projectile(surface: pygame.Surface, p: Projectile, rect: pygame.Rect) -> None:
    """Placeholder shots: an orb with a dark middle, a calendar block,
    a crackle of static, one letter of a wall of text, or a gavel's shockwave."""
    if p.style == "wave":
        # The top half of an ellipse: a bump rolling along the floor.
        old_clip = surface.get_clip()
        surface.set_clip(rect.clip(old_clip))
        pygame.draw.ellipse(surface, p.color, (rect.left, rect.top, rect.width, rect.height * 2))
        pygame.draw.ellipse(surface, (255, 255, 235), (rect.left + 6, rect.top + 6, rect.width - 12, rect.height * 2 - 12), 2)
        surface.set_clip(old_clip)
    elif p.style == "static":
        points = [(rect.left + i * rect.width / 6, rect.bottom if i % 2 else rect.top) for i in range(7)]
        pygame.draw.lines(surface, p.color, False, points, 4)
        pygame.draw.lines(surface, (255, 255, 255), False, points, 1)
    elif p.style == "letter":
        pygame.draw.rect(surface, p.color, rect, border_radius=3)
        pygame.draw.rect(surface, (60, 40, 50), rect, 2, border_radius=3)
        letter = art.text(p.label, 22, (60, 40, 50))
        surface.blit(letter, letter.get_rect(center=rect.center))
    elif p.style == "block":
        pygame.draw.rect(surface, (245, 240, 230), rect, border_radius=4)
        header = pygame.Rect(rect.x, rect.y, rect.width, rect.height // 3)
        pygame.draw.rect(surface, p.color, header, border_top_left_radius=4, border_top_right_radius=4)
        pygame.draw.rect(surface, (60, 40, 50), rect, 2, border_radius=4)
    else:
        pygame.draw.ellipse(surface, p.color, rect)
        pygame.draw.ellipse(surface, (20, 40, 20), rect.inflate(-8, -8))


def _draw_thorns(surface: pygame.Surface, rect: pygame.Rect, color=(150, 60, 80)) -> None:
    """Placeholder thorns: three dark spikes."""
    spikes = 3
    w = rect.width / spikes
    base = rect.bottom
    for i in range(spikes):
        left = rect.left + i * w
        points = [(left, base), (left + w / 2, rect.top - 8), (left + w, base)]
        pygame.draw.polygon(surface, color, points)


def _draw_flag(surface: pygame.Surface, rect: pygame.Rect, reached: bool) -> None:
    """Placeholder checkpoint: a pole with a flag that lights up when reached."""
    pole_x = rect.centerx - 6
    pygame.draw.line(surface, (200, 200, 210), (pole_x, rect.bottom), (pole_x, rect.top + 8), 3)
    color = (255, 120, 170) if reached else (90, 90, 110)
    pygame.draw.polygon(surface, color, [(pole_x, rect.top + 8), (pole_x + 22, rect.top + 16), (pole_x, rect.top + 24)])


def _draw_gate(surface: pygame.Surface, rect: pygame.Rect, closed: bool, color=(150, 60, 80)) -> None:
    """Placeholder gate: thorny bars, faint while open, solid once closed."""
    color = color if closed else (70, 60, 75)
    for x in range(rect.left + 4, rect.right, 10):
        pygame.draw.line(surface, color, (x, rect.top), (x, rect.bottom), 4 if closed else 2)
