"""The main loop: read input, update the current scene, draw, repeat.

The loop is async so the same code runs on the desktop and in a web
browser (pygbag). In the browser, Python shares one thread with the page,
so every frame must hand control back with `await asyncio.sleep(0)`,
otherwise the tab freezes. On the desktop that line costs nothing.
"""

import asyncio
import sys

import pygame

from polycule_panic import audio, options, settings
from polycule_panic.input import InputManager
from polycule_panic.menus import PauseScene, TitleScene
from polycule_panic.scenes import Scene

# True when running inside a web browser through pygbag (WebAssembly).
IS_WEB = sys.platform == "emscripten"
FADE_TIME = 0.3   # seconds a new screen takes to fade in from black


class Game:
    def __init__(self) -> None:
        # A small audio buffer keeps sounds in time with the action.
        # Must come before pygame.init(), which starts the mixer.
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        pygame.display.set_caption(settings.TITLE)
        # SCALED lets the player resize/fullscreen without us changing
        # any coordinates: we always draw at 960x540. In the browser the
        # web page does the scaling, so no flags there.
        flags = 0 if IS_WEB else pygame.SCALED | pygame.RESIZABLE
        self.screen = pygame.display.set_mode((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT), flags)
        self.clock = pygame.time.Clock()
        self.inputs = InputManager()  # keyboard halves + every gamepad
        options.apply()  # the volumes and screen shake this player chose
        self.scene: Scene = TitleScene()
        self.fade = FADE_TIME
        self._black = pygame.Surface((settings.SCREEN_WIDTH, settings.SCREEN_HEIGHT))
        self.running = True

    async def run(self) -> None:
        while self.running:
            # dt = seconds since last frame. Capped so a hiccup (dragging
            # the window, a breakpoint) doesn't launch everything into space.
            dt = min(self.clock.tick(settings.FPS) / 1000.0, 1 / 30)
            self.step(dt)
            await asyncio.sleep(0)  # let the browser breathe (see top of file)
        if not IS_WEB:
            pygame.quit()

    def step(self, dt: float) -> None:
        """One frame. Separate from run() so tests can drive the game."""
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                self.running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_m:
                audio.toggle_mute()  # works on every screen
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_F11 and not IS_WEB:
                pygame.display.toggle_fullscreen()
            elif event.type == pygame.KEYDOWN:
                self._switch(self.scene.handle_key(event.key))
            else:
                self.inputs.handle_event(event)  # gamepads plugged in/out

        self.inputs.update()
        self._switch(self.scene.update(dt, self.inputs))
        if getattr(self.scene, "quit", False):  # "Quit" on the title screen
            self.running = False
        self.scene.draw(self.screen)
        if self.fade > 0:
            self.fade -= dt
            self._black.set_alpha(round(255 * max(0.0, self.fade) / FADE_TIME))
            self.screen.blit(self._black, (0, 0))
        pygame.display.flip()

    def _switch(self, next_scene: Scene | None) -> None:
        if next_scene is None:
            return
        # Pausing and unpausing should be instant, everything else fades in.
        if not isinstance(next_scene, PauseScene) and not isinstance(self.scene, PauseScene):
            self.fade = FADE_TIME
        self.scene = next_scene
