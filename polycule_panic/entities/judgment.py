"""Outside Judgment, the final boss, at the top of the Court of Opinion.

Everyone has an opinion about the four of them: the neighbours, the
relatives, strangers on the internet. Outside Judgment is all of those
opinions piled into one marble judge with far too many eyes.

Like the other bosses it is a STATE MACHINE (press F1 in game to see
the state). It looms slowly toward you between attacks.

    dormant -> intro -> idle -> (spotlight | labels | verdict) -> idle

    spotlight: "All eyes on you." A spotlight follows a hero around the
               arena, stops (it flickers), then GLARES down the whole
               column. Step out of it before it glares!
               In co-op there is a better answer: if two or more heroes
               STAND TOGETHER in the light when it glares, it can't hurt
               anyone. It shatters and the boss is flustered for a moment.
    labels:    "Tsk. Tsk." It throws labels ("WEIRD", "IT WON'T LAST"...)
               that land and stick to the floor. They sting to touch, but
               one hit of anything shakes a label off.
    verdict:   "ORDER!" It lifts its gavel (the telegraph), slams it down
               and sends a shockwave along the floor both ways. Jump it.

At half health THE CROWD TURNS, once: two gossips join in, it gets
faster, throws more labels, slams twice, and points two spotlights.
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, physics, settings
from polycule_panic.entities.attacks import Projectile
from polycule_panic.entities.boss import Boss
from polycule_panic.entities.enemy import Enemy, Gossip, draw_heart
from polycule_panic.entities.superpowers import Effect

if TYPE_CHECKING:
    from polycule_panic.camera import Camera
    from polycule_panic.entities.hero import Hero
    from polycule_panic.world import World

LABEL_WORDS = ("WEIRD", "TOO MUCH", "IT WON'T LAST", "GREEDY", "A PHASE", "CONFUSED", "COMPLICATED")

# The spotlight's three phases, in seconds.
SPOT_TRACK = 1.5     # it follows a hero (a pale circle on the floor)
SPOT_LOCK = 0.55     # it stops and flickers: move NOW
SPOT_GLARE = 0.25    # the glare: anyone alone in the column is hurt
SPOT_WIDTH = 104
SPOT_FOLLOW_SPEED = 240.0
FLUSTERED_TIME = 2.0
LEDGE_CLEARANCE = 220  # pixels: how close its middle may creep to either end of the arena  # how long the boss stands dazed when the team stands together


class OutsideJudgment(Boss):
    NAME = "Outside Judgment"
    SUBTITLE = "what will people think?"
    MUSIC = "boss_outside_judgment"
    SPRITE = "outside_judgment"
    SIZE = (112, 124)
    COLOR = (205, 205, 220)          # cold marble
    MAX_HP = 65
    BAR_COLOR = (235, 205, 110)
    BANNER_COLOR = (255, 225, 140)
    DEFEAT_LINES = (
        "Outside Judgment was only ever a crowd of strangers.",
        "The crowd goes quiet. The four of you are still here.",
    )

    WINDUPS = {"spotlight": 0.5, "labels": 0.5, "verdict": 0.8}
    SHOUTS = {
        "spotlight_windup": "All eyes on you.",
        "staring": "Everyone's looking...",
        "labels_windup": "Tsk. Tsk.",
        "throwing": "Tsk. Tsk.",
        "verdict_windup": "ORDER!",
        "crowd_turns": "WHAT WILL PEOPLE THINK?!",
        "flustered": "...oh.",
    }
    LOOM_SPEED = 55.0          # how fast it creeps toward you while idle
    WAVE_SPEED = 400.0
    LABEL_TOSS_SPEED = 760.0   # upward speed of a thrown label

    def __init__(self, space, position):
        super().__init__(space, position)
        self.attack_cycle = ["spotlight", "labels", "verdict"]
        self.next_attack = 0
        self.last_attack = ""
        self.spotlights: list[Spotlight] = []
        self.labels_left = 0
        self.slams_left = 0
        self.age = 0.0

    @property
    def speed_up(self) -> float:
        return 1.3 if self.enraged else 1.0

    # --- The state machine --------------------------------------------------
    def act(self, dt: float, world: World) -> None:
        self.timer -= dt
        self.age += dt
        hero_x = world.nearest_hero(self.position).position.x
        vy = self.body.velocity.y
        self.body.velocity = (0, vy)

        if self.state == "intro":
            world.camera.shake(3)
            if self.timer <= 0:
                self._enter("idle", 0.8)

        elif self.state == "idle":
            self.direction = 1 if hero_x > self.position.x else -1
            # It creeps toward you, but keeps clear of the ledges at the
            # arena's two ends (it is too tall to fit under them).
            left, right = world.arena_bounds()
            ahead = self.position.x + self.direction * 8
            if abs(hero_x - self.position.x) > 140 and left + LEDGE_CLEARANCE < ahead < right - LEDGE_CLEARANCE:
                self.body.velocity = (self.direction * self.LOOM_SPEED * self.speed_up, vy)
            if not self.enraged and self.hp <= self.MAX_HP // 2:
                self._crowd_turns(world)
            elif self.timer <= 0:
                self._start_attack()

        elif self.state == "crowd_turns":
            world.camera.shake(4)
            if self.timer <= 0:
                self._enter("idle", 0.4)

        elif self.state == "flustered":
            if self.timer <= 0:
                self._enter("idle", 0.3)

        elif self.state == "spotlight_windup":
            if self.timer <= 0:
                self._point_spotlights(world)
                self._enter("staring", SPOT_TRACK + SPOT_LOCK + SPOT_GLARE + 0.2)

        elif self.state == "staring":
            if self.timer <= 0 or not any(s.alive for s in self.spotlights):
                self.spotlights = []
                self._enter("idle", 0.8 / self.speed_up)

        elif self.state == "labels_windup":
            if self.timer <= 0:
                self.labels_left = 5 if self.enraged else 3
                self._enter("throwing", 0.0)

        elif self.state == "throwing":
            if self.timer <= 0:
                self._throw_label(world)
                self.labels_left -= 1
                if self.labels_left > 0:
                    self._enter("throwing", 0.3)
                else:
                    self._enter("idle", 1.2 / self.speed_up)

        elif self.state == "verdict_windup":
            if self.timer <= 0:
                self._slam(world)
                self.slams_left -= 1
                if self.slams_left > 0:
                    self._enter("verdict_windup", 0.6)  # lifts the gavel again
                else:
                    self._enter("idle", 0.9 / self.speed_up)

    def _start_attack(self) -> None:
        if self.enraged:
            options = [a for a in self.attack_cycle if a != self.last_attack]
            attack = random.choice(options)
        else:
            attack = self.attack_cycle[self.next_attack % len(self.attack_cycle)]
            self.next_attack += 1
        self.last_attack = attack
        if attack == "verdict":
            self.slams_left = 2 if self.enraged else 1
        self._enter(f"{attack}_windup", self.WINDUPS[attack] / self.speed_up)

    def _crowd_turns(self, world: World) -> None:
        self.enraged = True
        self._enter("crowd_turns", 1.4)
        audio.play("boss_enrage")
        left, right = world.arena_bounds()
        for x in (left + 80, right - 80):
            world.spawn_enemy(Gossip(world.space, (x, self.position.y - 180)))

    # --- spotlight ----------------------------------------------------------
    def _point_spotlights(self, world: World) -> None:
        """One spotlight on the nearest hero. The crowd, turned, points two:
        the second one at someone else if there is anyone else, or a little
        way off so the two can't both be dodged in one step."""
        audio.play("judge_spotlight")
        heroes = sorted(world.active_heroes, key=lambda h: h.position.distance_to(self.position))
        if not heroes:
            return
        targets: list[Hero | None] = [heroes[0]]
        if self.enraged:
            targets.append(heroes[1] if len(heroes) > 1 else None)
        floor = self.rect.bottom
        left, right = world.arena_bounds()
        self.spotlights = []
        for i, hero in enumerate(targets):
            if hero is not None:
                x = hero.position.x
            else:
                x = targets[0].position.x + random.choice((-1, 1)) * SPOT_WIDTH * 1.6
            x = max(left + SPOT_WIDTH / 2, min(right - SPOT_WIDTH / 2, x))
            light = Spotlight(self, hero, x, floor, (left, right), follow=hero is not None)
            self.spotlights.append(light)
            world.add_effect(light)

    def fluster(self) -> None:
        """The team stood together in the light: it doesn't know what to say."""
        if self.state in ("staring", "idle"):
            self.spotlights = []
            self._enter("flustered", FLUSTERED_TIME)

    # --- labels ---------------------------------------------------------------
    def _throw_label(self, world: World) -> None:
        """Toss a label in an arc so it lands near a hero (each one a bit off)."""
        audio.play("judge_label")
        heroes = world.active_heroes or world.heroes
        target = random.choice(heroes).position.x + random.uniform(-90, 90)
        left, right = world.arena_bounds()
        target = max(left + 40, min(right - 40, target))
        start = (self.rect.centerx + self.direction * 30, self.rect.top + 10)
        # Up at speed v, back down to (about) the same height: in the air
        # for 2v/g seconds, so the sideways speed is distance / that time.
        v = self.LABEL_TOSS_SPEED
        flight_time = 2 * v / settings.GRAVITY
        vx = (target - start[0]) / flight_time
        label = Label(world.space, start, random.choice(LABEL_WORDS))
        label.body.velocity = (vx, -v)
        world.spawn_enemy(label)

    # --- verdict --------------------------------------------------------------
    def _slam(self, world: World) -> None:
        world.camera.shake(10)
        audio.play("judge_gavel")
        r = self.rect
        speed = self.WAVE_SPEED * self.speed_up * (1.15 if self.slams_left == 1 and self.enraged else 1.0)
        for direction in (-1, 1):
            world.add_enemy_projectile(
                Projectile(
                    pos=pygame.Vector2(r.centerx + direction * 50, r.bottom - 13),
                    vel=pygame.Vector2(direction * speed, 0),
                    damage=1,
                    size=(30, 24),
                    color=(240, 210, 120),
                    lifetime=3.0,
                    style="wave",
                )
            )

    # --- Drawing ------------------------------------------------------------
    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        winding_up = self.state.endswith("_windup") or self.state == "crowd_turns"
        if self.flash_timer > 0:
            color = (255, 255, 255)
        elif winding_up and int(self.timer * 20) % 2 == 0:
            color = (255, 240, 190)  # telegraph: flicker before attacking
        elif self.state == "flustered":
            color = (240, 170, 180)  # blushing
        elif self.enraged:
            color = (165, 160, 190)
        else:
            color = self.COLOR
        sprite = art.get_sprite(self.SPRITE, self.SIZE, color, "O")
        if self.direction < 0:
            sprite = pygame.transform.flip(sprite, True, False)
        screen = camera.apply(self.rect)
        surface.blit(sprite, screen)
        if not art.has_sprite(self.SPRITE):
            self._draw_placeholder_details(surface, screen)

        shout = self.SHOUTS.get(self.state)
        if shout:
            _draw_centered(surface, art.text(shout, 26, (255, 235, 190)), screen.centerx, screen.top - 46)
        if self.charm_timer > 0:
            draw_heart(surface, (screen.centerx, screen.top - 16), 11)

    def _draw_placeholder_details(self, surface: pygame.Surface, screen: pygame.Rect) -> None:
        """Placeholder: a row of watching eyes, and a gavel that goes up before a slam."""
        hero_side = self.direction
        for i in range(5):
            x = screen.left + 16 + i * (screen.width - 32) / 4
            y = screen.top + 26 + (6 if i % 2 else 0)
            closed = self.state == "flustered"
            if closed:
                pygame.draw.line(surface, (40, 40, 60), (x - 7, y), (x + 7, y), 3)
            else:
                pygame.draw.ellipse(surface, (250, 250, 255), (x - 8, y - 5, 16, 10))
                pygame.draw.circle(surface, (40, 40, 60), (x + 3 * hero_side, y), 3)
        lifted = self.state == "verdict_windup"
        handle_top = (screen.centerx + hero_side * 40, screen.top - (30 if lifted else -40))
        handle_bottom = (screen.centerx + hero_side * 20, screen.top + 70)
        pygame.draw.line(surface, (120, 80, 50), handle_bottom, handle_top, 6)
        head = pygame.Rect(0, 0, 40, 22)
        head.center = handle_top
        pygame.draw.rect(surface, (140, 95, 60), head, border_radius=4)


