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

import math
import random
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, backdrop, banter, physics, settings
from polycule_panic.camera import Camera
from polycule_panic.campaign import Theme
from polycule_panic.entities.attacks import Hitbox, Projectile
from polycule_panic.entities.attachment import Bolter, Clinger
from polycule_panic.entities.boss import Boss, Jealousy, LastWords
from polycule_panic.entities.check_in import CheckIn
from polycule_panic.entities.communication import Miscommunication
from polycule_panic.entities.enemy import Alarm, Enemy, Gossip, Imp
from polycule_panic.entities.gatekeeper import Gatekeeper
from polycule_panic.entities.ghoster import Ghoster
from polycule_panic.entities.habits import Fixer, Should, Stonewaller, Tally, Trigger
from polycule_panic.entities.hero import Hero
from polycule_panic.entities.inner_critic import InnerCritic
from polycule_panic.entities.judgment import OutsideJudgment
from polycule_panic.entities.lighthouse import Lighthouses
from polycule_panic.entities.narrator import Narrator
from polycule_panic.entities.other_half import OtherHalf
from polycule_panic.entities.particles import FloatingText, pop, sparks
from polycule_panic.entities.pickups import Heart, LoveNote, Pickup, Shiny
from polycule_panic.entities.platforms import Crumble, Pan, Platform, ScalePair
from polycule_panic.entities.same_old_argument import SameOldArgument
from polycule_panic.entities.scheduling import Scheduling
from polycule_panic.entities.scorekeeper import Scorekeeper
from polycule_panic.entities.superpowers import Effect
from polycule_panic.entities.undertow import Undertow
from polycule_panic.heroes import HeroDef
from polycule_panic.input import ActionState
from polycule_panic.level import LevelData

if TYPE_CHECKING:
    from polycule_panic.waves import WaveDirector

VICTORY_DELAY = 2.5   # seconds between the boss falling and the win screen
SIGN_RANGE = 90         # how close a hero must be to read a signpost
DEFLECT_SPEED = 1.7     # a shot you bat back flies this much faster...
DEFLECT_DAMAGE = 2      # ...and does this much damage
LOW_GRAVITY = 0.5       # between two page turns, heroes fall this much slower
LEFT_BEHIND_TIME = 1.5  # seconds a co-op hero may be off screen before catching up

# Which boss each boss letter in a level file stands for (see level.py).
BOSSES: dict[str, type[Boss]] = {
    "B": Jealousy,
    "S": Scheduling,
    "M": Miscommunication,
    "J": OutsideJudgment,
    "1": OtherHalf,
    "2": Undertow,
    "3": Narrator,
    "4": Scorekeeper,
    "5": SameOldArgument,
    "6": InnerCritic,
}


# And the same for the enemies in level.ENEMY_LETTERS.
ENEMIES: dict[str, type[Enemy]] = {
    "Q": Clinger,
    "R": Bolter,
    "F": Fixer,
    "H": Should,
    "Y": Tally,
    "N": Trigger,
    "W": Stonewaller,
}


@dataclass
class Bookmark:
    """What to carry over when a team continues from its last checkpoint."""

    respawn_point: tuple[float, float]
    reached_checkpoints: set[int] = field(default_factory=set)
    notes_found: set[int] = field(default_factory=set)
    time: float = 0.0
    falls: int = 0
    best_combo: int = 0


