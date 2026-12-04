import numpy as np

from .. import blendcss

SHOWCASE_CSS = """
/* Studio card: generous spacing and a filled primary action. */
.studio-stack {
    display: flex;
    flex-direction: column;
    gap: 10px;
}
.tool-card {
    display: flex;
    flex-direction: column;
    gap: 12px;
    padding: 20px;
    border: 1px var(--bl-border-subtle);
    border-top: 4px var(--bl-accent);
    border-radius: 14px;
    background: linear-gradient(180deg, var(--bl-bg-card-top), var(--bl-bg-card-bottom));
}
.tool-eyebrow {
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 1px;
    color: var(--bl-accent);
}
.tool-title {
    font-size: 20px;
    font-weight: 700;
    color: var(--bl-text-title);
}
.tool-copy {
    font-size: 11px;
    color: var(--bl-text-muted);
}
.tool-action {
    flex: 1;
    padding: 9px 14px;
    border: 1px var(--bl-accent);
    border-radius: 7px;
    background-color: var(--bl-accent);
    color: var(--bl-accent-text);
    font-weight: 700;
    cursor: pointer;
}
.tool-action:hover {
    background-color: var(--bl-accent-hover);
}
.preview-img {
    width: 100%;
    height: 76px;
    border-radius: 8px;
    border: 1px var(--bl-border-subtle);
}
.studio-footer {
    padding-top: 4px;
}
"""

_GRADIENT_PRESETS = (
    ("Studio Amber", (240, 138, 36), (52, 74, 128)),
    ("Cobalt Dusk", (71, 114, 179), (28, 34, 48)),
    ("Emerald Wire", (58, 167, 109), (24, 42, 40)),
)


class StudioHubPanel(blendcss.Panel):
    """Demo addon showcase panel using immediate-mode draw(self, ui, context)."""

    addon_id = "my_engine"
    category = "My Engine"
    label = "HTML & CSS Studio"
    idname = "CUSTOM_PT_gpu_canvas"
    css = SHOWCASE_CSS

    def __init__(self):
        super().__init__()
        self.state = {
            "active_tab": "transform",
            "preset_index": 0,
            "roughness": 0.240,
            "metallic": 0.950,
            "raytracing": True,
        }

    def on_mount(self, doc):
        self._upload_gradient()

    def draw(self, ui, context):
        obj = context.active_object if context else None
        tab = self.state["active_tab"]
        scene_count = len(context.scene.objects) if (context and context.scene) else 0

        with ui.col(cls="studio-stack"):
            with ui.card(cls="tool-card"):
                ui.label("SCENE TOOLS", cls="tool-eyebrow")
                header = ui.row(justify="space-between", align="center")
                header.label(obj.name if obj else "No Selection", cls="tool-title")
                header.badge(obj.type if obj else "NONE")

                ui.label(
                    "Immediate-mode draw(ui, context) with full CSS control.",
                    cls="tool-copy",
                )

                with ui.row(gap=8):
                    ui.operator(
                        "object.duplicate",
                        "Duplicate object",
                        icon="layers",
                        cls="tool-action",
                        linked=False,
                    )
                    ui.operator("view3d.view_all", "Frame", icon="eye")

            ui.tabs(
                {
                    "transform": "Transform",
                    "surface": "Shader",
                    "preview": "Preview",
                },
                bind=(self.state, "active_tab"),
            )

            if tab == "transform":
                with ui.card(title="Object Controls"):
                    if obj:
                        for axis, idx in (("X", 0), ("Y", 1), ("Z", 2)):
                            ui.number(
                                f"Scale {axis}",
                                bind=(obj, "scale", idx),
                                min_val=0.01,
                                max_val=20.0,
                                step=0.02,
                                precision=3,
                            )
                        ui.toggle(
                            "Wireframe",
                            subtitle="Viewport wireframe overlay",
                            bind=(obj, "show_wire"),
                        )
                        with ui.row(gap=6):
                            ui.operator("object.shade_smooth", "Smooth")
                            ui.operator("object.shade_flat", "Flat")
                    else:
                        ui.label(
                            "Select an object in the 3D Viewport to adjust scale and shading.",
                            cls="tool-copy",
                        )

            elif tab == "surface":
                with ui.card(title="Material Parameters"):
                    ui.number(
                        "Roughness",
                        bind=(self.state, "roughness"),
                        min_val=0.0,
                        max_val=1.0,
                        step=0.01,
                        precision=3,
                    )
                    ui.number(
                        "Metallic",
                        bind=(self.state, "metallic"),
                        min_val=0.0,
                        max_val=1.0,
                        step=0.01,
                        precision=3,
                    )
                    ui.toggle(
                        "Raytracing",
                        subtitle="Local addon state dictionary",
                        bind=(self.state, "raytracing"),
                    )
                    ui.progress(self.state["roughness"], max_val=1.0)

            elif tab == "preview":
                preset_name = _GRADIENT_PRESETS[self.state["preset_index"]][0]
                with ui.card(title="Live GPU Image (blendcss://)"):
                    ui.img("blendcss://studio_gradient", cls="preview-img")
                    preview_bar = ui.row(justify="space-between", align="center")
                    preview_bar.label(preset_name, cls="tool-copy")
                    preview_bar.button("Cycle Gradient", icon="refresh", on_click=self.cycle_gradient)

            footer = ui.row(justify="space-between", align="center", cls="studio-footer")
            footer.label(f"Scene: {scene_count} objects", cls="tool-copy")
            footer.button("", icon="refresh", on_click=self.reload)

    def cycle_gradient(self):
        self.state["preset_index"] = (self.state["preset_index"] + 1) % len(_GRADIENT_PRESETS)
        self._upload_gradient()

    def _upload_gradient(self):
        if not self.doc:
            return
        _name, c0, c1 = _GRADIENT_PRESETS[self.state["preset_index"]]
        w, h = 160, 64
        t = np.linspace(0.0, 1.0, w, dtype=np.float32)[None, :]
        arr = np.zeros((h, w, 4), dtype=np.uint8)
        for ch in range(3):
            arr[:, :, ch] = (c0[ch] * (1.0 - t) + c1[ch] * t).astype(np.uint8)
        arr[:, :, 3] = 255
        self.doc.register_image("studio_gradient", arr)


def register():
    StudioHubPanel.register()


def unregister():
    StudioHubPanel.unregister()


if __name__ == "__main__":
    register()
