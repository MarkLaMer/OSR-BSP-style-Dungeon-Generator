import pygame
from enum import IntEnum
import random
from collections import deque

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
    BLANK    = 0
    ROOM     = 1
    CORRIDOR = 2
    DOOR     = 3

# ---- Colors ----
BG_COLOR       = (40, 120, 160)
ROOM_COLOR     = (255, 255, 255)
GRID_COLOR     = (130, 170, 180)
CORRIDOR_COLOR = (255, 240, 140)   # yellowish corridors
DOOR_COLOR     = (255, 120, 120)   # reddish/orange doors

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
                    pygame.draw.rect(surf, ROOM_COLOR, (c*ts, r*ts, ts, ts))
                elif t == Tile.CORRIDOR:
                    pygame.draw.rect(surf, CORRIDOR_COLOR, (c*ts, r*ts, ts, ts))
                elif t == Tile.DOOR:
                    pygame.draw.rect(surf, DOOR_COLOR, (c*ts, r*ts, ts, ts))

        if draw_grid:
            for x in range(0, self.cols * ts, ts):
                pygame.draw.line(surf, GRID_COLOR, (x, 0), (x, self.rows * ts))
            for y in range(0, self.rows * ts, ts):
                pygame.draw.line(surf, GRID_COLOR, (0, y), (self.cols * ts, y))

    def save_to_file(self, filename="dungeon_map.txt"):
        with open(filename, "w") as f:
            for row in self.tiles:
                f.write("".join(str(tile.value) for tile in row) + "\n")

# ---- BSP structures ----
class BSPNode:
    __slots__ = ("c0","r0","w","h","left","right","room_rect","parent")
    def __init__(self, c0, r0, w, h, parent=None):
        self.c0, self.r0, self.w, self.h = c0, r0, w, h
        self.left  = None
        self.right = None
        self.parent = parent
        self.room_rect = None

    def is_leaf(self):
        return self.left is None and self.right is None