class World:
    def __init__(
        self,
        level: LevelData,
        hero_defs: HeroDef | list[HeroDef],
        theme: Theme | None = None,
        *,
        signs: tuple[str, ...] = (),             # what each signpost says, left to right
        owned_notes: set[int] | None = None,     # love letters found on earlier visits
        waves: WaveDirector | None = None,       # endless mode (waves.py)
        bookmark: Bookmark | None = None,        # continue from a checkpoint
        expanded: bool = False,                  # the expanded mode's extra rules, see below
    ):
        self.level = level
        # The expanded mode adds three things to every level: beaten bosses say
        # their last words, teammates can check in with each other, and heroes
        # say something kind at checkpoints. The rest is in the level files.
        self.expanded = expanded
        self.theme = theme or Theme()
        self.space = physics.create_space()
        for r in level.solids:
            physics.add_static_box(self.space, r.x, r.y, r.width, r.height)

        # Ground that moves (entities/platforms.py).
        self.platforms: list[Platform] = [Crumble(self.space, r) for r in level.crumbles]
        self.scales = [ScalePair(*(Pan(self.space, r) for r in pair)) for pair in level.pans]
        for scale in self.scales:
            self.platforms += scale.pans

        if isinstance(hero_defs, HeroDef):
            hero_defs = [hero_defs]
        start = bookmark.respawn_point if bookmark else level.hero_spawn
        self.heroes: list[Hero] = [
            Hero(self.space, d, self._spawn_spot(start, i, d)) for i, d in enumerate(hero_defs)
        ]
        self.out: set[int] = set()       # players with no lives left
        self.lives = settings.LIVES_PER_PLAYER * len(self.heroes)
        self._left_behind = [0.0] * len(self.heroes)
        self.mixed_up = [0.0] * len(self.heroes)  # seconds left with left/right swapped
        self._acting_hero: Hero | None = None  # who is attacking right now
        self.waves = waves
        self.enemies: list[Enemy] = []
        self.boss: Boss | None = None
        if waves is None:  # in endless mode the director brings the enemies
            for kind, spawns in (
                (Imp, level.imp_spawns),
                (Gossip, level.gossip_spawns),
                (Alarm, level.alarm_spawns),
                (Ghoster, level.ghoster_spawns),
                (Gatekeeper, level.gatekeeper_spawns),
            ):
                self.enemies += [kind(self.space, pos) for pos in spawns]
            self.enemies += [ENEMIES[letter](self.space, pos) for letter, pos in level.enemy_spawns]
            if level.boss_spawn is not None:
                kind = BOSSES[level.boss_letter]
                x, y = level.boss_spawn
                feet = y + settings.TILE_SIZE / 2 - 1    # standing on the tile's floor
                self.set_boss(kind(self.space, (x, feet - kind.SIZE[1] / 2)))

        self.hitboxes: list[Hitbox] = []
        self.projectiles: list[Projectile] = []
        self.enemy_projectiles: list[Projectile] = []
        self.effects: list[Effect] = []

        self.notes_found: set[int] = set(bookmark.notes_found) if bookmark else set()
        self.pickups: list[Pickup] = [
            LoveNote(pos, i, already_owned=i in (owned_notes or ()))
            for i, pos in enumerate(level.notes) if i not in self.notes_found
        ]
        self.pickups += [Shiny(pos) for pos in level.shinies]
        self.signs = signs
        self.check_in = CheckIn()
        self.lighthouses = Lighthouses(level.lamps, len(self.heroes)) if level.lamps else None
        self.combo = 0          # hits landed without a pause or getting hurt
        self.combo_timer = 0.0
        self.best_combo = bookmark.best_combo if bookmark else 0

        self.respawn_point = start
        self.reached_checkpoints: set[int] = set(bookmark.reached_checkpoints) if bookmark else set()
        self.gate = _union(level.gates)
        self.gate_closed = False
        self.boss_defeated = False
        self.victory_timer = 0.0
        self.falls = bookmark.falls if bookmark else 0    # how many times a hero went down
        self.time = bookmark.time if bookmark else 0.0    # seconds played, for the win screen

        self.hitstop_timer = 0.0
        self._frozen_pressed: dict[int, set[str]] = {}   # per player
        self._frozen_released: dict[int, set[str]] = {}

        self.camera = Camera(level.width, level.height)
        self.camera.follow(self._team_centre(), 0, snap=True)
        self.show_debug = False
        self._ground = _ground_strips(level.solids, self.theme)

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

    def set_boss(self, boss: Boss, health: float = 1.0) -> None:
        """Bring in a boss. More heroes hit harder, so it gets tougher in co-op."""
        scale = health * (1 + settings.BOSS_HP_PER_EXTRA_HERO * (len(self.heroes) - 1))
        boss.MAX_HP = round(type(boss).MAX_HP * scale)
        boss.hp = boss.MAX_HP
        self.boss = boss
        self.enemies.append(boss)

    def dismiss_boss(self) -> None:
        """The boss just fell: hold the big moment, and its helpers leave with it."""
        audio.play("boss_defeat")
        audio.stop_music(fade_ms=1500)
        self.hitstop(settings.HITSTOP_MAX)
        self.camera.shake(settings.MAX_SHAKE)
        for enemy in list(self.enemies):
            enemy.remove_from(self.space)
        self.enemies.clear()
        self.enemy_projectiles.clear()
        self.effects = [e for e in self.effects if not getattr(e, "of_boss", False)]
        for hero in self.heroes:
            hero.wind = 0.0
        if self.expanded and self.boss is not None and self.boss.LAST_WORDS:
            self.add_effect(LastWords(self.boss, self.floor_under(self.boss.rect)))
        self.check_in.refresh()
        if self.waves is not None:
            self.boss = None  # the next one is a few waves away

    def floor_under(self, rect: pygame.Rect) -> float:
        """The top of the first solid thing below the middle of `rect`."""
        below = [s.top for s in self.level.solids if s.left <= rect.centerx < s.right and s.top >= rect.centery]
        return min(below, default=rect.bottom)

    def picked_up(self, hero: Hero) -> None:
        """A hero picked something up. Someone here keeps count of that..."""
        for enemy in self.enemies:
            if isinstance(enemy, Tally):
                enemy.noticed(hero)

    def heal_team(self, amount: int) -> None:
        for hero in self.active_heroes:
            hero.hp = min(hero.hero_def.max_hp, hero.hp + amount)

    def bookmark(self) -> Bookmark:
        """Enough to start this level again from the last checkpoint."""
        return Bookmark(self.respawn_point, set(self.reached_checkpoints), set(self.notes_found),
                        self.time, self.falls, self.best_combo)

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
        solids = self.level.solids
        if self.gate_closed and self.gate:
            solids = solids + [self.gate]
        if self.platforms:
            solids = solids + [p.rect for p in self.platforms if p.solid]
        return solids

    def arena_bounds(self) -> tuple[float, float]:
        """Left and right edge of the boss arena, in world pixels."""
        left = self.gate.right if self.gate else (settings.TILE_SIZE if self.waves else 0)
        return left, self.level.width - settings.TILE_SIZE

    # --- Game state ------------------------------------------------------------
    @property
    def cleared(self) -> bool:
        """A level with a boss is won by beating the boss; others by clearing it."""
        if self.waves is not None:
            return False  # endless means endless
        if self.boss is not None:
            return self.boss_defeated
        return not self.enemies

    @property
    def boss_fight(self) -> bool:
        if self.waves is not None:
            return self.boss is not None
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

    def revive_out_heroes(self) -> None:
        """Everyone who ran out of lives is back, next to the rest of the team."""
        for player in sorted(self.out):
            hero_def = self.heroes[player].hero_def
            hero = Hero(self.space, hero_def, self._spawn_spot(self.respawn_point, player, hero_def))
            hero.invulnerable_timer = 2 * settings.HURT_INVULNERABILITY
            self.heroes[player] = hero
            self.mixed_up[player] = 0.0
            audio.play("revive")
            self.add_effect(FloatingText(f"{hero_def.name} is back!", hero.rect.midtop, 30, hero_def.color, lifetime=1.6))
        self.out.clear()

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
        self.combo_timer -= dt
        if self.combo_timer <= 0:
            self.combo = 0

        for scale in self.scales:
            scale.update(dt, self)
        for platform in self.platforms:
            platform.update(dt, self)
        if self.level.pages:
            self._turn_pages()
        if self.expanded:
            self.check_in.update(dt, self)
        if self.lighthouses is not None:
            self.lighthouses.update(dt, self)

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
        for effect in list(self.effects):
            effect.update(dt, self)
        for pickup in self.pickups:
            pickup.update(dt, self)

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
        for enemy in self.enemies:
            if enemy is not self.boss and enemy.rect.top > self.level.height + 100:
                enemy.hp = 0  # knocked into a pit: that counts
                audio.play("enemy_defeat")
        self.pickups = [p for p in self.pickups if p.alive]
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

    def _turn_pages(self) -> None:
        """Between two page turns the rules are different: everyone floats."""
        start, *rest = self.level.pages
        end = rest[0] if rest else self.level.width
        for hero in self.active_heroes:
            gravity = LOW_GRAVITY if start < hero.position.x < end else 1.0
            if gravity != hero.gravity:
                hero.gravity = gravity
                audio.play("page_turn")
                text = "...and everybody floated." if gravity < 1 else "...and down they came."
                self.add_effect(FloatingText(text, hero.rect.midtop, 28, (240, 220, 175), lifetime=1.6))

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
                # Whoever is furthest along, but rather someone standing
                # on the ground than someone halfway over a pit.
                buddy = max((h for h in heroes if h is not hero), key=lambda h: (h.on_ground, h.position.x))
                hero.teleport(tuple(buddy.position))
                hero.invulnerable_timer = settings.HURT_INVULNERABILITY

    def _hurt_enemy(self, enemy: Enemy, damage: int, knockback, charges_special: bool, owner=None) -> None:
        if not enemy.targetable:
            return
        direction = (knockback[0] > 0) - (knockback[0] < 0)
        if enemy.blocks(damage, knockback):
            audio.play("block")
            self.camera.kick(2 * direction, 0)
            side = enemy.rect.midleft if direction > 0 else enemy.rect.midright
            self.add_effect(sparks(side, -direction, (255, 225, 140)))
            return
        if enemy.shield > 0:      # a Fixer got here first (habits.py)
            enemy.shield -= 1
            audio.play("block")
            self.add_effect(sparks(enemy.rect.center, 0, (170, 255, 190)))
            return
        enemy.take_hit(damage, knockback)
        audio.play("enemy_hit")
        self.add_effect(sparks(enemy.rect.center, direction))
        self.combo += 1
        self.combo_timer = settings.COMBO_TIME
        self.best_combo = max(self.best_combo, self.combo)
        if charges_special:
            (owner or self.hero).gain_special(damage)
        if enemy.is_dead:
            if enemy is not self.boss:  # the boss has its own sound, below
                audio.play("enemy_defeat")
            self.hitstop(settings.HITSTOP_KILL)
            self.camera.shake(5)
            self.add_effect(pop(enemy.rect.center, enemy.COLOR))
            someone_hurt = any(h.hp < h.hero_def.max_hp for h in self.active_heroes)
            if enemy.DROPS_HEARTS and someone_hurt and random.random() < settings.HEART_DROP_CHANCE:
                self.pickups.append(Heart(enemy.rect.center))
        else:
            self.hitstop(settings.HITSTOP_PER_DAMAGE * damage)
            self.camera.shake(1.5 * damage)
        kx = knockback[0]
        if kx:
            self.camera.kick(2 if kx > 0 else -2, 0)  # the view leans with the blow

    def _hurt_hero(self, hero: Hero, damage: int, from_x: float) -> bool:
        """Every way a hero gets hurt goes through here, for the same feel."""
        if hero.dashing:
            hero.dodge(self)
        if not hero.take_hit(damage, from_x):
            return False
        self.combo = 0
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
            self._deflect_shots(hitbox)
            hitbox.update(dt)
        self.hitboxes = [h for h in self.hitboxes if h.alive]

    def _deflect_shots(self, hitbox: Hitbox) -> None:
        """A swing that meets an enemy shot bats it back where it came from."""
        for shot in self.enemy_projectiles:
            if shot.dead or not shot.deflectable or not hitbox.rect.colliderect(shot.rect):
                continue
            shot.dead = True
            self.projectiles.append(
                Projectile(
                    pos=pygame.Vector2(shot.pos), vel=-shot.vel * DEFLECT_SPEED, damage=DEFLECT_DAMAGE,
                    size=shot.size, color=(255, 225, 120), homing=3.0,
                    charges_special=hitbox.charges_special, owner=hitbox.owner,
                )
            )
            audio.play("deflect")
            self.hitstop(0.05)
            self.add_effect(sparks(shot.rect.center, 0, (255, 225, 120)))

    def _update_projectiles(self, dt: float) -> None:
        for p in self.projectiles:
            p.update(dt, self.enemies)
            if p.pierce:  # charged arrows and floods sweep enemy shots away
                for shot in self.enemy_projectiles:
                    if shot.deflectable and not shot.dead and p.rect.colliderect(shot.rect):
                        shot.dead = True
                        self.add_effect(sparks(shot.rect.center, 0))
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
            if p.dead:
                continue
            p.update(dt, [])
            if self._hits_scenery(p.rect):
                p.dead = True
                continue
            for hero in heroes:
                if p.rect.colliderect(hero.rect):
                    if hero.dashing:
                        hero.dodge(self)  # it flies right past
                        continue
                    p.dead = True
                    if self._hurt_hero(hero, p.damage, p.pos.x):
                        if p.mix_up:
                            self.mix_up(hero, p.mix_up)
                        if p.on_hit:
                            p.on_hit(hero, self)
                    break
        self.enemy_projectiles = [p for p in self.enemy_projectiles if p.alive]

    def _hits_scenery(self, rect: pygame.Rect) -> bool:
        if self.gate_closed and rect.colliderect(self.gate):
            return True
        return rect.collidelist(self.solid_rects()) != -1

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
                    self._reach_checkpoint(i, hero)

    def _reach_checkpoint(self, index: int, speaker: Hero | None = None) -> None:
        flag = self.level.checkpoints[index]
        self.reached_checkpoints.add(index)
        audio.play("checkpoint")
        # High enough for the tallest hero, whoever touched it.
        tallest = max(h.hero_def.size[1] for h in self.heroes)
        self.respawn_point = (flag.centerx, flag.bottom - tallest / 2 - 2)
        self.heal_team(settings.CHECKPOINT_HEAL)
        self.revive_out_heroes()
        self.check_in.refresh()
        self.add_effect(FloatingText("Checkpoint!", flag.midtop, 28))
        if self.expanded and not (self.gate and flag.left >= self.gate.right):   # no small talk in the boss arena
            speaker = speaker or self.hero
            line = banter.praise(speaker.hero_def.key, [h.hero_def.key for h in self.heroes])
            self.add_effect(FloatingText(f'"{line}"', flag.move(0, -26).midtop, 26, (240, 235, 245), lifetime=3.0))

    def _respawn_inside_arena(self, leader: Hero) -> None:
        """The gate just closed: nobody may respawn on the wrong side of it.

        Heroes can jump right over the arena's checkpoint flag, so reach it
        for them. An arena without a flag uses the spot the leader stands on.
        """
        if self.respawn_point[0] > self.gate.right:
            return
        for i, flag in enumerate(self.level.checkpoints):
            if flag.left >= self.gate.right:
                self._reach_checkpoint(i)
                return
        self.respawn_point = tuple(leader.position)

    def _update_boss_fight(self, dt: float) -> None:
        if self.waves is not None:
            self.waves.update(dt, self)
            return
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
            self._respawn_inside_arena(leader)
            for enemy in self.enemies:
                if enemy.rect.right <= self.gate.left:
                    enemy.hp = 0  # whoever is locked out gives up and goes home
            self.camera.lock(self.gate.left, self.level.width)
            self.camera.shake(8)
            audio.play("gate_slam")
            audio.play_music(self.boss.MUSIC)
            self.boss.wake_up()
        if self.boss_fight and self.boss.is_dead:
            self.boss_defeated = True
            self.dismiss_boss()
        if self.boss_defeated:
            self.victory_timer += dt

    # --- Drawing -------------------------------------------------------------
    def draw(self, surface: pygame.Surface) -> None:
        theme = self.theme
        cam = self.camera
        backdrop.draw(surface, theme.backdrop, theme.background, cam.offset.x)
        screen = surface.get_rect()
        for strip, color, exposed in self._ground:
            screen_rect = cam.apply(strip)
            if screen_rect.colliderect(screen):
                pygame.draw.rect(surface, color, screen_rect)
                if exposed:
                    pygame.draw.rect(surface, theme.tile_edge, (*screen_rect.topleft, screen_rect.width, 4))
        for x in self.level.pages:
            _draw_page_turn(surface, cam.apply_point((x, 0))[0], self.time)
        for platform in self.platforms:
            platform.draw(surface, cam, theme)
        for i, sign in enumerate(self.level.signs):
            if cam.apply(sign).colliderect(screen):
                _draw_sign(surface, cam.apply(sign))
        for thorn in self.level.thorns:
            _draw_thorns(surface, cam.apply(thorn), theme.hazard)
        for i, flag in enumerate(self.level.checkpoints):
            _draw_flag(surface, cam.apply(flag), reached=i in self.reached_checkpoints)
        if self.gate:
            _draw_gate(surface, cam.apply(self.gate), closed=self.gate_closed, color=theme.hazard)

        for pickup in self.pickups:
            pickup.draw(surface, cam)
        for enemy in self.enemies:
            enemy.draw(surface, cam)
            if enemy.shield > 0:
                pygame.draw.ellipse(surface, (170, 255, 190), cam.apply(enemy.rect).inflate(18, 18), 2)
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
        if self.expanded:
            self.check_in.draw(surface, cam)
        if self.lighthouses is not None:
            self.lighthouses.draw(surface, cam, self)
        dazzled = max(h.shiny_timer for h in self.heroes)
        if dazzled > 0:
            glow = _pink_edges()
            glow.set_alpha(round(255 * min(1.0, dazzled)))
            surface.blit(glow, (0, 0))
        for i, sign in enumerate(self.level.signs):
            if i < len(self.signs) and self._someone_near(sign):
                _draw_sign_text(surface, cam.apply(sign), self.signs[i])

        if self.show_debug:
            self._draw_debug(surface)

    def _someone_near(self, sign: pygame.Rect) -> bool:
        return any(abs(h.position.x - sign.centerx) < SIGN_RANGE for h in self.active_heroes)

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