class Spotlight(Effect):
    """A column of light from the top of the screen. See the module docstring."""

    def __init__(self, boss: OutsideJudgment, hero: Hero | None, x: float, floor: float,
                 bounds: tuple[float, float], follow: bool = True):
        super().__init__(lifetime=SPOT_TRACK + SPOT_LOCK + SPOT_GLARE)
        self.boss = boss
        self.hero = hero
        self.x = x
        self.floor = floor
        self.bounds = bounds
        self.follow = follow
        self.age = 0.0
        self.glared = False
        self.shattered = False

    @property
    def phase(self) -> str:
        if self.age < SPOT_TRACK:
            return "track"
        if self.age < SPOT_TRACK + SPOT_LOCK:
            return "lock"
        return "glare"

    @property
    def column(self) -> pygame.Rect:
        """Everything the light touches: from far above, down to the floor."""
        return pygame.Rect(round(self.x - SPOT_WIDTH / 2), round(self.floor - 2000), SPOT_WIDTH, 2000)

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        self.age += dt
        if self.boss.is_dead or (self.boss.state == "flustered" and not self.shattered):
            self.lifetime = 0
            return
        if self.phase == "track" and self.follow and self.hero is not None:
            step = SPOT_FOLLOW_SPEED * self.boss.speed_up * dt
            dx = self.hero.position.x - self.x
            self.x += max(-step, min(step, dx))
            left, right = self.bounds
            self.x = max(left + SPOT_WIDTH / 2, min(right - SPOT_WIDTH / 2, self.x))
        if self.phase == "glare" and not self.glared:
            self.glared = True
            self._glare(world)

    def _glare(self, world: World) -> None:
        column = self.column
        caught = [h for h in world.active_heroes if column.colliderect(h.rect)]
        if len(caught) >= 2:
            # They stood together. Judgment has nothing on that.
            self.shattered = True
            self.lifetime = 0.6  # a moment to see it break
            audio.play("judge_together")
            world.camera.shake(6)
            world.add_effect(FloatingText("Together!", (self.x, self.floor - 120)))
            self.boss.fluster()
            return
        audio.play("judge_glare")
        world.camera.shake(4)
        for hero in caught:
            world._hurt_hero(hero, 1, self.x)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        column = camera.apply(self.column)
        column = column.clip(pygame.Rect(0, 0, *surface.get_size()))
        if column.width <= 0 or column.height <= 0:
            return
        phase = self.phase
        if self.shattered:
            color, alpha = (255, 170, 200), 90
        elif phase == "track":
            color, alpha = (255, 245, 200), 45
        elif phase == "lock":
            flicker = int(self.age * 16) % 2 == 0
            color, alpha = (255, 240, 170), 110 if flicker else 55
        else:
            color, alpha = (255, 255, 235), 200
        light = pygame.Surface(column.size, pygame.SRCALPHA)
        light.fill((*color, alpha))
        surface.blit(light, column.topleft)
        # The pool of light on the floor, so you can see where it is aiming.
        pool = pygame.Rect(0, 0, SPOT_WIDTH + 20, 18)
        pool.center = camera.apply_point((self.x, self.floor))
        pygame.draw.ellipse(surface, color, pool, 0 if phase != "track" else 2)


