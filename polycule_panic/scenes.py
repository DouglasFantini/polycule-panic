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
pressed it on (half the keyboard, a gamepad or the touch screen). That device stays theirs
until they go back to the title screen.
"""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from polycule_panic import art, audio, backdrop, save, settings, upgrades, waves
from polycule_panic.campaign import LEVELS, LevelInfo, level_info, levels, next_level, unlocked_levels
from polycule_panic.entities.enemy import draw_heart
from polycule_panic.heroes import HEROES, HeroDef
from polycule_panic.hud import PLAYER_COLORS, Hud
from polycule_panic.input import ARROWS_NAMES, WASD_NAMES, ActionState, InputDevice, InputManager, KeyboardDevice, TouchDevice, confirmed
from polycule_panic.level import load_level
from polycule_panic.menus import GameOverScene, PauseScene, TitleScene
from polycule_panic.ui import DIM, DISABLED, HIGHLIGHT, LOVE, PICK, READY, TEXT, Footer, Menu, keycap, wrap
from polycule_panic.ui import center as _center
from polycule_panic.world import Bookmark, World

FIRST_LEVEL = LEVELS[0].file

MEDAL_COLOR = (255, 120, 150)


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
    you were on, when you come here from the pause menu). Without it, the
    cursor starts at the first level you haven't beaten yet.

    The mouse plays along as the first keyboard player: click a hero to
    join and pick them, then click Start. A finger does the same, but as
    its own player, who then gets the on-screen buttons.
    """

    CARD = (214, 298)

    def __init__(self, inputs: InputManager, party: list[Player] | None = None, level: str | None = None,
                 endless: bool = False, expanded: bool = False):
        self.inputs = inputs
        self.endless = endless   # choosing a team for Endless Panic, not the story
        self.expanded = expanded  # which mode, see campaign.py
        self.slots: list[_Slot] = []
        self.levels = [level_info(waves.LEVEL)] if endless else unlocked_levels(save.progress().cleared, expanded)
        files = [info.file for info in self.levels]
        new = next((i for i, f in enumerate(files) if not save.progress().cleared.get(f)), 0)
        self.level_index = files.index(level) if level in files else new
        self.footer = Footer()
        self.card_rects = [pygame.Rect(28 + i * 230, 106, *self.CARD) for i in range(len(HEROES))]
        self.level_rects: dict[int, pygame.Rect] = {}   # step (-1, +1) -> its arrow on screen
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

    def _lock(self, slot: _Slot) -> None:
        slot.locked = not self._taken(slot.cursor, slot)
        audio.play("menu_select" if slot.locked else "menu_denied")

    def _actions_for(self, device: InputDevice, inputs: InputManager) -> ActionState:
        """With one player on the keyboard, the arrow keys and WASD both move
        their cursor. (Jump on the unused side still adds a second player.)"""
        actions = inputs.state_for(device)
        on_keyboard = [s.device for s in self.slots if isinstance(s.device, KeyboardDevice)]
        if on_keyboard == [device]:
            other = inputs.wasd if device is inputs.arrows else inputs.arrows
            extra = inputs.state_for(other).pressed & {"left", "right", "up", "down"}
            return ActionState(actions.held, actions.pressed | extra, actions.released)
        return actions

    def _use_mouse(self, inputs: InputManager) -> None:
        touching = inputs.last_device is inputs.touch
        kind = TouchDevice if touching else KeyboardDevice
        slot = next((s for s in self.slots if isinstance(s.device, kind)), None)
        newcomer = inputs.touch if touching else inputs.arrows
        self.footer.update(inputs, slot.device if slot else self.slots[0].device if self.slots else newcomer)
        for step, rect in self.level_rects.items():
            if inputs.pointer.clicked_on(rect):
                self._change_level(step)
        for i, card in enumerate(self.card_rects):
            if not inputs.pointer.clicked_on(card):
                continue
            if slot is None:
                if len(self.slots) >= settings.MAX_PLAYERS:
                    return
                slot = _Slot(newcomer, i)
                self.slots.append(slot)
                audio.play("player_join")
            slot.cursor = i
            self._lock(slot)

    def _change_level(self, step: int) -> None:
        self.level_index = (self.level_index + step) % len(self.levels)
        audio.play("menu_move")

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        self.slots = [s for s in self.slots if s.device.connected]
        self._use_mouse(inputs)
        had_players = bool(self.slots)
        start = False
        for device in inputs.devices:
            if not device.connected:
                continue
            actions = self._actions_for(device, inputs)
            slot = next((s for s in self.slots if s.device is device), None)
            if slot is None:
                if confirmed(actions) and len(self.slots) < settings.MAX_PLAYERS:
                    self.slots.append(_Slot(device, self._free_hero()))
                    audio.play("player_join")
                continue
            if len(self.levels) > 1 and actions.pressed & {"up", "down"}:
                self._change_level(-1 if "up" in actions.pressed else 1)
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
                elif confirmed(actions):
                    self._lock(slot)
            elif "back" in actions.pressed:
                slot.locked = False
                audio.play("menu_back")
            elif confirmed(actions) or ("pause" in actions.pressed and "back" not in actions.pressed):
                start = True

        if not had_players and "back" in inputs.any.pressed:
            audio.play("menu_back")
            return TitleScene("Endless Panic" if self.endless else "Play")
        if start and self.slots and all(s.locked for s in self.slots):
            party = [Player(s.device, HEROES[s.cursor]) for s in self.slots]
            return PlayScene(party, self.levels[self.level_index].file, expanded=self.expanded)
        return None

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        _center(surface, art.text("Choose your heroes", 44, TEXT), settings.SCREEN_WIDTH // 2, 28)
        self._draw_level_choice(surface)
        for i in range(len(HEROES)):
            self._draw_card(surface, i)
        for n in range(settings.MAX_PLAYERS):
            self._draw_slot(surface, n)
        self._draw_prompts(surface)

    def _draw_level_choice(self, surface: pygame.Surface) -> None:
        """Where you are about to go, right under the heading."""
        x, y = settings.SCREEN_WIDTH // 2, 66
        progress = save.progress()
        self.level_rects = {}
        if self.endless:
            best = progress.endless_records(self.expanded)
            name = "Expanded Endless Panic" if self.expanded else "Endless Panic"
            records = "   ".join(f"{n}P: {best[str(n)]} waves" for n in range(1, 5) if str(n) in best)
            line = f"{name}, best so far   {records}" if records else f"{name}: how many waves can you last?"
            _center(surface, art.text(line, 26, HIGHLIGHT), x, y)
            return
        level = self.levels[self.level_index]
        number = next((i for i, info in enumerate(levels(self.expanded), 1) if info.file == level.file), 1)
        label = art.text(f"{'Expanded level' if self.expanded else 'Level'} {number}: {level.name}", 28, HIGHLIGHT)
        medals_w = 92
        left = x - (label.get_width() + medals_w) // 2
        surface.blit(label, label.get_rect(midleft=(left, y)))
        _draw_medals(surface, left + label.get_width() + 30, y - 2, progress.medals.get(level.file, []), 8)
        if len(self.levels) > 1:
            names = self.footer.names
            for step, name, at in ((-1, names["up"], left - 28), (1, names["down"], left + label.get_width() + medals_w + 28)):
                cap = keycap(name)
                self.level_rects[step] = surface.blit(cap, cap.get_rect(center=(at, y))).inflate(36, 28)

    def _draw_card(self, surface: pygame.Surface, i: int) -> None:
        hero, card = HEROES[i], self.card_rects[i]
        pointing = [n for n, s in enumerate(self.slots) if s.cursor == i]
        locked = self._taken(i)
        pygame.draw.rect(surface, (62, 58, 76) if locked else (48, 54, 66), card, border_radius=10)
        border = PLAYER_COLORS[pointing[0]] if pointing else (80, 80, 90)
        pygame.draw.rect(surface, border, card, 4 if pointing else 2, border_radius=10)
        sprite = art.get_sprite(hero.key, (hero.size[0] * 2, hero.size[1] * 2), hero.color, hero.name[0])
        _center(surface, sprite, card.centerx, card.top + 60)

        x, y = card.centerx, card.top + 122
        _center(surface, art.text(hero.name, 32, TEXT), x, y)
        for k in range(hero.max_hp):
            draw_heart(surface, (round(x + (k - (hero.max_hp - 1) / 2) * 20), y + 21), 6, LOVE)
        _center(surface, art.text(hero.make_weapon().name, 24, TEXT), x, y + 46)
        for j, line in enumerate(wrap(hero.weapon_tip, 20, card.width - 20)):
            _center(surface, art.text(line, 20, DIM), x, y + 66 + j * 17)
        _center(surface, art.text(hero.superpower, 24, HIGHLIGHT), x, y + 112)
        for j, line in enumerate(wrap(hero.superpower_text, 20, card.width - 20)):
            _center(surface, art.text(line, 20, DIM), x, y + 132 + j * 17)

        # Player tags on the card's edge: "P1", "P2"... filled in once locked.
        for k, n in enumerate(pointing):
            tag = pygame.Rect(0, 0, 44, 24)
            tag.center = (round(card.centerx + (k - (len(pointing) - 1) / 2) * 50), card.top)
            color = PLAYER_COLORS[n]
            mine = self.slots[n].locked
            pygame.draw.rect(surface, color if mine else settings.BG_COLOR, tag, border_radius=6)
            pygame.draw.rect(surface, color, tag, 2, border_radius=6)
            _center(surface, art.text(f"P{n + 1}", 22, (20, 20, 30) if mine else color), *tag.center)

    def _draw_slot(self, surface: pygame.Surface, n: int) -> None:
        """One status box per player, under the cards."""
        box = pygame.Rect(self.card_rects[n].left, 414, self.CARD[0], 50)
        pygame.draw.rect(surface, (44, 48, 58), box, border_radius=8)
        if n >= len(self.slots):
            _center(surface, art.text(f"P{n + 1}: open", 22, DISABLED), *box.center)
            return
        slot, color = self.slots[n], PLAYER_COLORS[n]
        pygame.draw.rect(surface, color, box, 2, border_radius=8)
        name = HEROES[slot.cursor].name
        if slot.locked:
            status = f"{name}: ready!"
        elif self._taken(slot.cursor, slot):
            status = f"{name} is taken"
        else:
            status = "choosing..."
        _center(surface, art.text(f"P{n + 1}  {status}", 24, color), box.centerx, box.top + 17)
        _center(surface, art.text(slot.device.name, 20, DIM), box.centerx, box.top + 37)

    def _draw_prompts(self, surface: pygame.Surface) -> None:
        """What to press next. Changes as the team gets ready."""
        x, y = settings.SCREEN_WIDTH // 2, 484
        waiting = [f"P{n + 1}" for n, s in enumerate(self.slots) if not s.locked]
        if self.footer.touch and (waiting or not self.slots):
            self.footer.hints = ((("back",), "Undo" if self.slots else "Back"),)
            line = f"Waiting for {' and '.join(waiting)}" if len(self.slots) > len(waiting) > 0 else "Tap the hero you want to play"
            _center(surface, art.text(line, 26, HIGHLIGHT), x, y - 6)
        elif not self.slots:
            self.footer.hints = ((("confirm",), "Join"), (("back",), "Back"))
            _center(surface, art.text("Sharing the keyboard? Z joins with the arrow keys, J joins with WASD. Gamepads join with A.", 22, DIM), x, y)
        elif waiting:
            self.footer.hints = ((("left", "right"), "Choose"), (("confirm",), "Pick"), (("back",), "Undo"))
            if len(self.slots) > len(waiting):
                _center(surface, art.text(f"Waiting for {' and '.join(waiting)}", 24, HIGHLIGHT), x, y)
            else:
                _center(surface, art.text("More players? Z (arrow keys), J (WASD) or A (gamepad) to join", 22, DIM), x, y)
        else:
            self.footer.hints = ((("confirm",), "START!"), (("back",), "Undo"))
            _center(surface, art.text("Everyone is ready!", 28, READY), x, y - 6 if self.footer.touch else y)
        self.footer.draw(surface)


class PlayScene(Scene):
    INTRO_TIME = 2.8   # seconds the level's name shows at the start

    def __init__(self, party: list[Player] | HeroDef, level_name: str = FIRST_LEVEL,
                 bookmark: Bookmark | None = None, expanded: bool = False):
        if isinstance(party, HeroDef):  # one hero, whole keyboard
            party = [Player(None, party)]
        self.party = party
        self.expanded = expanded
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
            waves=waves.WaveDirector(expanded) if self.endless else None,
            bookmark=bookmark,
            expanded=expanded,
        )
        audio.play_music(level_name)  # music is named after the level
        self.intro_timer = self.INTRO_TIME if bookmark is None else 0.0
        self.hud = Hud(self)
        self._waves_saved = 0         # endless: how much of this run is in the save already
        self._bosses_paid = 0
        self.banner_timer = 0.0  # shows the boss's name when the fight starts
        self.was_fighting = False
        # Alone on the keyboard? Then both keyboard layouts work for you.
        keyboard_players = [p for p in party if isinstance(p.device, KeyboardDevice)]
        self._solo_keyboard = len(keyboard_players) == 1
        # Which half they are using, for the button prompts.
        self._keyboard_names = names if names in (ARROWS_NAMES, WASD_NAMES) else ARROWS_NAMES
        # The player on the touch screen, if any: the HUD draws buttons for them.
        self.touch_player = next((n for n, p in enumerate(party) if isinstance(p.device, TouchDevice)), None)
        self.touch = party[self.touch_player].device if self.touch_player is not None else None
        self.touch_held: set[str] = set()
        self._paused_for: set[int] = set()  # unplugged pads we already paused for

    def _actions_for(self, player: Player, inputs: InputManager) -> ActionState:
        device = player.device
        if device is None or (self._solo_keyboard and isinstance(device, KeyboardDevice)):
            device = inputs.solo_keyboard
        return inputs.state_for(device)

    def handle_key(self, key: int) -> Scene | None:
        if key == pygame.K_F1:
            self.world.show_debug = not self.world.show_debug
        # The other testing keys only work once F1 is on, so that nobody
        # restarts their level by brushing R while reaching for W, A, S or D.
        if not self.world.show_debug:
            return None
        if key == pygame.K_F2:
            # Skip to the next level (handy for testing later levels).
            if self.endless:
                self.world.waves.skip_wave(self.world)
                return None
            following = next_level(self.level_name, self.expanded) or LEVELS[0]
            return self._with_testing_keys(PlayScene(self.party, following.file, expanded=self.expanded))
        if len(self.party) == 1:  # debug keys, solo only
            if key == pygame.K_r:
                return self._with_testing_keys(PlayScene(self.party, self.level_name, expanded=self.expanded))
            # 1-4: swap hero on the spot (handy for testing all four)
            if pygame.K_1 <= key < pygame.K_1 + len(HEROES):
                hero_def = HEROES[key - pygame.K_1]
                self.world.swap_hero(upgrades.apply(hero_def))
                self.party[0] = Player(self.party[0].device, hero_def)
        return None

    @staticmethod
    def _with_testing_keys(play: PlayScene) -> PlayScene:
        play.world.show_debug = True
        return play

    def button_names(self, player: int) -> dict[str, str]:
        """What this player's buttons are called, for prompts on the HUD."""
        device = self.party[player].device
        if device is None or (self._solo_keyboard and isinstance(device, KeyboardDevice)):
            return self._keyboard_names
        return device.button_names

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        actions = [self._actions_for(p, inputs) for p in self.party]
        if self.touch_player is not None:
            self.touch_held = actions[self.touch_player].held
        if isinstance(inputs.last_device, KeyboardDevice):
            self._keyboard_names = inputs.last_device.button_names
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
            self.intro_timer = 0.0   # one headline at a time
        self.was_fighting = self.world.boss_fight
        self.banner_timer = max(0.0, self.banner_timer - dt)
        self.intro_timer = max(0.0, self.intro_timer - dt)
        self.hud.update(dt)
        if self.endless:
            self._save_endless_run()
            if self.world.game_over:
                return EndlessOverScene(self.world, self.party)
        if self.world.game_over:
            bookmark = self.world.bookmark() if self.world.reached_checkpoints else None
            return GameOverScene(self.party, self.level_name, self.world.falls, bookmark, self.expanded)
        if self.world.won:
            return VictoryScene(self.world, self.info, self.party)
        return None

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
            records = progress.endless_records(self.expanded)
            if self._waves_saved > records.get(players, 0):
                records[players] = self._waves_saved
                changed = True
        if changed:
            save.write()

    def draw(self, surface: pygame.Surface) -> None:
        self.world.draw(surface)
        self.hud.draw(surface)


