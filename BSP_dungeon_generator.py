import pygame
from enum import IntEnum
import random

pygame.init()

# ---- Window / grid ----
SCREEN_WIDTH, SCREEN_HEIGHT = 800, 600
TILE_SIZE = 8
COLS = SCREEN_WIDTH // TILE_SIZE
ROWS = SCREEN_HEIGHT // TILE_SIZE

screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
pygame.display.set_caption("BSP Dungeon Generator")
clock = pygame.time.Clock()

# ---- Tile types ----
class Tile(IntEnum):
    BLANK = 0
    ROOM  = 1
    CORRIDOR = 2
    DOOR = 3

# ---- Colors ----
BG_COLOR       = (40, 120, 160)
ROOM_COLOR     = (255, 255, 255)
GRID_COLOR     = (130, 170, 180)
CORRIDOR_COLOR = (230, 240, 245)
DOOR_COLOR     = (255, 220, 100)

class Map:
    def __init__(self, cols, rows, tile_size):
        self.cols = cols
        self.rows = rows
        self.tile_size = tile_size
        self.tiles = [[Tile.BLANK for _ in range(cols)] for _ in range(rows)]

    def in_bounds(self, c, r):
        return 0 <= c < self.cols and 0 <= r < self.rows

    def set_tile(self, c, r, tile: Tile):
        if self.in_bounds(c, r):
            self.tiles[r][c] = tile

    def fill_area_tiles(self, c0, r0, w, h, tile: Tile):
        for r in range(r0, r0 + h):
            for c in range(c0, c0 + w):
                self.set_tile(c, r, tile)

    def get_tile(self, c, r) -> Tile:
        return self.tiles[r][c] if self.in_bounds(c, r) else Tile.BLANK

    def pixel_to_cell(self, x, y):
        return x // self.tile_size, y // self.tile_size

    def draw(self, surf, draw_grid=True):
        ts = self.tile_size
        for r in range(self.rows):
            for c in range(self.cols):
                t = self.tiles[r][c]
                if t == Tile.ROOM:
                    surf.fill(ROOM_COLOR, pygame.Rect(c*ts, r*ts, ts, ts))
                elif t == Tile.CORRIDOR:
                    surf.fill(CORRIDOR_COLOR, pygame.Rect(c*ts, r*ts, ts, ts))
                elif t == Tile.DOOR:
                    surf.fill(DOOR_COLOR, pygame.Rect(c*ts, r*ts, ts, ts))

        if draw_grid:
            for x in range(0, self.cols * ts, ts):
                pygame.draw.line(surf, GRID_COLOR, (x, 0), (x, self.rows * ts))
            for y in range(0, self.rows * ts, ts):
                pygame.draw.line(surf, GRID_COLOR, (0, y), (self.cols * ts, y))

class BSPNode:
    def __init__(self, c0, r0, w, h, parent=None):
        self.c0, self.r0, self.w, self.h = c0, r0, w, h
        self.left  = None
        self.right = None
        self.parent = parent
        self.room_rect = None

    def is_leaf(self):
        return self.left is None and self.right is None

