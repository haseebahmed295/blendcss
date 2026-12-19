from ..widgets.theme import BlenderTheme


class GpuCanvas:
    """
    Represents an isolated GPU canvas dynamically bound to a Blender panel in any editor space
    (`VIEW_3D`, `NODE_EDITOR`, `IMAGE_EDITOR`, `PROPERTIES`, `TEXT_EDITOR`, `SEQUENCE_EDITOR`, etc.).
    """
    def __init__(
        self,
        category: str,
        panel_label: str,
        panel_idname: str = None,
        min_height: float = 100.0,
        space_type: str = "VIEW_3D",
        region_type: str = None,
    ):
        self.category = str(category or "")
        self.panel_label = str(panel_label)
        self.panel_idname = str(panel_idname) if panel_idname else ""
        self.min_height = float(min_height)
        self.space_type = str(space_type or "VIEW_3D").strip().upper()
        if region_type is None:
            from .draw_utils import GpuDrawManager
            self.region_type = GpuDrawManager.get_default_region_type(self.space_type)
        else:
            self.region_type = str(region_type).strip().upper()
        self.widgets = []

        # Runtime cached state (per active region pointer for multi-area editors)
        self.current_rect = None  # (x, y, w, h)
        self.current_region_ptr = 0
        self.region_rects = {}  # region_ptr -> (x, y, w, h)
        self.is_visible = False

    def add(self, widget):
        self.widgets.append(widget)
        return widget

    def add_widget(self, widget):
        """Convenience alias for add(widget)."""
        return self.add(widget)

    def clear(self, destroy: bool = True):
        """Removes all widgets from this canvas, releasing native GPU/RmlUi resources by default."""
        if destroy:
            for w in list(self.widgets):
                if hasattr(w, "destroy"):
                    try:
                        w.destroy()
                    except Exception:
                        pass
        self.widgets.clear()
        self.region_rects.clear()

    def get_content_height(self) -> float:
        """Calculates total vertical height needed for the panel placeholder (in physical pixels)."""
        ui_scale = max(0.5, float(BlenderTheme.get_ui_scale()))
        total_h = 0.0
        for w in self.widgets:
            if hasattr(w, "get_total_height"):
                total_h += w.get_total_height()
            elif hasattr(w, "total_height"):
                total_h += w.total_height
            elif hasattr(w, "height"):
                total_h += w.height
        return max(self.min_height * ui_scale, total_h)

    def draw_placeholder(self, layout, scale_factor: float = None):
        """
        Draws the vertical spacer inside the Panel's draw(context) method to reserve
        space for the custom GPU elements.
        """
        col = layout.column()
        if scale_factor is not None:
            col.scale_y = float(scale_factor)
        else:
            # Blender multiplies UI_UNIT_Y (~20px) by ui_scale internally
            ui_scale = max(0.5, float(BlenderTheme.get_ui_scale()))
            h = self.get_content_height()
            col.scale_y = max(1.0, h / (20.0 * ui_scale))
        col.label(text="")
