"""Small helpers around pymunk, so the rest of the code stays readable.

pymunk refresher:
- A Space is the physics world. Bodies live in it.
- A Body has position, velocity and mass. A Shape (box, circle...) is
  attached to a body and is what actually collides.
- STATIC bodies never move (the ground). DYNAMIC bodies are pushed by
  gravity and collisions (heroes, enemies).
"""

import pymunk

from polycule_panic import settings

# Collision categories. Each is one bit, so they can be combined with |.
# A ShapeFilter says "I am category X, and I collide with mask Y".
CAT_WORLD = 0b001
CAT_HERO = 0b010
CAT_ENEMY = 0b100

# Heroes and enemies only bump into the world, not into each other.
# Touching an enemy hurts, but we check that ourselves with rectangles
# (see World.update), so they can overlap instead of pushing each other.
WORLD_FILTER = pymunk.ShapeFilter(categories=CAT_WORLD)
HERO_FILTER = pymunk.ShapeFilter(categories=CAT_HERO, mask=CAT_WORLD)
ENEMY_FILTER = pymunk.ShapeFilter(categories=CAT_ENEMY, mask=CAT_WORLD)
GHOST_FILTER = pymunk.ShapeFilter(categories=0, mask=0)   # bumps into nothing at all


def create_space() -> pymunk.Space:
    space = pymunk.Space()
    space.gravity = (0, settings.GRAVITY)  # +y is down (screen coordinates)
    return space


def add_static_box(space: pymunk.Space, x: float, y: float, w: float, h: float) -> pymunk.Shape:
    """Add an immovable rectangle with its top-left corner at (x, y)."""
    body = space.static_body
    shape = pymunk.Poly(body, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)])
    shape.friction = 1.0
    shape.filter = WORLD_FILTER
    space.add(shape)
    return shape


def create_character_body(
    space: pymunk.Space,
    position: tuple[float, float],
    size: tuple[float, float],
    mass: float,
    shape_filter: pymunk.ShapeFilter,
) -> tuple[pymunk.Body, pymunk.Shape]:
    """A dynamic box that never rotates: the standard platformer character.

    moment=inf means "infinitely hard to spin", so the box stays upright.
    Friction is 0 because we set horizontal speed ourselves every frame;
    with friction the character would stick to walls.
    """
    body = pymunk.Body(mass, float("inf"))
    body.position = position
    shape = character_shape(body, size, shape_filter)
    space.add(body, shape)
    return body, shape


def character_shape(body: pymunk.Body, size: tuple[float, float], shape_filter: pymunk.ShapeFilter) -> pymunk.Shape:
    # A tiny corner radius stops the box from catching on tile seams.
    shape = pymunk.Poly.create_box(body, size, radius=1)
    shape.friction = 0.0
    shape.filter = shape_filter
    return shape


def is_on_ground(body: pymunk.Body) -> bool:
    """True if something is pushing this body up from below.

    pymunk keeps an Arbiter for every pair of touching shapes. Inside
    each_arbiter, the first shape is always this body's, and arbiter.normal
    points from our shape toward the other one. With y pointing down, a
    floor under us gives a normal pointing down (+y).
    """
    grounded = False

    def check(arbiter: pymunk.Arbiter) -> None:
        nonlocal grounded
        if arbiter.normal.y > 0.7:
            grounded = True

    body.each_arbiter(check)
    return grounded


def touching_wall(body: pymunk.Body) -> int:
    """-1 if a wall touches our left side, +1 for right side, 0 for none."""
    side = 0

    def check(arbiter: pymunk.Arbiter) -> None:
        nonlocal side
        if arbiter.normal.x > 0.7:
            side = 1
        elif arbiter.normal.x < -0.7:
            side = -1

    body.each_arbiter(check)
    return side