@lru_cache(maxsize=1)
def _pink_edges() -> pygame.Surface:
    """The glow around a Shiny New Thing: lovely, and you can't see past it.
    Painted small once, then scaled up, which blurs it for free."""
    small = pygame.Surface((settings.SCREEN_WIDTH // 20, settings.SCREEN_HEIGHT // 20), pygame.SRCALPHA)
    for i, alpha in enumerate((250, 245, 235, 215, 170, 105, 45)):
        pygame.draw.rect(small, (255, 175, 220, alpha), small.get_rect().inflate(-2 * i, -2 * i), 1)
    return pygame.transform.smoothscale(small, (settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))


def _union(rects: list[pygame.Rect]) -> pygame.Rect | None:
    return rects[0].unionall(rects[1:]) if rects else None


def _ground_strips(solids: list[pygame.Rect], theme: Theme) -> list[tuple[pygame.Rect, tuple, bool]]:
    """Cut the solids into strips to draw: (rectangle, colour, is it a surface?).

    Ground gets darker the deeper it is, and only the tiles you can stand on
    get a bright edge. Worked out once, because the level never changes.
    """
    t = settings.TILE_SIZE
    filled = {(x // t, r.y // t) for r in solids for x in range(r.left, r.right, t)}
    strips = []
    for r in solids:
        row, start, last = r.y // t, r.left // t, None
        for col in range(r.left // t, r.right // t + 1):
            depth = None
            if col < r.right // t:
                depth = next((d for d in range(3) if (col, row - 1 - d) not in filled), 3)
            if depth != last:
                if last is not None:
                    color = tuple(round(c * (1 - 0.16 * last)) for c in theme.tile)
                    strips.append((pygame.Rect(start * t, r.y, (col - start) * t, t), color, last == 0))
                start, last = col, depth
    return strips


def _draw_page_turn(surface: pygame.Surface, x: float, time: float) -> None:
    """The edge of a page, curling. Different rules on the other side."""
    if not -60 < x < surface.get_width() + 60:
        return
    height = surface.get_height()
    edge = [(x + 9 * math.sin(y / 60 + time * 1.5), y) for y in range(0, height + 20, 20)]
    curl = [(ex + 16, y) for ex, y in edge]
    pygame.draw.polygon(surface, (205, 190, 160), edge + curl[::-1])
    pygame.draw.lines(surface, (245, 232, 205), False, edge, 4)


def _draw_sign(surface: pygame.Surface, rect: pygame.Rect) -> None:
    """Placeholder signpost: a board on a stick."""
    pygame.draw.rect(surface, (110, 85, 65), (rect.centerx - 3, rect.top + 8, 6, rect.height - 8))
    board = pygame.Rect(rect.left - 2, rect.top - 6, rect.width + 4, 20)
    pygame.draw.rect(surface, (170, 135, 100), board, border_radius=3)
    pygame.draw.rect(surface, (90, 65, 50), board, 2, border_radius=3)
    for y in (board.top + 6, board.top + 11):
        pygame.draw.line(surface, (90, 65, 50), (board.left + 6, y), (board.right - 7, y), 2)


def _draw_sign_text(surface: pygame.Surface, sign: pygame.Rect, message: str) -> None:
    """The sign's text in a box above it, one line per "\n"."""
    lines = [art.text(line, 24, settings.TEXT_COLOR) for line in message.split("\n")]
    box = pygame.Rect(0, 0, max(line.get_width() for line in lines) + 28, len(lines) * 22 + 18)
    box.midbottom = (sign.centerx, sign.top - 74)
    box.clamp_ip(surface.get_rect().inflate(-16, -16))
    pygame.draw.rect(surface, (28, 28, 38), box, border_radius=8)
    pygame.draw.rect(surface, (170, 135, 100), box, 2, border_radius=8)
    for i, line in enumerate(lines):
        surface.blit(line, line.get_rect(midtop=(box.centerx, box.top + 10 + i * 22)))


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
