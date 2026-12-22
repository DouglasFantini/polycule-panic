"""The upgrades screen: spend love letters on each hero's weapon and superpower.

Placeholder UI (boxes and text) until the real art arrives. Anyone can
drive it, from any keyboard half or gamepad:

    Left / Right   pick a hero
    Up / Down      pick a track (weapon or superpower)
    Jump / Attack  buy the next tier
    Back / Pause   leave
    Mouse          click a track to choose it, click it again to buy

The rules (what each tier does, what it costs) live in upgrades.py. This
file only draws them and calls upgrades.buy(). Every purchase is saved
straight away.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from polycule_panic import art, audio, save, settings, upgrades
from polycule_panic.heroes import HEROES
from polycule_panic.input import InputManager, confirmed, wants_back
from polycule_panic.ui import BACK, DIM, DISABLED, HIGHLIGHT, LOVE, READY, TEXT, Footer, center, draw_cursor

if TYPE_CHECKING:
    from polycule_panic.scenes import Scene


class UpgradeScene:
    def __init__(self, back_to: Scene | None = None, hero_index: int = 0):
        self.back_to = back_to   # the scene to return to (None = title screen)
        self.hero = hero_index   # which hero column the cursor is on
        self.track = 0           # index into upgrades.TRACKS
        self.message = ""
        self.message_timer = 0.0
        self.footer = Footer((("left", "right"), "Hero"), (("up", "down"), "Weapon or superpower"), (("confirm",), "Buy"), BACK)
        self.rects: dict[tuple[int, int], pygame.Rect] = {}   # (hero, track) -> its box on screen
        self.wait = 0.25         # ignore the press that opened this screen

    def handle_key(self, key: int) -> Scene | None:
        return None

    @property
    def selected(self) -> tuple[str, str]:
        return HEROES[self.hero].key, upgrades.TRACKS[self.track]

    def update(self, dt: float, inputs: InputManager) -> Scene | None:
        self.message_timer = max(0.0, self.message_timer - dt)
        self.wait -= dt
        if self.wait > 0:
            return None
        self.footer.update(inputs)
        actions = inputs.any
        if wants_back(actions):
            audio.play("menu_back")
            return self._leave()
        moved = False
        if "left" in actions.pressed:
            self.hero, moved = (self.hero - 1) % len(HEROES), True
        if "right" in actions.pressed:
            self.hero, moved = (self.hero + 1) % len(HEROES), True
        if actions.pressed & {"up", "down"}:
            self.track, moved = (self.track + 1) % len(upgrades.TRACKS), True
        if moved:
            audio.play("menu_move")
        for spot, rect in self.rects.items():
            if inputs.pointer.clicked_on(rect):
                if spot == (self.hero, self.track):
                    self._buy()
                else:
                    self.hero, self.track = spot
                    audio.play("menu_move")
        if confirmed(actions):
            self._buy()
        return None

    def _leave(self) -> Scene:
        if self.back_to is not None:
            return self.back_to
        from polycule_panic.menus import TitleScene

        return TitleScene("Upgrades")

    def _buy(self) -> None:
        hero_key, track = self.selected
        tier = upgrades.next_tier(hero_key, track)
        if tier is None:
            self._say("That one is maxed out!")
            audio.play("menu_denied")
        elif upgrades.buy(hero_key, track):
            save.write()
            self._say(f"{HEROES[self.hero].name} learned {tier.name}!")
            audio.play("upgrade_bought")
        else:
            missing = tier.cost - save.progress().letters
            self._say(f"{missing} more love letter{'s' if missing != 1 else ''} needed. Beat levels to earn them.")
            audio.play("menu_denied")

    def _say(self, message: str) -> None:
        self.message, self.message_timer = message, 2.5

    # --- Drawing ----------------------------------------------------------
    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(settings.BG_COLOR)
        w = settings.SCREEN_WIDTH
        progress = save.progress()
        center(surface, art.text("Upgrades", 56, TEXT), w // 2, 42)
        letters = art.text(f"Love letters: {progress.letters}", 30, LOVE)
        surface.blit(letters, letters.get_rect(topright=(w - 20, 24)))

        card_w, gap = 210, 22
        start_x = (w - (card_w * len(HEROES) + gap * (len(HEROES) - 1))) // 2
        for i, hero in enumerate(HEROES):
            card = pygame.Rect(start_x + i * (card_w + gap), 84, card_w, 320)
            here = i == self.hero
            pygame.draw.rect(surface, (52, 58, 72) if here else (44, 48, 58), card, border_radius=10)
            pygame.draw.rect(surface, HIGHLIGHT if here else (80, 80, 90), card, 3, border_radius=10)
            pygame.draw.rect(surface, hero.color, (card.x + 14, card.y + 14, 20, 30), border_radius=4)
            surface.blit(art.text(hero.name, 32, TEXT), (card.x + 44, card.y + 14))
            for t, track in enumerate(upgrades.TRACKS):
                box = pygame.Rect(card.x + 10, card.y + 60 + t * 128, card.w - 20, 118)
                self._draw_track(surface, box, hero.key, track, here and t == self.track)

        hero_key, track = self.selected
        tier = upgrades.next_tier(hero_key, track)
        if tier is None:
            detail = f"{HEROES[self.hero].name}'s {upgrades.TRACK_NAMES[track].lower()} is fully upgraded."
        else:
            detail = f"{tier.name}: {tier.text}  ({tier.cost} love letters)"
        center(surface, art.text(detail, 26, TEXT), w // 2, 430)
        if self.message_timer > 0:
            center(surface, art.text(self.message, 26, HIGHLIGHT), w // 2, 470)
        self.footer.draw(surface)

    def _draw_track(self, surface: pygame.Surface, box: pygame.Rect, hero_key: str, track: str, selected: bool) -> None:
        progress = save.progress()
        owned = progress.tier(hero_key, track)
        all_tiers = upgrades.tiers(hero_key, track)
        self.rects[next(i for i, h in enumerate(HEROES) if h.key == hero_key), upgrades.TRACKS.index(track)] = box
        pygame.draw.rect(surface, (36, 40, 50), box, border_radius=8)
        if selected:
            draw_cursor(surface, box)
        surface.blit(art.text(upgrades.TRACK_NAMES[track], 24, DIM), (box.x + 10, box.y + 6))
        # One pip per tier: filled once bought.
        for n in range(len(all_tiers)):
            pip = pygame.Rect(box.right - 22 - (len(all_tiers) - 1 - n) * 20, box.y + 10, 14, 14)
            if n < owned:
                pygame.draw.rect(surface, HIGHLIGHT, pip, border_radius=3)
            else:
                pygame.draw.rect(surface, (110, 110, 120), pip, 2, border_radius=3)
        for n, tier in enumerate(all_tiers):
            color = HIGHLIGHT if n < owned else (TEXT if n == owned else DISABLED)
            label = tier.name if n < owned else f"{tier.name}  ({tier.cost})"
            surface.blit(art.text(label, 22, color), (box.x + 10, box.y + 38 + n * 24))
        nxt = upgrades.next_tier(hero_key, track, progress)
        if nxt is None:
            status, color = "MAXED", HIGHLIGHT
        elif progress.letters >= nxt.cost:
            status, color = "Can buy!", READY
        else:
            status, color = f"Need {nxt.cost}", DIM
        surface.blit(art.text(status, 20, color), (box.x + 10, box.bottom - 24))