class DungeonGenerator:
    def __init__(self,
                 cols, rows,
                 min_leaf_w=12, min_leaf_h=10,
                 min_room_w=6, min_room_h=5,
                 inset=1,
                 split_variation=0.20,
                 rng=None):
        self.cols = cols
        self.rows = rows
        self.min_leaf_w = min_leaf_w
        self.min_leaf_h = min_leaf_h
        self.min_room_w = min_room_w
        self.min_room_h = min_room_h
        self.inset = inset
        self.split_variation = max(0.0, min(0.5, split_variation))
        self.rng = rng or random.Random()

        self.root = BSPNode(0, 0, cols, rows)
        self.leaves = []
        self.room_rects = []

        # For animation
        self.corridor_paths = []

    def generate(self, game_map: Map):
        self._split_recursive(self.root)
        self.leaves = []
        self._gather_leaves(self.root, self.leaves)
        self.room_rects = []
        for leaf in self.leaves:
            self._place_room_in_leaf(leaf)
            if leaf.room_rect:
                self.room_rects.append(leaf.room_rect)
        # Build corridors
        self._connect_bsp_corridors()

    def _gather_leaves(self, node, out_list):
        if node.is_leaf():
            out_list.append(node)
        else:
            if node.left: self._gather_leaves(node.left, out_list)
            if node.right: self._gather_leaves(node.right, out_list)

    def _should_split(self, node):
        can_split_h = node.w >= 2 * self.min_leaf_w
        can_split_v = node.h >= 2 * self.min_leaf_h
        return can_split_h or can_split_v

    def _split_recursive(self, node):
        if not self._should_split(node): return
        split_horiz = node.w > node.h
        if split_horiz and node.w < 2 * self.min_leaf_w:
            split_horiz = False
        if not split_horiz and node.h < 2 * self.min_leaf_h:
            if node.w >= 2 * self.min_leaf_w:
                split_horiz = True
            else:
                return
        if split_horiz:
            mid = node.w // 2
            offset = int(self.rng.uniform(-self.split_variation, self.split_variation) * node.w)
            cut = max(self.min_leaf_w, min(node.w - self.min_leaf_w, mid + offset))
            node.left  = BSPNode(node.c0, node.r0, cut, node.h, parent=node)
            node.right = BSPNode(node.c0 + cut, node.r0, node.w - cut, node.h, parent=node)
        else:
            mid = node.h // 2
            offset = int(self.rng.uniform(-self.split_variation, self.split_variation) * node.h)
            cut = max(self.min_leaf_h, min(node.h - self.min_leaf_h, mid + offset))
            node.left  = BSPNode(node.c0, node.r0, node.w, cut, parent=node)
            node.right = BSPNode(node.c0, node.r0 + cut, node.w, node.h - cut, parent=node)
        self._split_recursive(node.left)
        self._split_recursive(node.right)

    def _place_room_in_leaf(self, leaf: BSPNode):
        c0, r0, w, h = leaf.c0, leaf.r0, leaf.w, leaf.h
        ic0, ir0 = c0 + self.inset, r0 + self.inset
        iw, ih   = max(0, w - 2*self.inset), max(0, h - 2*self.inset)
        if iw < self.min_room_w or ih < self.min_room_h:
            return
        rw = self.rng.randint(self.min_room_w, iw)
        rh = self.rng.randint(self.min_room_h, ih)
        rc0 = ic0 + self.rng.randint(0, iw - rw)
        rr0 = ir0 + self.rng.randint(0, ih - rh)
        leaf.room_rect = (rc0, rr0, rw, rh)

    # ---------------- Corridor logic ----------------
    def _connect_bsp_corridors(self):
        def center(rect):
            c0, r0, w, h = rect
            return (c0 + w // 2, r0 + h // 2)

        def recurse(node):
            if node is None or node.is_leaf():
                return node.room_rect if (node and node.room_rect) else None
            left = recurse(node.left)
            right = recurse(node.right)
            if left and right:
                a = center(left)
                b = center(right)
                # Add doors at centers
                self.corridor_paths.append([(a[0], a[1], Tile.DOOR)])
                self.corridor_paths.append([(b[0], b[1], Tile.DOOR)])
                # Corridor path = L-shape
                path = []
                cx, cy = a
                tx, ty = b
                # horizontal part
                while cx != tx:
                    cx += 1 if tx > cx else -1
                    path.append((cx, cy, Tile.CORRIDOR))
                # vertical part
                while cy != ty:
                    cy += 1 if ty > cy else -1
                    path.append((cx, cy, Tile.CORRIDOR))
                self.corridor_paths.append(path)
            return left or right
        recurse(self.root)

# ---- Setup ----
tile_map = Map(COLS, ROWS, TILE_SIZE)
generator = DungeonGenerator(COLS, ROWS)
generator.generate(tile_map)

# Animate rooms
ROOM_STEP_EVENT = pygame.USEREVENT + 1
pygame.time.set_timer(ROOM_STEP_EVENT, 40)
next_room_idx = 0

# Animate corridors
CORRIDOR_STEP_EVENT = pygame.USEREVENT + 2
pygame.time.set_timer(CORRIDOR_STEP_EVENT, 20)
corridor_idx = 0
corridor_step_idx = 0

# ---- Main loop ----
run = True
while run:
    for event in pygame.event.get():
        if event.type == pygame.QUIT:
            run = False
        elif event.type == ROOM_STEP_EVENT:
            if next_room_idx < len(generator.room_rects):
                c0, r0, w, h = generator.room_rects[next_room_idx]
                tile_map.fill_area_tiles(c0, r0, w, h, Tile.ROOM)
                next_room_idx += 1
            else:
                pygame.time.set_timer(ROOM_STEP_EVENT, 0)
        elif event.type == CORRIDOR_STEP_EVENT:
            if corridor_idx < len(generator.corridor_paths):
                path = generator.corridor_paths[corridor_idx]
                if corridor_step_idx < len(path):
                    c, r, t = path[corridor_step_idx]
                    if tile_map.get_tile(c, r) == Tile.BLANK:
                        tile_map.set_tile(c, r, t)
                    corridor_step_idx += 1
                else:
                    corridor_idx += 1
                    corridor_step_idx = 0
            else:
                pygame.time.set_timer(CORRIDOR_STEP_EVENT, 0)

    screen.fill(BG_COLOR)
    tile_map.draw(screen, draw_grid=True)
    pygame.display.flip()
    clock.tick(60)

pygame.quit()
