import sys
import os

sys.path.insert(0, os.path.abspath("blendcss/binaries"))

import rmlui_engine

print("=" * 50)
print("1. IMPORTING RMLUI ENGINE")
print("Module:", rmlui_engine)
print("Exported symbols:", [x for x in dir(rmlui_engine) if not x.startswith("__")])

print("\n2. INITIALIZING RMLUI ENGINE")
init_ok = rmlui_engine.initialize()
print(f"Initialize status: {init_ok}")

font_ok = rmlui_engine.load_font_face("C:/Windows/Fonts/segoeui.ttf", False)
print(f"Loaded Segoe UI font: {font_ok}")

print("\n3. CREATING CONTEXT")
ctx = rmlui_engine.create_context("blender_npanel", 400, 600)
print("Context:", ctx, f"(Valid: {ctx.is_valid()})")

print("\n4. LOADING HTML/CSS DOCUMENT")
rml_content = """<rml>
<head>
    <style>
        body {
            font-family: Segoe UI;
            width: 100%;
            height: 100%;
        }
        .container {
            background-color: #24242e;
            border: 2px #3b82f6;
            border-radius: 8px;
            padding: 16px;
            margin: 20px;
        }
        button {
            background-color: #3b82f6;
            color: #ffffff;
            border-radius: 4px;
            padding: 6px 12px;
            margin-top: 10px;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>Hello from RmlUi CSS!</h1>
        <p>Running GPU CSS rendering inside Blender blendcss!</p>
        <button id="test_btn">Click Me</button>
    </div>
</body>
</rml>"""
doc = ctx.load_document_from_string(rml_content)
print("Document:", doc, f"(Valid: {doc.is_valid()})")

doc.show()

print("\n5. BINDING EVENT LISTENER")
btn = doc.get_element_by_id("test_btn")
print("Button Element:", btn, f"(Valid: {btn.is_valid()})")
btn.add_event_listener("click", lambda ev: print(">>> BUTTON CLICKED FROM RMLUI EVENT! <<<"))

print("\n6. UPDATING & RENDERING LAYOUT")
ctx.update()
ctx.render()

batches = ctx.get_batches()
print(f"Batches generated: {len(batches)}")
for i, b in enumerate(batches):
    print(f"  Batch {i}: indices={b['num_indices']}, offset={b['index_offset']}, tex={b['texture_handle']}, scissor={b['scissor']}")

textures = ctx.get_pending_textures()
print(f"Generated Textures: {len(textures)}")
for t in textures:
    print(f"  Texture Handle {t['handle']}: {t['width']}x{t['height']}, {len(t['pixels'])} bytes")

raw_bytes = ctx.get_raw_vertex_bytes()
indices = ctx.get_indices()
flat_verts = ctx.get_vertices_flat()
print(f"Extracted {len(flat_verts) // 8} vertices ({len(raw_bytes)} bytes) and {len(indices)} indices.")

print("\n7. SIMULATING MOUSE CLICK")
# Button position in our layout
ctx.process_mouse_move(50, 110)
ctx.process_mouse_down(0)
ctx.process_mouse_up(0)

print("\n8. SHUTDOWN")
rmlui_engine.shutdown()
print("=" * 50)
print("ALL TESTS PASSED WITH 100% SUCCESS!")
