"""Screens of the game. Only one scene is active at a time.

    TitleScene -> HeroSelectScene -> PlayScene -> VictoryScene -> PlayScene (next level)
                                      |   ^          (after the last level:
                         pause button v   | resume    EndingScene -> TitleScene)
                                   PauseScene
                  out of lives -> GameOverScene (story) or EndlessOverScene

Title, controls, pause and game over live in menus.py, the ending in
ending.py. The level order lives in campaign.py.

A scene has three methods. Game.run() calls them every frame:
    handle_key(key)       a key was pressed (for debug keys like F1)
    update(dt, inputs)    advance the scene; return a new Scene to switch.
                          `inputs` is the InputManager: `inputs.any` for
                          menus, `inputs.state_for(device)` per player.
    draw(surface)

Players: whoever presses jump on hero select joins, with whatever they
pressed it on (half the keyboard or a gamepad). That device stays theirs
until they go back to the title screen.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import pygame

from polycule_panic import art, audio, backdrop, save, settings, upgrades, waves
from polycule_panic.campaign import LEVELS, LevelInfo, level_info, next_level, unlocked_levels
from polycule_panic.entities.enemy import draw_heart
from polycule_panic.entities.pickups import draw_envelope
from polycule_panic.heroes import HEROES, HeroDef
from polycule_panic.input import ARROWS_NAMES, ActionState, InputDevice, InputManager, KeyboardDevice, confirmed
from polycule_panic.level import load_level
from polycule_panic.menus import DIM, GameOverScene, Menu, PauseScene, TitleScene
from polycule_panic.world import Bookmark, World

FIRST_LEVEL = LEVELS[0].file

# One colour per player, for name tags and HUD panels.
PLAYER_COLORS = [(255, 120, 150), (110, 180, 255), (140, 220, 120), (255, 200, 90)]

MEDAL_COLOR = (255, 120, 150)
# The most impressive one that fits is shown under the combo counter.
COMBO_WORDS = ((40, "SOULMATES!"), (25, "Head over heels!"), (15, "Lovestruck!"), (8, "Smitten!"), (0, "Flirting"))


@dataclass
class Player:
    device: InputDevice | None   # None = whole keyboard (handy for tests)
    hero_def: HeroDef


class Scene:
    def handle_key(self, key: int) -> Scene | None:
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        return None

    def draw(self, surface: pygame.Surface) -> None:
        pass


@dataclass
class _Slot:
    """A player in the hero select lobby."""

    device: InputDevice
    cursor: int          # which hero card they are pointing at
    locked: bool = False


class HeroSelectScene(Scene):
    """Up to four players join and each picks a different hero.

    Once a level is beaten, anyone can press up/down to start from any
    level reached so far. `level` is where the cursor starts (the level
    you were on, when you come here from the pause menu).
    """

    def __init__(self, inputs: InputManager, party: list[Player] | None = None, level: str | None = None, endless: bool = False):
        self.inputs = inputs
        self.endless = endless   # choosing a team for Endless Panic, not the story
        self.slots: list[_Slot] = []
        self.levels = [level_info(waves.LEVEL)] if endless else unlocked_levels(save.progress().cleared)
        files = [info.file for info in self.levels]
        self.level_index = files.index(level) if level in files else 0
        audio.play_music("title")
        for player in party or []:
            device = player.device
            if device is None or device is inputs.solo_keyboard:
                device = inputs.arrows
            self.slots.append(_Slot(device, HEROES.index(player.hero_def)))

    def _taken(self, hero_index: int, by: _Slot | None = None) -> bool:
        return any(s.locked and s.cursor == hero_index and s is not by for s in self.slots)

    def _free_hero(self) -> int:
        for i in range(len(HEROES)):
            if not self._taken(i):
                return i
        return 0

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        self.slots = [s for s in self.slots if s.device.connected]
        had_players = bool(self.slots)
        start = False
        for device in inputs.devices:
            if not device.connected:
                continue
            actions = inputs.state_for(device)
            slot = next((s for s in self.slots if s.device is device), None)
            if slot is None:
                if confirmed(actions) and len(self.slots) < settings.MAX_PLAYERS:
                    self.slots.append(_Slot(device, self._free_hero()))
                    audio.play("player_join")
                continue
            if len(self.levels) > 1 and actions.pressed & {"up", "down"}:
                step = -1 if "up" in actions.pressed else 1
                self.level_index = (self.level_index + step) % len(self.levels)
                audio.play("menu_move")
            if not slot.locked:
                if "left" in actions.pressed:
                    slot.cursor = (slot.cursor - 1) % len(HEROES)
                    audio.play("menu_move")
                if "right" in actions.pressed:
                    slot.cursor = (slot.cursor + 1) % len(HEROES)
                    audio.play("menu_move")
                if "back" in actions.pressed:
                    self.slots.remove(slot)
                    audio.play("menu_back")
                elif confirmed(actions) and not self._taken(slot.cursor, slot):
                    slot.locked = True
                    audio.play("menu_select")
            elif "back" in actions.pressed:
                slot.locked = False
                audio.play("menu_back")
            elif confirmed(actions) or ("pause" in actions.pressed and "back" not in actions.pressed):
                start = True

        if not had_players and "back" in inputs.any.pressed:
            return TitleScene()
        if start and self.slots and all(s.locked for s in self.slots):
            party = [Player(s.device, HEROES[s.cursor]) for s in self.slots]
            return PlayScene(party, self.levels[self.level_index].file)
        return None

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        w = settings.SCREEN_WIDTH
        heading = "Endless Panic: choose your heroes" if self.endless else "Choose your heroes"
        _center(surface, art.text(heading, 56, settings.TEXT_COLOR), w // 2, 50)

        card_w, gap = 190, 30
        start_x = (w - (card_w * len(HEROES) + gap * (len(HEROES) - 1))) // 2
        for i, hero in enumerate(HEROES):
            card = pygame.Rect(start_x + i * (card_w + gap), 110, card_w, 280)
            pointing = [n for n, s in enumerate(self.slots) if s.cursor == i]
            locked_by = next((n for n, s in enumerate(self.slots) if s.cursor == i and s.locked), None)
            border = PLAYER_COLORS[pointing[0]] if pointing else (80, 80, 90)
            pygame.draw.rect(surface, (48, 54, 66) if locked_by is None else (62, 58, 76), card, border_radius=10)
            pygame.draw.rect(surface, border, card, 3, border_radius=10)
            sprite = art.get_sprite(hero.key, (hero.size[0] * 2, hero.size[1] * 2), hero.color, hero.name[0])
            _center(surface, sprite, card.centerx, card.top + 70)
            lines = [
                (hero.name, 32, settings.TEXT_COLOR),
                (hero.make_weapon().name, 22, settings.TEXT_COLOR),
                (f"HP {hero.max_hp}", 20, settings.TEXT_COLOR),
                (f"Super: {hero.superpower}", 20, (255, 225, 140)),
            ]
            for j, (line, size, color) in enumerate(lines):
                _center(surface, art.text(line, size, color), card.centerx, card.top + 150 + j * 24)
            for j, line in enumerate(_wrap(hero.superpower_text, 22)):
                _center(surface, art.text(line, 18, (190, 190, 200)), card.centerx, card.top + 248 + j * 18)
            # Player tags above the card: "P1", "P2"... filled in once locked.
            for k, n in enumerate(pointing):
                tag = pygame.Rect(0, 0, 40, 22)
                tag.center = (card.centerx + (k - (len(pointing) - 1) / 2) * 44, card.top - 4)
                color = PLAYER_COLORS[n]
                if self.slots[n].locked:
                    pygame.draw.rect(surface, color, tag, border_radius=6)
                    _center(surface, art.text(f"P{n + 1}", 20, (20, 20, 30)), *tag.center)
                else:
                    pygame.draw.rect(surface, (34, 40, 49), tag, border_radius=6)
                    pygame.draw.rect(surface, color, tag, 2, border_radius=6)
                    _center(surface, art.text(f"P{n + 1}", 20, color), *tag.center)

        # One status box per player slot along the bottom.
        box_w = 220
        for n in range(settings.MAX_PLAYERS):
            box = pygame.Rect(12 + n * (box_w + 12), 410, box_w, 64)
            pygame.draw.rect(surface, (44, 48, 58), box, border_radius=8)
            if n < len(self.slots):
                slot = self.slots[n]
                color = PLAYER_COLORS[n]
                pygame.draw.rect(surface, color, box, 2, border_radius=8)
                status = f"{HEROES[slot.cursor].name}  READY" if slot.locked else "choosing..."
                _center(surface, art.text(f"P{n + 1}  {status}", 24, color), box.centerx, box.top + 20)
                _center(surface, art.text(slot.device.name, 18, DIM), box.centerx, box.top + 44)
            else:
                _center(surface, art.text(f"P{n + 1}", 24, (110, 110, 120)), box.centerx, box.top + 20)
                _center(surface, art.text("Press jump to join", 18, (110, 110, 120)), box.centerx, box.top + 44)

        if not self.slots:
            hint = "Press Z (arrows), J (WASD) or A on a gamepad to join"
        elif all(s.locked for s in self.slots):
            hint = "Everyone ready! Press jump again or Start to begin"
        else:
            hint = "Left/Right to choose, jump to lock in, back to undo"
        _center(surface, art.text(hint, 24, (230, 230, 240)), w // 2, 500)
        if self.endless:
            best = save.progress().endless_best
            records = "   ".join(f"{n}P: {best[str(n)]} waves" for n in range(1, 5) if str(n) in best)
            line = f"Best so far   {records}" if records else "How many waves can you last?"
            _center(surface, art.text(line, 22, (255, 225, 140)), w // 2, 526)
        elif len(self.levels) > 1:
            level = self.levels[self.level_index]
            line = f"Start at:  < {level.name} >   (up/down)"
            label = art.text(line, 22, (255, 225, 140))
            _center(surface, label, w // 2, 526)
            _draw_medals(surface, w // 2 + label.get_width() // 2 + 26, 524, save.progress().medals.get(level.file, []), 7)
        else:
            _center(surface, art.text("Up to 4 players: 2 on the keyboard + gamepads", 18, DIM), w // 2, 526)


class PlayScene(Scene):
    INTRO_TIME = 2.8   # seconds the level's name shows at the start

    def __init__(self, party: list[Player] | HeroDef, level_name: str = FIRST_LEVEL, bookmark: Bookmark | None = None):
        if isinstance(party, HeroDef):  # one hero, whole keyboard
            party = [Player(None, party)]
        self.party = party
        self.level_name = level_name
        self.info = level_info(level_name)
        # Each hero goes in with the upgrades bought for them (upgrades.py).
        self.endless = level_name == waves.LEVEL
        device = party[0].device
        names = device.button_names if device is not None else ARROWS_NAMES
        self.world = World(
            load_level(level_name),
            [upgrades.apply(p.hero_def) for p in party],
            self.info.theme,
            signs=tuple(sign.format(**names) for sign in self.info.signs),
            owned_notes=set(save.progress().notes.get(level_name, [])),
            waves=waves.WaveDirector() if self.endless else None,
            bookmark=bookmark,
        )
        audio.play_music(level_name)  # music is named after the level
        self.intro_timer = self.INTRO_TIME if bookmark is None else 0.0
        self.shown_boss_hp = 0.0      # the pale part of the boss bar, catching up slowly
        self._waves_saved = 0         # endless: how much of this run is in the save already
        self._bosses_paid = 0
        self.banner_timer = 0.0  # shows the boss's name when the fight starts
        self.was_fighting = False
        # Alone on the keyboard? Then both keyboard layouts work for you.
        keyboard_players = [p for p in party if isinstance(p.device, KeyboardDevice)]
        self._solo_keyboard = len(keyboard_players) == 1
        self._paused_for: set[int] = set()  # unplugged pads we already paused for

    def _actions_for(self, player: Player, inputs: InputManager) -> ActionState:
        device = player.device
        if device is None or (self._solo_keyboard and isinstance(device, KeyboardDevice)):
            device = inputs.solo_keyboard
        return inputs.state_for(device)

    def handle_key(self, key: int) -> Scene | None:
        if key == pygame.K_F1:
            self.world.show_debug = not self.world.show_debug
        if key == pygame.K_F2:
            # Skip to the next level (handy for testing later levels).
            if self.endless:
                self.world.waves.skip_wave(self.world)
                return None
            following = next_level(self.level_name) or LEVELS[0]
            return PlayScene(self.party, following.file)
        if len(self.party) == 1:  # debug keys, solo only
            if key == pygame.K_r:
                return PlayScene(self.party, self.level_name)
            # 1-4: swap hero on the spot (handy for testing all four)
            if pygame.K_1 <= key < pygame.K_1 + len(HEROES):
                hero_def = HEROES[key - pygame.K_1]
                self.world.swap_hero(upgrades.apply(hero_def))
                self.party[0] = Player(self.party[0].device, hero_def)
        return None

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        actions = [self._actions_for(p, inputs) for p in self.party]
        # Anyone can pause (Esc works even in a gamepad-only game), and the
        # game pauses by itself when a player's gamepad comes unplugged.
        if any("pause" in a.pressed for a in actions) or "pause" in inputs.any.pressed:
            return PauseScene(self)
        unplugged = {id(p.device) for p in self.party if p.device is not None and not p.device.connected}
        if unplugged - self._paused_for:
            self._paused_for = unplugged
            return PauseScene(self, reason="A gamepad was unplugged. Plug it back in to keep playing.")
        self._paused_for = unplugged
        self.world.update(dt, actions)
        if self.world.boss_fight and not self.was_fighting:
            self.banner_timer = 2.5
        self.was_fighting = self.world.boss_fight
        self.banner_timer = max(0.0, self.banner_timer - dt)
        self.intro_timer = max(0.0, self.intro_timer - dt)
        self._update_boss_bar(dt)
        if self.endless:
            self._save_endless_run()
            if self.world.game_over:
                return EndlessOverScene(self.world, self.party)
        if self.world.game_over:
            bookmark = self.world.bookmark() if self.world.reached_checkpoints else None
            return GameOverScene(self.party, self.level_name, self.world.falls, bookmark)
        if self.world.won:
            return VictoryScene(self.world, self.info, self.party)
        return None

    def _update_boss_bar(self, dt: float) -> None:
        """The pale part of the bar waits, then drains, so big hits look big."""
        hp = self.world.boss.hp if self.world.boss is not None else 0
        if hp > self.shown_boss_hp:
            self.shown_boss_hp = hp
        self.shown_boss_hp += (hp - self.shown_boss_hp) * min(1.0, 3 * dt)

    def _save_endless_run(self) -> None:
        """Endless runs are saved as they go, so quitting never loses a record."""
        director, progress = self.world.waves, save.progress()
        changed = False
        while self._bosses_paid < director.bosses_beaten:
            self._bosses_paid += 1
            progress.letters += upgrades.LETTERS_PER_ENDLESS_BOSS
            changed = True
        players = str(len(self.party))
        if director.waves_survived > self._waves_saved:
            self._waves_saved = director.waves_survived
            if self._waves_saved > progress.endless_best.get(players, 0):
                progress.endless_best[players] = self._waves_saved
                changed = True
        if changed:
            save.write()

    def draw(self, surface: pygame.Surface) -> None:
        self.world.draw(surface)
        if len(self.party) > 1:  # "P2" over each head, so players find themselves
            for n, hero in enumerate(self.world.heroes):
                if n not in self.world.out:
                    head = self.world.camera.apply(hero.rect).midtop
                    _center(surface, art.text(f"P{n + 1}", 18, PLAYER_COLORS[n]), head[0], head[1] - 12)
        self._draw_hud(surface)

    def _draw_hud(self, surface: pygame.Surface) -> None:
        world = self.world
        for n, hero in enumerate(world.heroes):
            self._draw_player_panel(surface, n, hero, out=n in world.out)

        right, y = settings.SCREEN_WIDTH - 16, 96 if len(world.heroes) == 4 else 12
        lives = art.text(f"Lives x{world.lives}", 24, (255, 150, 170))
        surface.blit(lives, lives.get_rect(topright=(right, y)))
        for i in range(len(world.level.notes)):  # one envelope per stray letter
            box = pygame.Rect(right - (len(world.level.notes) - i) * 26 + 4, y + 26, 22, 15)
            if i in world.notes_found:
                draw_envelope(surface, box)
            else:
                pygame.draw.rect(surface, (110, 110, 125), box, 1, border_radius=3)
        self._draw_combo(surface, right, y + 58)
        if self.endless:
            self._draw_wave_count(surface)

        if world.boss is not None and world.boss_fight:
            self._draw_boss_bar(surface, world.boss)

        help_text = "Pause: Esc / Enter / Start   Mute: M"
        if world.show_debug:  # the testing keys, only once F1 is on
            help_text += "   Hitboxes: F1   Next level: F2"
            if len(self.party) == 1:
                help_text += "   Swap hero: 1-4   Restart: R"
        surface.blit(art.text(help_text, 20, (170, 170, 180)), (16, settings.SCREEN_HEIGHT - 24))

        if self.intro_timer > 0:
            self._draw_level_intro(surface)
        if self.banner_timer > 0 and world.boss is not None:
            boss = world.boss
            _center(surface, art.text(boss.NAME.upper(), 72, boss.BANNER_COLOR), settings.SCREEN_WIDTH // 2, 180)
            _center(surface, art.text(boss.SUBTITLE, 32, settings.TEXT_COLOR), settings.SCREEN_WIDTH // 2, 230)
        if world.boss_defeated and world.boss is not None:
            for i, line in enumerate(world.boss.DEFEAT_LINES):
                _center(surface, art.text(line, 32, (255, 230, 140)), settings.SCREEN_WIDTH // 2, 200 + i * 36)

    def _draw_level_intro(self, surface: pygame.Surface) -> None:
        """The level's name and tagline slide in at the start, then fade."""
        age = self.INTRO_TIME - self.intro_timer
        slide = round(60 * max(0.0, 1 - age / 0.35) ** 2)
        alpha = round(255 * min(1.0, self.intro_timer / 0.5))
        lines = ((self.info.name, 60, (255, 225, 140), 190), (self.info.intro, 28, settings.TEXT_COLOR, 236))
        for i, (line, size, color, y) in enumerate(lines):
            image = art.text(line, size, color).copy()
            image.set_alpha(alpha)
            _center(surface, image, settings.SCREEN_WIDTH // 2 + (slide if i else -slide), y)

    def _draw_combo(self, surface: pygame.Surface, right: int, y: int) -> None:
        combo = self.world.combo
        if combo < 3:
            return
        word = next(word for least, word in COMBO_WORDS if combo >= least)
        color = (255, 225, 140) if combo >= 10 else (230, 220, 235)
        # The number is a little bigger right after each hit.
        fresh = self.world.combo_timer > settings.COMBO_TIME - 0.08
        number = art.text(f"{combo} hits", 38 if fresh else 34, color)
        surface.blit(number, number.get_rect(topright=(right, y)))
        label = art.text(word, 22, color)
        surface.blit(label, label.get_rect(topright=(right, y + 26)))
        left = round(80 * max(0.0, self.world.combo_timer) / settings.COMBO_TIME)
        pygame.draw.rect(surface, color, (right - left, y + 44, left, 3))

    def _draw_wave_count(self, surface: pygame.Surface) -> None:
        director = self.world.waves
        x = settings.SCREEN_WIDTH // 2
        if len(self.party) > 2:  # four player panels fill the top
            y = 104
        else:
            y = 26
        if director.wave:
            _center(surface, art.text(f"Wave {director.wave}", 34, settings.TEXT_COLOR), x, y)
        if director.state == "rest" and self.intro_timer <= 0:
            coming = director.wave + 1
            boss = coming % waves.BOSS_EVERY == 0
            _center(surface, art.text("Breathe." if director.wave else "Get ready!", 44, (170, 230, 200)), x, 180)
            line = f"Wave {coming}: something familiar is coming..." if boss else f"Wave {coming} in {max(1, math.ceil(director.timer))}"
            _center(surface, art.text(line, 28, settings.TEXT_COLOR), x, 216)

    def _draw_player_panel(self, surface: pygame.Surface, n: int, hero, out: bool) -> None:
        """Name, health and superpower meter for one player, along the top."""
        d = hero.hero_def
        x, y = 16 + n * 236, 10
        tag_color = PLAYER_COLORS[n] if len(self.party) > 1 else settings.TEXT_COLOR
        name = f"P{n + 1} {d.name}" if len(self.party) > 1 else f"{d.name}, {d.title}"
        surface.blit(art.text(name, 24, tag_color if not out else (110, 110, 120)), (x, y))
        if out:
            surface.blit(art.text("out of lives", 20, (150, 150, 160)), (x, y + 28))
            return
        for i in range(d.max_hp):
            color = d.color if i < hero.hp else (70, 70, 80)
            pygame.draw.rect(surface, color, (x + i * 22, y + 28, 18, 18), border_radius=4)

        bar = pygame.Rect(x, y + 54, 96, 10)
        pygame.draw.rect(surface, (50, 50, 60), bar, border_radius=4)
        fill = bar.copy()
        fill.width = round(bar.width * hero.special_meter)
        ready = hero.special_ready
        pygame.draw.rect(surface, (255, 225, 120) if ready else (200, 170, 90), fill, border_radius=4)
        label = "SUPER READY!" if ready else d.superpower
        surface.blit(art.text(label, 18, (255, 230, 150) if ready else (180, 180, 190)), (bar.right + 8, bar.y - 3))

    def _draw_boss_bar(self, surface: pygame.Surface, boss) -> None:
        w = 420
        bar = pygame.Rect((settings.SCREEN_WIDTH - w) // 2, settings.SCREEN_HEIGHT - 70, w, 16)
        pygame.draw.rect(surface, (40, 40, 50), bar.inflate(6, 6), border_radius=6)
        fill = bar.copy()
        fill.width = round(w * max(0.0, min(1.0, self.shown_boss_hp / boss.MAX_HP)))
        pygame.draw.rect(surface, (240, 230, 220), fill, border_radius=4)
        fill.width = round(w * max(0, boss.hp) / boss.MAX_HP)
        pygame.draw.rect(surface, boss.BAR_COLOR, fill, border_radius=4)
        _center(surface, art.text(boss.NAME, 22, settings.TEXT_COLOR), bar.centerx, bar.top - 14)


class VictoryScene(Scene):
    def __init__(self, world: World, info: LevelInfo, party: list[Player] | None = None):
        self.info = info
        self.next = next_level(info.file)
        self.party = party or [Player(None, h.hero_def) for h in world.heroes]
        self.time = world.time
        self.falls = world.falls
        self.wait = 0.8  # ignore button mashing from the fight for a moment
        audio.play_music("victory")
        self.best_combo = world.best_combo
        # Pay out love letters and medals for the clear, and save right away.
        self.report = upgrades.record_clear(
            info.file, falls=self.falls, time=self.time, par_time=info.par_time,
            notes_found=world.notes_found, notes_total=len(world.level.notes),
        )
        self.letters_earned = self.report.letters
        save.write()

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        from polycule_panic.upgrade_screen import UpgradeScene

        self.wait -= dt
        if self.wait <= 0 and "special" in inputs.any.pressed:
            audio.play("menu_select")
            self.wait = 0.3  # so the press that closes the shop doesn't also continue
            return UpgradeScene(back_to=self)
        if self.wait <= 0 and confirmed(inputs.any):
            audio.play("menu_select")
            if self.next is not None:
                return PlayScene(self.party, self.next.file)
            from polycule_panic.ending import EndingScene

            return EndingScene()
        return None

    def _draw_medal_row(self, surface: pygame.Surface) -> None:
        for i, (key, (name, how)) in enumerate(upgrades.MEDALS.items()):
            x = settings.SCREEN_WIDTH // 2 + (i - 1) * 230
            won = key in self.report.medals
            draw_heart(surface, (x, 270), 18, MEDAL_COLOR if won else (74, 70, 84))
            title = f"{name}  NEW!" if key in self.report.new_medals else name
            _center(surface, art.text(title, 26, MEDAL_COLOR if won else DIM), x, 310)
            if key == "swift":
                how = f"under {_clock(self.info.par_time)}"
            _center(surface, art.text(how, 20, DIM), x, 332)

    def draw(self, surface: pygame.Surface) -> None:
        theme = self.info.theme
        backdrop.draw(surface, theme.backdrop, theme.background, 0)
        w = settings.SCREEN_WIDTH
        _center(surface, art.text(self.info.win_line, 56, (255, 230, 140)), w // 2, 80)
        names = ", ".join(p.hero_def.name for p in self.party)
        lines = [
            f"{'Heroes' if len(self.party) > 1 else 'Hero'}: {names}",
            f"Time: {_clock(self.time)}" + ("   New best!" if self.report.new_best_time else ""),
            f"Falls: {self.falls}      Best combo: {self.best_combo}",
        ]
        for i, line in enumerate(lines):
            _center(surface, art.text(line, 30, settings.TEXT_COLOR), w // 2, 140 + i * 36)
        self._draw_medal_row(surface)
        letters = f"+{self.letters_earned} love letters  (you have {save.progress().letters})"
        _center(surface, art.text(letters, 30, (255, 150, 170)), w // 2, 380)
        _center(surface, art.text("Press superpower (C / L / Y) to spend them on upgrades", 22, (180, 180, 190)), w // 2, 420)
        if self.next is not None:
            prompt = f"Press jump: on to {self.next.name}"
        else:
            prompt = "You beat every level! Press jump for the ending"
        _center(surface, art.text(prompt, 24, (180, 180, 190)), w // 2, 470)


class EndlessOverScene(Scene):
    """The end of an Endless Panic run: how far you got, and one more go?"""

    def __init__(self, world: World, party: list[Player]):
        self.party = party
        self.waves = world.waves.waves_survived
        self.bosses = world.waves.bosses_beaten
        self.best_combo = world.best_combo
        self.time = world.time
        self.record = self.waves > 0 and self.waves >= save.progress().endless_best.get(str(len(party)), 0)
        self.menu = Menu(["One more go", "Change heroes", "Title screen"])
        self.wait = 0.8  # ignore button mashing from the fight for a moment
        audio.play("game_over")
        audio.stop_music(fade_ms=1000)

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        self.wait -= dt
        if self.wait > 0:
            return None
        choice = self.menu.update(inputs.any)
        if choice == "One more go":
            return PlayScene(self.party, waves.LEVEL)
        if choice == "Change heroes":
            return HeroSelectScene(inputs, self.party, endless=True)
        if choice == "Title screen":
            return TitleScene()
        return None

    def draw(self, surface: pygame.Surface) -> None:
        theme = level_info(waves.LEVEL).theme
        backdrop.draw(surface, theme.backdrop, theme.background, 0)
        w = settings.SCREEN_WIDTH
        _center(surface, art.text(f"{self.waves} wave{'s' if self.waves != 1 else ''} survived", 72, (255, 225, 140)), w // 2, 110)
        best = save.progress().endless_best.get(str(len(self.party)), 0)
        line = "That's your best run yet!" if self.record else f"Your best with {len(self.party)}: {best}"
        _center(surface, art.text(line, 30, (255, 150, 170)), w // 2, 170)
        stats = f"Time: {_clock(self.time)}     Bosses beaten: {self.bosses}     Best combo: {self.best_combo}"
        _center(surface, art.text(stats, 28, settings.TEXT_COLOR), w // 2, 220)
        if self.bosses:
            earned = self.bosses * upgrades.LETTERS_PER_ENDLESS_BOSS
            _center(surface, art.text(f"+{earned} love letter{'s' if earned != 1 else ''}", 28, (255, 150, 170)), w // 2, 258)
        self.menu.draw(surface, w // 2, 330)


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def _draw_medals(surface: pygame.Surface, x: int, y: int, won: list[str], size: int) -> None:
    """Three little hearts, filled in for the medals already won."""
    for i, key in enumerate(upgrades.MEDALS):
        draw_heart(surface, (x + i * (size * 2 + 8), y), size, MEDAL_COLOR if key in won else (80, 80, 92))


def _center(surface: pygame.Surface, image: pygame.Surface, x: int, y: int) -> None:
    surface.blit(image, image.get_rect(center=(x, y)))


def _wrap(message: str, width: int) -> list[str]:
    """Split a sentence into lines of at most `width` characters."""
    lines, line = [], ""
    for word in message.split():
        if line and len(line) + 1 + len(word) > width:
            lines.append(line)
            line = word
        else:
            line = f"{line} {word}".strip()
    return lines + [line] if line else lines