class VictoryScene(Scene):
    def __init__(self, world: World, info: LevelInfo, party: list[Player] | None = None):
        self.info = info
        self.expanded = world.expanded
        self.next = next_level(info.file, self.expanded)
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
        self.go_on = f"Next: {self.next.name}" if self.next is not None else "See the ending"
        self.menu = Menu([self.go_on, "Upgrades", "Play this level again", "Title screen"])
        self.footer = Footer(*PICK, (("special",), "Upgrades"))

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        from polycule_panic.upgrade_screen import UpgradeScene

        self.wait -= dt
        if self.wait > 0:
            return None
        self.footer.update(inputs)
        choice = self.menu.update(inputs.any, inputs.pointer)
        if "special" in inputs.any.pressed:  # a shortcut
            audio.play("menu_select")
            choice = "Upgrades"
        if choice == "Upgrades":
            self.wait = 0.3  # so the press that closes the shop doesn't also continue
            return UpgradeScene(back_to=self)
        if choice == "Play this level again":
            return PlayScene(self.party, self.info.file, expanded=self.expanded)
        if choice == "Title screen":
            return TitleScene()
        if choice == self.go_on:
            if self.next is not None:
                return PlayScene(self.party, self.next.file, expanded=self.expanded)
            from polycule_panic.ending import EndingScene

            return EndingScene(self.expanded)
        return None

    def _draw_medal_row(self, surface: pygame.Surface, y: int) -> None:
        owned = save.progress().medals.get(self.info.file, [])
        for i, (key, (name, how)) in enumerate(upgrades.MEDALS.items()):
            x = settings.SCREEN_WIDTH // 2 + (i - 1) * 250
            won = key in self.report.medals
            draw_heart(surface, (x, y), 18, MEDAL_COLOR if won else (74, 70, 84))
            title = name
            if key in self.report.new_medals:
                title = f"{name}  NEW!"
            elif not won and key in owned:
                title = f"{name} (won before)"
            _center(surface, art.text(title, 26, MEDAL_COLOR if won else DIM), x, y + 38)
            if key == "swift":
                how = f"under {_clock(self.info.par_time)}"
            _center(surface, art.text(how, 22, DIM), x, y + 60)

    def draw(self, surface: pygame.Surface) -> None:
        theme = self.info.theme
        backdrop.draw(surface, theme.backdrop, theme.background, 0)
        w = settings.SCREEN_WIDTH
        _center(surface, art.text(self.info.win_line, 56, (255, 230, 140)), w // 2, 58)
        time = f"Time {_clock(self.time)}" + (" (new best!)" if self.report.new_best_time else "")
        _center(surface, art.text(f"{time}      Falls {self.falls}      Best combo {self.best_combo}", 28, TEXT), w // 2, 108)
        self._draw_medal_row(surface, 158)
        letters = f"+{self.letters_earned} love letters  (you have {save.progress().letters})"
        _center(surface, art.text(letters, 30, LOVE), w // 2, 266)
        self.menu.draw(surface, w // 2, 324, width=440)
        if upgrades.can_buy_something():
            row = self.menu.rects[1]
            label = art.text("New upgrade available!", 22, READY)
            surface.blit(label, label.get_rect(midleft=(row.right + 14, row.centery)))
        self.footer.draw(surface)


class EndlessOverScene(Scene):
    """The end of an Endless Panic run: how far you got, and one more go?"""

    def __init__(self, world: World, party: list[Player]):
        self.party = party
        self.expanded = world.expanded
        self.waves = world.waves.waves_survived
        self.bosses = world.waves.bosses_beaten
        self.best_combo = world.best_combo
        self.time = world.time
        self.record = self.waves > 0 and self.waves >= save.progress().endless_records(self.expanded).get(str(len(party)), 0)
        self.menu = Menu(["One more go", "Change heroes", "Title screen"])
        self.footer = Footer(*PICK)
        self.wait = 0.8  # ignore button mashing from the fight for a moment
        audio.play("game_over")
        audio.stop_music(fade_ms=1000)

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        self.wait -= dt
        if self.wait > 0:
            return None
        self.footer.update(inputs)
        choice = self.menu.update(inputs.any, inputs.pointer)
        if choice == "One more go":
            return PlayScene(self.party, waves.LEVEL, expanded=self.expanded)
        if choice == "Change heroes":
            return HeroSelectScene(inputs, self.party, endless=True, expanded=self.expanded)
        if choice == "Title screen":
            return TitleScene()
        return None

    def draw(self, surface: pygame.Surface) -> None:
        theme = level_info(waves.LEVEL).theme
        backdrop.draw(surface, theme.backdrop, theme.background, 0)
        w = settings.SCREEN_WIDTH
        _center(surface, art.text(f"{self.waves} wave{'s' if self.waves != 1 else ''} survived", 72, (255, 225, 140)), w // 2, 110)
        best = save.progress().endless_records(self.expanded).get(str(len(self.party)), 0)
        line = "That's your best run yet!" if self.record else f"Your best with {len(self.party)}: {best}"
        _center(surface, art.text(line, 30, (255, 150, 170)), w // 2, 170)
        stats = f"Time: {_clock(self.time)}     Bosses beaten: {self.bosses}     Best combo: {self.best_combo}"
        _center(surface, art.text(stats, 28, settings.TEXT_COLOR), w // 2, 220)
        if self.bosses:
            earned = self.bosses * upgrades.LETTERS_PER_ENDLESS_BOSS
            _center(surface, art.text(f"+{earned} love letter{'s' if earned != 1 else ''}", 28, (255, 150, 170)), w // 2, 258)
        self.menu.draw(surface, w // 2, 330, spacing=46)
        self.footer.draw(surface)


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def _draw_medals(surface: pygame.Surface, x: int, y: int, won: list[str], size: int) -> None:
    """Three little hearts, filled in for the medals already won."""
    for i, key in enumerate(upgrades.MEDALS):
        draw_heart(surface, (x + i * (size * 2 + 8), y), size, MEDAL_COLOR if key in won else (80, 80, 92))