class Label(Enemy):
    """A label the crowd stuck on you. It lands, sticks, and stings to touch.

    One hit of anything shakes it off. Left alone it peels off after a while.
    """

    SPRITE = "label"
    COLOR = (245, 235, 200)
    MAX_HP = 1
    KNOCKBACK_TAKEN = 0.0
    LIFETIME = 6.0

    def __init__(self, space, position, word: str):
        # Long words make long labels (an instance SIZE wins over the class one).
        self.SIZE = (max(48, 16 + 10 * len(word)), 24)
        super().__init__(space, position)
        self.word = word
        self.age = 0.0
        self.stuck = False

    def act(self, dt: float, world: World) -> None:
        self.age += dt
        if self.age >= self.LIFETIME:
            self.hp = 0  # peeled off: the world tidies it away
            return
        if physics.is_on_ground(self.body):
            self.stuck = True
        if self.stuck:
            self.body.velocity = (0, self.body.velocity.y)

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        if art.has_sprite(self.SPRITE):
            super().draw(surface, camera)
            return
        screen = camera.apply(self.rect)
        fading = self.age > self.LIFETIME - 1.0 and int(self.age * 10) % 2 == 0
        fill = (255, 255, 255) if self.flash_timer > 0 else self.COLOR
        if fading:
            fill = (170, 165, 150)
        pygame.draw.rect(surface, fill, screen, border_radius=4)
        pygame.draw.rect(surface, (90, 60, 60), screen, 2, border_radius=4)
        pygame.draw.circle(surface, (90, 60, 60), (screen.left + 7, screen.centery), 3)  # the tag's hole
        _draw_centered(surface, art.text(self.word, 18, (90, 50, 50)), screen.centerx + 4, screen.centery)
        if self.charm_timer > 0:
            draw_heart(surface, camera.apply_point((self.rect.centerx, self.rect.top - 12)), 7)


class FloatingText(Effect):
    """A word that drifts up and fades: "Together!"."""

    def __init__(self, text: str, pos: tuple[float, float], color=(255, 170, 200)):
        super().__init__(lifetime=1.4)
        self.text = text
        self.pos = pygame.Vector2(pos)
        self.color = color

    def update(self, dt: float, world: World) -> None:
        super().update(dt, world)
        self.pos.y -= 40 * dt

    def draw(self, surface: pygame.Surface, camera: Camera) -> None:
        image = art.text(self.text, 40, self.color)
        x, y = camera.apply_point(self.pos)
        _draw_centered(surface, image, x, y)


def _draw_centered(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> None:
    surface.blit(image, image.get_rect(center=(round(x), round(y))))
