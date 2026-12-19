import bpy
from .engine_bridge import HAS_ENGINE, my_engine


SPACE_TYPE_TO_CLASS_NAME = {
    "VIEW_3D": "SpaceView3D",
    "NODE_EDITOR": "SpaceNodeEditor",
    "IMAGE_EDITOR": "SpaceImageEditor",
    "PROPERTIES": "SpaceProperties",
    "TEXT_EDITOR": "SpaceTextEditor",
    "SEQUENCE_EDITOR": "SpaceSequenceEditor",
    "CLIP_EDITOR": "SpaceClipEditor",
    "GRAPH_EDITOR": "SpaceGraphEditor",
    "DOPESHEET_EDITOR": "SpaceDopeSheetEditor",
    "NLA_EDITOR": "SpaceNLA",
    "OUTLINER": "SpaceOutliner",
    "FILE_BROWSER": "SpaceFileBrowser",
    "SPREADSHEET": "SpaceSpreadsheet",
    "CONSOLE": "SpaceConsole",
    "INFO": "SpaceInfo",
    "PREFERENCES": "SpacePreferences",
}

# Spaces whose panels live in 'WINDOW' rather than an N-Panel 'UI' sidebar by default.
WINDOW_DEFAULT_SPACES = frozenset({
    "PROPERTIES",
    "PREFERENCES",
    "OUTLINER",
    "INFO",
    "CONSOLE",
})

# Hit-test z-order priority: overlapping chrome/sidebar regions should beat WINDOW.
_REGION_HIT_PRIORITY = {
    "HUD": 0,
    "UI": 1,
    "TOOLS": 2,
    "TOOL_HEADER": 3,
    "HEADER": 4,
    "FOOTER": 5,
    "NAVIGATION_BAR": 6,
    "EXECUTE": 7,
    "CHANNELS": 8,
    "PREVIEW": 9,
    "WINDOW": 10,
}


class GpuDrawManager:
    """Helper utilities for Blender editor spaces, regions, panels, and redraws."""

    @staticmethod
    def get_default_region_type(space_type: str) -> str:
        """Returns the default region_type ('UI' or 'WINDOW') for a given Blender space_type."""
        key = str(space_type or "VIEW_3D").strip().upper()
        return "WINDOW" if key in WINDOW_DEFAULT_SPACES else "UI"

    @staticmethod
    def get_space_class(space_type: str):
        """Maps a Blender `space_type` enum string (e.g. `'NODE_EDITOR'`, `'PROPERTIES'`) to `bpy.types.Space*`."""
        key = str(space_type or "VIEW_3D").strip().upper()
        cls_name = SPACE_TYPE_TO_CLASS_NAME.get(key)
        if cls_name and hasattr(bpy.types, cls_name):
            return getattr(bpy.types, cls_name)
        return None

    @staticmethod
    def iter_regions(space_type: str = "VIEW_3D", region_type: str = "UI"):
        """Yields `(window, area, region)` for every open region matching `space_type` and `region_type`."""
        wm = getattr(bpy.context, "window_manager", None)
        if not wm:
            return
        sp = str(space_type or "VIEW_3D").strip().upper()
        rg = str(region_type or "UI").strip().upper()
        for window in wm.windows:
            screen = getattr(window, "screen", None)
            if not screen:
                continue
            for area in screen.areas:
                if area.type == sp:
                    for region in area.regions:
                        if region.type == rg:
                            yield (window, area, region)

    @staticmethod
    def get_region(space_type: str = "VIEW_3D", region_type: str = "UI"):
        """Returns the first visible region matching `space_type` and `region_type`, or None."""
        for _win, _area, region in GpuDrawManager.iter_regions(space_type, region_type):
            if region.width > 1 and region.height > 1:
                return region
        for _win, _area, region in GpuDrawManager.iter_regions(space_type, region_type):
            return region
        return None

    @staticmethod
    def find_region_at_point(mouse_x: int, mouse_y: int, targets=None, window=None):
        """
        Finds `(window, area, region)` containing screen coordinates `(mouse_x, mouse_y)`.
        If `targets` (a set/iterable of `(space_type, region_type)`) is provided, restricts matches to those.
        """
        wm = getattr(bpy.context, "window_manager", None)
        if not wm:
            return (None, None, None)
        windows = [window] if window is not None else list(wm.windows)
        best = None
        best_prio = 999
        for win in windows:
            if win is None or getattr(win, "screen", None) is None:
                continue
            for area in win.screen.areas:
                for region in area.regions:
                    if targets is not None and (area.type, region.type) not in targets:
                        continue
                    if region.width <= 1 or region.height <= 1:
                        continue
                    if (
                        region.x <= mouse_x <= region.x + region.width
                        and region.y <= mouse_y <= region.y + region.height
                    ):
                        prio = _REGION_HIT_PRIORITY.get(region.type, 50)
                        if prio < best_prio:
                            best = (win, area, region)
                            best_prio = prio
                            if prio == 0:
                                return best
        return best if best is not None else (None, None, None)

    @staticmethod
    def get_3d_view_ui_region():
        return GpuDrawManager.get_region("VIEW_3D", "UI")

    @staticmethod
    def tag_redraw_space(space_type: str = None):
        """Tags redraw on all areas matching `space_type` (or all areas if `space_type` is None)."""
        wm = getattr(bpy.context, "window_manager", None)
        if not wm:
            return
        sp = str(space_type).strip().upper() if space_type else None
        for window in wm.windows:
            screen = getattr(window, "screen", None)
            if not screen:
                continue
            for area in screen.areas:
                if sp is None or area.type == sp:
                    area.tag_redraw()

    @staticmethod
    def tag_redraw_all_3d_views():
        GpuDrawManager.tag_redraw_space("VIEW_3D")

    @staticmethod
    def get_panel_dimensions(space_type: str = "VIEW_3D", region_type: str = "UI"):
        if not HAS_ENGINE or not my_engine:
            return []
        ui_region = GpuDrawManager.get_region(space_type, region_type)
        if not ui_region:
            return []
        panels = my_engine.get_region_panels(ui_region.as_pointer())
        scroll = my_engine.get_region_scroll(ui_region.as_pointer())
        scroll_ymax = scroll.get('cur_ymax', 0) if scroll else 0

        panel_data = []
        for p in panels:
            x = p['offset_x']
            y = ui_region.height + p['offset_y'] - scroll_ymax
            w = p['size_x']
            h = p['size_y']
            panel_data.append((x, y, w, h, p['label'], p['is_open']))
        return panel_data

    @staticmethod
    def is_panel_active(target_category: str = "My Engine", space_type: str = "VIEW_3D", region_type: str = "UI"):
        if not HAS_ENGINE or not my_engine:
            return False
        ui_region = GpuDrawManager.get_region(space_type, region_type)
        if not ui_region or ui_region.width <= 1:
            return False
        active_tab = my_engine.get_active_category(ui_region.as_pointer())
        return active_tab == target_category
