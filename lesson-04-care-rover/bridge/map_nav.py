import heapq
from dataclasses import dataclass

# Bản đồ nhà 2D dạng lưới (16 cột x 12 hàng)
# 0 = đường đi thông thoáng, 1 = tường / đồ nội thất cố định
GRID_WIDTH = 16
GRID_HEIGHT = 12

HOUSE_GRID = [
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 0, 1],
    [1, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 1, 1, 0, 0, 0, 1, 1, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
]


@dataclass(frozen=True)
class RoomWaypoint:
    key: str
    label: str
    x: int
    y: int
    inspect_note: str


ROOM_WAYPOINTS: dict[str, RoomWaypoint] = {
    "dock": RoomWaypoint("dock", "Trạm sạc (Phòng khách)", 2, 7, "Trạm sạc phòng khách"),
    "bedroom": RoomWaypoint("bedroom", "Phòng ngủ", 2, 2, "Phòng ngủ ông bà"),
    "kitchen": RoomWaypoint("kitchen", "Nhà bếp", 13, 2, "Khu vực bếp & ga"),
    "front_door": RoomWaypoint("front_door", "Cửa chính", 13, 9, "Cửa chính ra vào"),
    "balcony": RoomWaypoint("balcony", "Ban công", 7, 10, "Cửa sổ & ban công"),
}


def find_astar_path(
    start: tuple[int, int],
    goal: tuple[int, int],
    blocked: set[tuple[int, int]] | None = None,
) -> list[tuple[int, int]]:
    """Tìm đường ngắn nhất từ start -> goal trên bản đồ nhà bằng thuật toán A*."""
    if start == goal:
        return [start]

    extra_blocked = blocked or set()

    def is_walkable(x: int, y: int) -> bool:
        if not (0 <= x < GRID_WIDTH and 0 <= y < GRID_HEIGHT):
            return False
        if HOUSE_GRID[y][x] == 1:
            return False
        if (x, y) in extra_blocked and (x, y) != start:
            return False
        return True

    if not is_walkable(*goal):
        return []

    def heuristic(a: tuple[int, int], b: tuple[int, int]) -> int:
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    open_heap: list[tuple[int, int, tuple[int, int]]] = []
    heapq.heappush(open_heap, (heuristic(start, goal), 0, start))
    came_from: dict[tuple[int, int], tuple[int, int]] = {}
    g_score: dict[tuple[int, int], int] = {start: 0}

    while open_heap:
        _, current_g, current = heapq.heappop(open_heap)
        if current == goal:
            path = [current]
            while current in came_from:
                current = came_from[current]
                path.append(current)
            path.reverse()
            return path

        if current_g > g_score.get(current, 10**9):
            continue

        cx, cy = current
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = cx + dx, cy + dy
            nxt = (nx, ny)
            if not is_walkable(nx, ny):
                continue
            tentative_g = current_g + 1
            if tentative_g < g_score.get(nxt, 10**9):
                came_from[nxt] = current
                g_score[nxt] = tentative_g
                f_score = tentative_g + heuristic(nxt, goal)
                heapq.heappush(open_heap, (f_score, tentative_g, nxt))

    return []


def compute_drive_cmd(
    curr: tuple[int, int],
    heading: str,
    nxt: tuple[int, int],
) -> tuple[str, str]:
    """
    Tính lệnh điều khiển ESP32 ('FWD', 'LEFT', 'RIGHT', 'STOP') và hướng mới
    để robot di chuyển từ ô curr sang ô liền kề nxt.
    heading thuộc {'N', 'E', 'S', 'W'}.
    """
    dx = nxt[0] - curr[0]
    dy = nxt[1] - curr[1]
    desired = heading
    if dx == 1:
        desired = "E"
    elif dx == -1:
        desired = "W"
    elif dy == -1:
        desired = "N"
    elif dy == 1:
        desired = "S"

    if desired == heading:
        return "FWD", desired

    order = ["N", "E", "S", "W"]
    idx_curr = order.index(heading)
    idx_des = order.index(desired)
    diff = (idx_des - idx_curr) % 4
    if diff == 1:
        return "RIGHT", desired
    if diff == 3:
        return "LEFT", desired
    return "RIGHT", order[(idx_curr + 1) % 4]