class DungeonGenerator:
    """
    BSP-based room generator + BSP corridor planner (with clearance rules).
    """
    def __init__(
        self,
        cols, rows,
        min_leaf_w=12, min_leaf_h=10,
        min_room_w=6,  min_room_h=5,
        inset=1,
        split_variation=0.20,
        rng=None
    ):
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

        # animated corridor carving: list[list[(c,r,tile)]]
        self.corridor_actions = []

    # ---------- public ----------
    def generate(self, game_map: Map, paint=False):
        self._split_recursive(self.root)
        self.leaves = []
        self._gather_leaves(self.root, self.leaves)

        self.room_rects = []
        for leaf in self.leaves:
            self._place_room_in_leaf(leaf)
            if leaf.room_rect:
                self.room_rects.append(leaf.room_rect)
                if paint:
                    c0, r0, w, h = leaf.room_rect
                    game_map.fill_area_tiles(c0, r0, w, h, Tile.ROOM)

        # corridors planned against room_rects (not relying on map at plan time)
        self._plan_bsp_corridors_with_clearance()

    # ---------- BSP helpers ----------
    def _gather_leaves(self, node, out_list):
        if node.is_leaf():
            out_list.append(node)
        else:
            if node.left:  self._gather_leaves(node.left, out_list)
            if node.right: self._gather_leaves(node.right, out_list)

    def _should_split(self, node):
        can_split_h = node.w >= 2 * self.min_leaf_w
        can_split_v = node.h >= 2 * self.min_leaf_h
        return can_split_h or can_split_v

    def _split_recursive(self, node):
        if not self._should_split(node):
            return

        split_horizontally = node.w > node.h
        if split_horizontally and node.w < 2 * self.min_leaf_w:
            split_horizontally = False
        if not split_horizontally and node.h < 2 * self.min_leaf_h:
            if node.w >= 2 * self.min_leaf_w:
                split_horizontally = True
            else:
                return

        if split_horizontally:
            min_cut = self.min_leaf_w
            max_cut = node.w - self.min_leaf_w
            if max_cut <= min_cut: return
            mid = node.w // 2
            offset = int(self.rng.uniform(-self.split_variation, self.split_variation) * node.w)
            cut = max(min_cut, min(max_cut, mid + offset))
            node.left  = BSPNode(node.c0, node.r0, cut, node.h, parent=node)
            node.right = BSPNode(node.c0 + cut, node.r0, node.w - cut, node.h, parent=node)
        else:
            min_cut = self.min_leaf_h
            max_cut = node.h - self.min_leaf_h
            if max_cut <= min_cut: return
            mid = node.h // 2
            offset = int(self.rng.uniform(-self.split_variation, self.split_variation) * node.h)
            cut = max(min_cut, min(max_cut, mid + offset))
            node.left  = BSPNode(node.c0, node.r0, node.w, cut, parent=node)
            node.right = BSPNode(node.c0, node.r0 + cut, node.w, node.h - cut, parent=node)

        self._split_recursive(node.left)
        self._split_recursive(node.right)

    def _place_room_in_leaf(self, leaf: BSPNode):
        c0, r0, w, h = leaf.c0, leaf.r0, leaf.w, leaf.h
        inset = self.inset
        ic0, ir0 = c0 + inset, r0 + inset
        iw,  ih  = max(0, w - 2*inset), max(0, h - 2*inset)

        if iw < self.min_room_w or ih < self.min_room_h:
            leaf.room_rect = None
            return

        rw = self.rng.randint(self.min_room_w, iw)
        rh = self.rng.randint(self.min_room_h, ih)
        rc0 = ic0 + self.rng.randint(0, iw - rw)
        rr0 = ir0 + self.rng.randint(0, ih - rh)
        leaf.room_rect = (rc0, rr0, rw, rh)

    # ---------- corridor planning with clearance ----------
    def _plan_bsp_corridors_with_clearance(self):
        self.corridor_actions = []
        reserved_corridor = set()  # (c,r) that are planned to become corridors

        def center(rect):
            c0, r0, w, h = rect
            return (c0 + w // 2, r0 + h // 2)

        def rect_contains(rect, c, r):
            c0, r0, w, h = rect
            return (c0 <= c < c0 + w) and (r0 <= r < r0 + h)

        def in_any_room(c, r):
            for rc in self.room_rects:
                if rect_contains(rc, c, r):
                    return True
            return False

        def in_room_other_than(c, r, allowed_a, allowed_b):
            """Is (c,r) inside a room that is NOT allowed_a or allowed_b?"""
            for rc in self.room_rects:
                if rc is allowed_a or rc is allowed_b:
                    continue
                if rect_contains(rc, c, r):
                    return True
            return False

        def any_neighbor8(pred_c, pred_r, pred):
            for dc in (-1,0,1):
                for dr in (-1,0,1):
                    if dc == 0 and dr == 0: continue
                    nc, nr = pred_c + dc, pred_r + dr
                    if pred(nc, nr): return True
            return False

        def can_step(c, r, src_rect, dst_rect):
            """Strict step rules:
               - must be inside bounds
               - must be BLANK (not inside any room)
               - not in reserved_corridor
               - all 8 neighbors cannot be reserved corridor
               - all 8 neighbors cannot be a room unless it’s src or dst room
            """
            if not (0 <= c < self.cols and 0 <= r < self.rows):
                return False
            if in_any_room(c, r):  # corridors never inside rooms
                return False
            if (c, r) in reserved_corridor:
                return False

            # 8-neighbor clearance to other corridors
            if any_neighbor8(c, r, lambda nc, nr: (nc, nr) in reserved_corridor):
                return False

            # 8-neighbor clearance to non-target rooms
            def is_forbidden_room(nc, nr):
                # ok if inside src or dst
                if rect_contains(src_rect, nc, nr):  return False
                if rect_contains(dst_rect, nc, nr):  return False
                return in_room_other_than(nc, nr, src_rect, dst_rect)

            if any_neighbor8(c, r, is_forbidden_room):
                return False

            return True

        def pick_door_and_start(room_rect, toward_xy):
            """Pick a door on the room perimeter “facing” toward_xy,
               and a first outside tile (start) that is legal to step on."""
            c0, r0, w, h = room_rect
            cx, cy = center(room_rect)
            tx, ty = toward_xy

            candidates = []
            # Perimeter (top, bottom, left, right)
            for c in range(c0, c0 + w):
                candidates.append((c, r0))
                candidates.append((c, r0 + h - 1))
            for r in range(r0 + 1, r0 + h - 1):
                candidates.append((c0, r))
                candidates.append((c0 + w - 1, r))

            # bias toward the side facing target
            candidates.sort(key=lambda p: abs(p[0]-tx) + abs(p[1]-ty))

            for (dc, dr) in candidates:
                # first outside candidates (4 dirs)
                for off in ((1,0),(-1,0),(0,1),(0,-1)):
                    oc, orr = dc + off[0], dr + off[1]
                    if not (0 <= oc < self.cols and 0 <= orr < self.rows):
                        continue
                    # outside must not be in ANY room and not in reserved corridor neighborhood
                    if in_any_room(oc, orr):  # corridor starts outside rooms
                        continue
                    # don’t start on/next to an existing planned corridor
                    if (oc, orr) in reserved_corridor:
                        continue
                    if any_neighbor8(oc, orr, lambda nc, nr: (nc, nr) in reserved_corridor):
                        continue
                    # Save this door & start
                    return (dc, dr), (oc, orr)

            return None, None

        def adjacent_to_room(c, r, room_rect):
            # return the room cell we touch (for door placing)
            for dc, dr in ((1,0),(-1,0),(0,1),(0,-1)):
                nc, nr = c + dc, r + dr
                if rect_contains(room_rect, nc, nr):
                    return (nc, nr)
            return None

        def bfs(src_start, src_rect, dst_rect):
            """Plan a BLANK-only path that never violates clearance.
               Returns list of BLANK coords and the target room cell touched."""
            q = deque([src_start])
            parent = {src_start: None}
            while q:
                c, r = q.popleft()
                hit = adjacent_to_room(c, r, dst_rect)
                if hit:
                    # reconstruct path
                    path = []
                    cur = (c, r)
                    while cur is not None:
                        path.append(cur)
                        cur = parent[cur]
                    path.reverse()
                    return path, hit

                # try steps with slight target bias and small randomness
                tc0, tr0, tw, th = dst_rect
                tcenter = (tc0 + tw // 2, tr0 + th // 2)
                dirs = [(1,0),(-1,0),(0,1),(0,-1)]
                dirs.sort(key=lambda d: abs((c+d[0])-tcenter[0]) + abs((r+d[1])-tcenter[1]))
                if self.rng.random() < 0.2:
                    self.rng.shuffle(dirs)
                for dc, dr in dirs:
                    nc, nr = c + dc, r + dr
                    if (nc, nr) not in parent and can_step(nc, nr, src_rect, dst_rect):
                        parent[(nc, nr)] = (c, r)
                        q.append((nc, nr))

            return [], None

        def connect_nodes(node):
            if node is None or node.is_leaf():
                return node.room_rect if (node and node.room_rect) else None

            a = connect_nodes(node.left)
            b = connect_nodes(node.right)
            if a and b:
                # plan corridor from a to b
                a_center = center(a)
                b_center = center(b)
                # choose source door + first outside step
                src_door, src_start = pick_door_and_start(a, b_center)
                if src_door and src_start and can_step(src_start[0], src_start[1], a, b):
                    path, hit_room_cell = bfs(src_start, a, b)
                    if path and hit_room_cell:
                        # reserve the planned path to block future corridors from touching it
                        for p in path:
                            reserved_corridor.add(p)

                        # record animation steps: source door, path tiles, target door
                        steps = []
                        steps.append((src_door[0], src_door[1], Tile.DOOR))
                        for (c, r) in path:
                            steps.append((c, r, Tile.CORRIDOR))
                        steps.append((hit_room_cell[0], hit_room_cell[1], Tile.DOOR))
                        self.corridor_actions.append(steps)
            return a or b

        connect_nodes(self.root)

# ---- Setup ----
tile_map = Map(COLS, ROWS, TILE_SIZE)
generator = DungeonGenerator(
    cols=COLS, rows=ROWS,
    min_leaf_w=12, min_leaf_h=10,
    min_room_w=6,  min_room_h=5,
    inset=1,
    split_variation=0.20,
)

# 1) Build rooms (don’t paint yet; we animate them)
generator.generate(tile_map, paint=False)

# 2) Animate rooms one-by-one
ROOM_STEP_EVENT = pygame.USEREVENT + 1
pygame.time.set_timer(ROOM_STEP_EVENT, 40)
next_room_idx = 0

# 3) Animate corridors tile-by-tile after rooms finish
CORRIDOR_STEP_EVENT = pygame.USEREVENT + 2
corridor_seq_idx = 0    # which corridor (sequence)
corridor_step_idx = 0   # step within that corridor
corridors_started = False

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
                # start corridor animation once rooms are fully drawn
                if not corridors_started and generator.corridor_actions:
                    pygame.time.set_timer(CORRIDOR_STEP_EVENT, 18)
                    corridors_started = True

        elif event.type == CORRIDOR_STEP_EVENT:
            if corridor_seq_idx < len(generator.corridor_actions):
                actions = generator.corridor_actions[corridor_seq_idx]
                if corridor_step_idx < len(actions):
                    c, r, t = actions[corridor_step_idx]
                    cur = tile_map.get_tile(c, r)
                    if t == Tile.CORRIDOR:
                        # carve only on blank; never overwrite door/room/corridor
                        if cur == Tile.BLANK:
                            tile_map.set_tile(c, r, Tile.CORRIDOR)
                    else:  # DOOR
                        # doors replace a room perimeter cell or blank
                        if cur in (Tile.ROOM, Tile.BLANK, Tile.DOOR):
                            tile_map.set_tile(c, r, Tile.DOOR)
                    corridor_step_idx += 1
                else:
                    corridor_seq_idx += 1
                    corridor_step_idx = 0
            else:
                pygame.time.set_timer(CORRIDOR_STEP_EVENT, 0)

    screen.fill(BG_COLOR)
    tile_map.draw(screen, draw_grid=True)
    pygame.display.flip()
    clock.tick(60)

tile_map.save_to_file()
pygame.quit()
